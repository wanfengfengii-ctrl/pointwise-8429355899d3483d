import argparse
import json
from contextlib import closing
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

from production.api import post_json, running_http
from production.workshop import initialize_workshop, open_workshop


def checked(request):
    def call(route, expected, **body):
        status, result = request(route, body)
        assert status == expected, (route, body, expected, status, result)
        return result

    return call


def prepare(call):
    chapter = "audition-sample"
    revision = call("chapter_import", 201, chapter_id=chapter, words=["甲", "乙"])["revision_id"]
    target = {"chapter_id": chapter, "revision_id": revision}
    run = call("open_run", 201, **target)["run_id"]
    call("plan_segments", 201, run_id=run, ranges=[[0, 2]])
    takes = []
    for position, samples in enumerate((("QQ==", "QQ=="), ("Qg==", "Qw=="))):
        claim = call("claim", 201, run_id=run, revision_id=revision,
                     start=position, end=position + 1, reader="林")["claim_id"]
        for sample in samples:
            take = call("record", 201, claim_id=claim, sample=sample)["take_id"]
            assert call("get_take", 200, take_id=take)["sample"] == sample
            takes.append(take)
    a1, a2, b1, b2 = takes
    assert len(set(takes)) == 4
    for take in (a1, b1):
        call("review_take", 201, take_id=take, verdict="approved")
    ordinary = call("publish", 201, **target, take_ids=[a1, b1])
    assert [line["take_id"] for line in ordinary["lines"]] == [a1, b1]
    rejected = call("publish", 422, **target, take_ids=[a1, b2])
    assert rejected["missing"] == [[1, 2]] and "sheet_id" not in rejected
    return target, (a1, a2, b1, b2), ordinary


def check_feature(call, target, takes):
    a1, a2, b1, b2 = takes
    sheets = []
    replays = []

    def start():
        return call("audition", 201, action="open", **target, take_ids=[a1, b1])

    def listen(trial, position, request_id, take_id, sample):
        body = {"audition_id": trial, "action": "hear", "position": position, "request_id": request_id}
        result = call("audition", 200, **body)
        assert (result["take_id"], result["sample"]) == (take_id, sample)
        assert result["receipt_id"] > 0
        replays.append((body, result))
        return result

    def pending(trial, positions):
        result = call("audition", 409, action="approve", audition_id=trial)
        assert result["missing_positions"] == positions

    def sign(trial, first, second):
        call("audition", 200, action="approve", audition_id=trial)
        sheet = call("publish", 201, **target, audition_id=trial)
        lines = sheet["lines"]
        assert [line["range"] for line in lines] == [[0, 1], [1, 2]]
        assert [(line["take_id"], line["audition_receipt_id"]) for line in lines] == [
            (item["take_id"], item["receipt_id"]) for item in (first, second)
        ]
        sheets.append(sheet)

    first = start()
    policy = first["policy"]
    assert policy in {"hold", "replace"}
    trial = first["audition_id"]
    result_a = listen(trial, 0, "a-before", a1, "QQ==")
    call("audition", 200, action="replace", audition_id=trial, position=1, take_id=b2)
    pending(trial, [1])
    assert "sheet_id" not in call("publish", 409, **target, audition_id=trial)
    result_b = listen(trial, 1, "b-after", b2, "Qw==")
    sign(trial, result_a, result_b)
    call("audition", 409, action="hear", audition_id=trial, position=1, request_id="a-before")
    call("audition", 409, action="hear", audition_id=trial, position=1, request_id="after-submit")
    ordinary = call("available", 200, **target)
    assert [item["take_id"] for item in ordinary["takes"]] == [a1, b1]

    second = start()
    assert second["policy"] == policy
    trial = second["audition_id"]
    result_a = listen(trial, 0, "a-before", a1, "QQ==")
    result_b = listen(trial, 1, "b-before", b1, "Qg==")
    old_body, old_reply = replays[-2]
    call("audition", 409 if policy == "hold" else 200, action="replace",
         audition_id=trial, position=0, take_id=a2)
    assert call("audition", 200, **old_body) == old_reply
    if policy == "replace":
        pending(trial, [0])
        result_a = listen(trial, 0, "a-after", a2, "QQ==")
        assert result_a["receipt_id"] != old_reply["receipt_id"]
    sign(trial, result_a, result_b)

    third = start()
    assert third["policy"] == policy
    trial = third["audition_id"]
    call("audition", 409, action="replace", audition_id=trial, position=0, take_id=b2)
    call("audition", 200, action="replace", audition_id=trial, position=0, take_id=a2)
    listen(trial, 0, "a-after", a2, "QQ==")
    call("audition", 200, action="abandon", audition_id=trial)
    assert "sheet_id" not in call("publish", 409, **target, audition_id=trial)

    newer = call("edit", 201, chapter_id=target["chapter_id"], base_revision_id=target["revision_id"],
                 action="insert", at=2, words=["丙"])
    assert "sheet_id" not in call("publish", 409, chapter_id=target["chapter_id"],
                                  revision_id=newer["revision_id"], audition_id=first["audition_id"])
    return sheets, replays


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("fixture", "feature"))
    args = parser.parse_args()
    with TemporaryDirectory(prefix="audition-exercise-") as directory:
        connect = partial(open_workshop, Path(directory) / "workshop.sqlite3")
        with closing(connect()) as db:
            initialize_workshop(db)
        with running_http(connect) as url:
            call = checked(partial(post_json, url))
            target, takes, ordinary = prepare(call)
            sheets, replays = check_feature(call, target, takes) if args.mode == "feature" else ([], [])
        with closing(connect()) as db:
            initialize_workshop(db)
        with running_http(connect) as url:
            call = checked(partial(post_json, url))
            for sheet in [ordinary, *sheets]:
                assert call("history", 200, sheet_id=sheet["sheet_id"]) == sheet
            for body, result in replays:
                assert call("audition", 200, **body) == result
    print(json.dumps({"mode": args.mode, "take_ids": takes, "ordinary": ordinary, "audition_sheets": sheets},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
