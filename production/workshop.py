import argparse
import json
import sqlite3
from contextlib import closing
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

from chapter.imports import import_chapter
from chapter.revisions import install_revision_tables
from chapter.word_origins import install_origin_table
from audition.storage import install_audition_tables
from production.api import post_json, running_http, serve_http
from production.issue import install_sheet_tables
from review.decisions import install_review_tables
from sessions.claims import install_claim_tables
from sessions.runs import install_run_tables, open_run
from sessions.segments import install_segment_tables, plan_segments
from takes.intake import install_take_tables


_SAMPLE_DIR = Path(__file__).resolve().parents[1] / 'samples'


def open_workshop(path):
    db = sqlite3.connect(path, timeout=5, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    return db


def seed_workshop(db):
    marker = db.execute('SELECT run_id FROM workshop_seeds WHERE seed_name = ?', ('reading-garden-v1',)).fetchone()
    if marker is not None:
        return marker['run_id']
    fixture = json.loads((_SAMPLE_DIR / 'chapter.json').read_text(encoding='utf-8'))
    revision = import_chapter(db, fixture['chapter_id'], fixture['words'])
    run = open_run(db, revision.chapter_id, revision.revision_id)
    plan_segments(db, run.run_id, fixture['ranges'])
    db.execute('INSERT INTO workshop_seeds(seed_name, run_id) VALUES (?, ?)', ('reading-garden-v1', run.run_id))
    return run.run_id


def initialize_workshop(db):
    with db:
        db.execute('BEGIN IMMEDIATE')
        install_origin_table(db)
        install_revision_tables(db)
        install_run_tables(db)
        install_segment_tables(db)
        install_claim_tables(db)
        install_take_tables(db)
        install_review_tables(db)
        install_sheet_tables(db)
        install_audition_tables(db)
        db.execute('''
            CREATE TABLE IF NOT EXISTS workshop_seeds (
                seed_name TEXT PRIMARY KEY NOT NULL,
                run_id INTEGER NOT NULL REFERENCES runs(run_id)
            )
        ''')
        return seed_workshop(db)


def _call(base_url, route, expected_status, **body):
    status, result = post_json(base_url, route, body)
    if status != expected_status:
        raise RuntimeError(f'{route} returned {status}: {result}')
    return result


def _record_span(base_url, run_id, revision_id, start, end, reader, sample):
    claim = _call(base_url, 'claim', 201, run_id=run_id, revision_id=revision_id,
                  start=start, end=end, reader=reader)
    take = _call(base_url, 'record', 201, claim_id=claim['claim_id'], sample=sample)
    _call(base_url, 'review_take', 201, take_id=take['take_id'], verdict='approved')
    return take['take_id']


def _demo():
    fixture = json.loads((_SAMPLE_DIR / 'chapter.json').read_text(encoding='utf-8'))
    sample = (_SAMPLE_DIR / 'take.b64').read_text(encoding='ascii').strip()
    chapter = fixture['chapter_id']
    with TemporaryDirectory(prefix='reading-workshop-') as directory:
        connect = partial(open_workshop, Path(directory) / 'demo.sqlite3')
        with closing(connect()) as db:
            seeded_run = initialize_workshop(db)
        with running_http(connect) as url:
            source = _call(url, 'current', 200, chapter_id=chapter)
            original_id = source['revision_id']
            opening = _record_span(url, seeded_run, original_id, 0, 4, '林', sample)
            ending = _record_span(url, seeded_run, original_id, 4, 7, '周', sample)
            old_sheet = _call(url, 'publish', 201, chapter_id=chapter, revision_id=original_id,
                              take_ids=[ending, opening])
            moved = _call(url, 'edit', 201, chapter_id=chapter, base_revision_id=original_id,
                          action='move', start=4, end=7, at=0)
            current = _call(url, 'edit', 201, chapter_id=chapter, base_revision_id=moved['revision_id'],
                            action='insert', at=7, words=['请', '向', '左'])
            current_id = current['revision_id']
            pending = _call(url, 'available', 200, chapter_id=chapter, revision_id=current_id)
            gap = _call(url, 'publish', 422, chapter_id=chapter, revision_id=current_id, take_ids=[opening, ending])
            run = _call(url, 'open_run', 201, chapter_id=chapter, revision_id=current_id)
            _call(url, 'plan_segments', 201, run_id=run['run_id'], ranges=gap['missing'])
            replacement = _record_span(url, run['run_id'], current_id, 7, 10, '陆', sample)
            new_sheet = _call(url, 'publish', 201, chapter_id=chapter, revision_id=current_id,
                              take_ids=[opening, replacement, ending])
        with closing(connect()) as db:
            initialize_workshop(db)
        with running_http(connect) as url:
            restored = _call(url, 'history', 200, sheet_id=old_sheet['sheet_id'])
            restored_new = _call(url, 'history', 200, sheet_id=new_sheet['sheet_id'])
            available = _call(url, 'available', 200, chapter_id=chapter, revision_id=current_id)

    expected = {'before_retake': [[ending, [0, 3]], [opening, [3, 7]]], 'missing': [[7, 10]],
                'after_reopen': [[ending, [0, 3]], [opening, [3, 7]], [replacement, [7, 10]]]}
    actual = {'before_retake': [[item['take_id'], item['range']] for item in pending['takes']],
              'missing': gap['missing'],
              'after_reopen': [[item['take_id'], item['range']] for item in available['takes']]}
    line_ranges = [line['range'] for line in new_sheet['lines']]
    if (actual != expected or restored != old_sheet or restored_new != new_sheet
            or old_sheet['words'] != fixture['words'] or line_ranges != [[0, 3], [3, 7], [7, 10]]):
        raise RuntimeError('The sample workflow did not preserve coverage and frozen history')
    print(json.dumps({'old_sheet': restored, 'missing_before_retake': gap['missing'], 'new_sheet': restored_new},
                     ensure_ascii=False, indent=2))
    scenario = {
        'case_id': 'v8',
        'input': {'words': fixture['words'], 'move': [4, 7, 0], 'insert_at': 7, 'insert': ['请', '向', '左']},
        'expected': expected,
        'actual': actual,
        'downstream_expected': old_sheet,
        'downstream_actual': restored,
        'code_paths': ['chapter/edits.py', 'review/reuse.py', 'production/assembly.py', 'production/history.py'],
        'oracle': '手工移动原末三词并追加同文，核对整章补集和签发时原单的完整副本。',
    }
    print('POINTWISE_SCENARIO ' + json.dumps(scenario, ensure_ascii=False))


def main(argv=None):
    parser = argparse.ArgumentParser(description='Accessible reading workshop HTTP service')
    parser.add_argument('--db', type=Path, default=Path('.runtime/workshop.sqlite3'))
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('init')
    server = commands.add_parser('serve')
    server.add_argument('--port', type=int, default=8765)
    commands.add_parser('demo')
    args = parser.parse_args(argv)
    if args.command == 'demo':
        _demo()
        return
    args.db.parent.mkdir(parents=True, exist_ok=True)
    connect = partial(open_workshop, args.db)
    with closing(connect()) as db:
        run_id = initialize_workshop(db)
    if args.command == 'init':
        print(json.dumps({'seed_run_id': run_id}))
        return
    try:
        serve_http(connect, args.port)
    except KeyboardInterrupt:
        return


if __name__ == '__main__':
    main()
