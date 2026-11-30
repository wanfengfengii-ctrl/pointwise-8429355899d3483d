from tests import WorkshopCase


class SessionTests(WorkshopCase):
    def test_invalid_claim(self):
        revision, run = self.prepare('parts', ['一', '二', '三', '四'], [[0, 2], [2, 3]])
        moved = self.edit('parts', revision, 'insert', at=4, words=['五'])
        baseline = self.request('run_coverage', run_id=run)
        counts = self.counts()
        requests = [
            (revision, 1, 1, 400, 'invalid_range'),
            (revision, 1, 5, 400, 'invalid_range'),
            (moved['revision_id'], 0, 1, 409, 'run_revision_mismatch'),
            (revision, 1, 3, 400, 'unplanned_range'),
        ]
        for revision_id, start, end, status, code in requests:
            with self.subTest(code=code, start=start, end=end):
                error = self.request('claim', status, run_id=run, revision_id=revision_id,
                                     start=start, end=end, reader='唐')
                self.assertEqual(error['error'], code)
                self.assertNotIn('claim_id', error)
        self.assertEqual(self.request('run_coverage', run_id=run), baseline)
        self.assertEqual(self.counts(), counts)

    def test_run_coverage(self):
        revision, run = self.prepare('parts', ['甲', '乙', '丙', '丁', '戊', '己', '庚', '辛'],
                                     [[0, 4], [2, 6], [7, 8]])
        self.assertEqual(self.request('run_coverage', run_id=run)['unclaimed'], [[0, 6], [7, 8]])
        self.claim(run, revision, 1, 3)
        self.claim(run, revision, 2, 4)
        self.claim(run, revision, 7, 8)
        actual = self.request('run_coverage', run_id=run)
        self.scenario('v1.run_coverage', {'planned': [[0, 4], [2, 6], [7, 8]],
                                         'claims': [[1, 3], [2, 4], [7, 8]]},
                      [[1, 4], [7, 8]], actual['claimed'], [[0, 1], [4, 6]], actual['unclaimed'],
                      ['sessions/claims.py', 'sessions/coverage.py'],
                      '逐个词位画出计划和领取范围，合并相邻且均已领或均未领的计划词位。')
        self.assertEqual(actual['planned'], [[0, 4], [2, 6], [7, 8]])

    def test_plan_batch_is_atomic(self):
        _, run = self.prepare('plan', ['甲', '乙', '丙'], [[0, 1]])
        baseline = self.request('run_coverage', run_id=run)
        self.assertEqual(self.request('plan_segments', 400, run_id=run, ranges=[[1, 2], [2, 4]])['error'],
                         'invalid_range')
        self.assertEqual(self.request('run_coverage', run_id=run), baseline)
        result = self.request('plan_segments', 201, run_id=run, ranges=[[0, 1], [1, 3]])
        self.assertEqual(result['segments'], [[0, 1], [1, 3]])
