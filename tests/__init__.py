import json
import unittest
from contextlib import closing
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

from production.api import post_json, running_http
from production.workshop import initialize_workshop, open_workshop


SAMPLE = 'AAEC/w=='


class WorkshopCase(unittest.TestCase):
    def setUp(self):
        storage = TemporaryDirectory(prefix='workshop-test-')
        self.addCleanup(storage.cleanup)
        self.connect = partial(open_workshop, Path(storage.name) / 'test.sqlite3')
        self.seed_run_id = self.reinitialize()
        self.server = None
        self.addCleanup(self.stop_service)
        self.start_service()

    def reinitialize(self):
        with closing(self.connect()) as db:
            return initialize_workshop(db)

    def start_service(self):
        server = running_http(self.connect)
        self.url = server.__enter__()
        self.server = server

    def stop_service(self):
        if self.server is not None:
            self.server.__exit__(None, None, None)
            self.server = None

    def request(self, route, status=200, **body):
        actual_status, response = post_json(self.url, route, body)
        self.assertEqual(actual_status, status, response)
        return response

    def prepare(self, chapter_id, words, ranges=None):
        revision = self.request('chapter_import', 201, chapter_id=chapter_id, words=words)['revision_id']
        run = self.request('open_run', 201, chapter_id=chapter_id, revision_id=revision)['run_id']
        if ranges is None:
            ranges = [[0, len(words)]]
        self.request('plan_segments', 201, run_id=run, ranges=ranges)
        return revision, run

    def claim(self, run_id, revision_id, start, end, reader='林'):
        return self.request('claim', 201, run_id=run_id, revision_id=revision_id,
                            start=start, end=end, reader=reader)

    def record(self, claim_id, sample=SAMPLE):
        return self.request('record', 201, claim_id=claim_id, sample=sample)

    def approve(self, take_id):
        return self.request('review_take', 201, take_id=take_id, verdict='approved')

    def approved_span(self, run_id, revision_id, start, end):
        claim = self.claim(run_id, revision_id, start, end)
        take = self.record(claim['claim_id'])['take_id']
        return take, self.approve(take)['review_id']

    def edit(self, chapter_id, base_revision_id, action, **fields):
        return self.request('edit', 201, chapter_id=chapter_id, base_revision_id=base_revision_id,
                            action=action, **fields)

    def choices(self, chapter_id, revision_id):
        result = self.request('available', chapter_id=chapter_id, revision_id=revision_id)
        self.assertEqual(result['revision_id'], revision_id)
        return result['takes']

    def publish(self, chapter_id, revision_id, take_ids, status=201):
        return self.request('publish', status, chapter_id=chapter_id, revision_id=revision_id,
                            take_ids=take_ids)

    def counts(self):
        tables = ('chapters', 'revisions', 'word_origins', 'claims', 'takes', 'reviews', 'sheets', 'sheet_lines')
        with closing(self.connect()) as db:
            return {table: db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0] for table in tables}

    def scenario(self, case_id, inputs, expected, actual, downstream_expected, downstream_actual, code_paths, oracle):
        self.assertEqual(expected, actual)
        self.assertEqual(downstream_expected, downstream_actual)
        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': case_id,
            'input': inputs,
            'expected': expected,
            'actual': actual,
            'downstream_expected': downstream_expected,
            'downstream_actual': downstream_actual,
            'code_paths': code_paths,
            'oracle': oracle,
        }, ensure_ascii=False, sort_keys=True))
