from collections import Counter

from sessions.claims import list_run_claims
from sessions.runs import get_run
from sessions.segments import get_run_segments


def _range_events(ranges):
    changes = Counter()
    for start, end in ranges:
        changes[start] += 1
        changes[end] -= 1
    return changes


def _append_range(destination, left, right):
    if destination and destination[-1][1] == left:
        destination[-1][1] = right
    else:
        destination.append([left, right])


def get_run_coverage(db, run_id):
    run = get_run(db, run_id)
    planned = [[segment.start, segment.end] for segment in get_run_segments(db, run_id)]
    plan_events = _range_events(planned)
    claim_events = _range_events(list_run_claims(db, run_id))
    boundaries = sorted(plan_events.keys() | claim_events.keys())
    claimed = []
    unclaimed = []
    plan_count = 0
    claim_count = 0
    for left, right in zip(boundaries, boundaries[1:]):
        plan_count += plan_events[left]
        claim_count += claim_events[left]
        if plan_count:
            _append_range(claimed if claim_count else unclaimed, left, right)
    return {
        'run_id': run_id,
        'chapter_id': run.chapter_id,
        'revision_id': run.revision_id,
        'planned': planned,
        'claimed': claimed,
        'unclaimed': unclaimed,
    }
