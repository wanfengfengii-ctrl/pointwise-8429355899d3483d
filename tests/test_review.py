import base64

from tests import SAMPLE, WorkshopCase


class ReviewTests(WorkshopCase):
    def test_approved_original(self):
        revision, run = self.prepare('turn', ['先', '向', '左'])
        claim = self.claim(run, revision, 1, 3)
        take = self.record(claim['claim_id'])
        review = self.approve(take['take_id'])
        self.assertEqual(review['source'], take['source'])
        self.assertEqual(review['source']['range'], [1, 3])
        self.assertEqual(self.choices('turn', revision), [{
            'take_id': take['take_id'], 'approval_id': review['review_id'],
            'range': [1, 3], 'source': take['source'],
        }])
        self.assertEqual(self.request('get_review', review_id=review['review_id']), review)

    def test_payload_roundtrip(self):
        revision, run = self.prepare('bytes', ['向', '左'])
        claim = self.claim(run, revision, 0, 2)
        take = self.record(claim['claim_id'])
        returned = self.request('get_take', take_id=take['take_id'])
        self.assertEqual(base64.b64decode(returned['sample']), b'\x00\x01\x02\xff')
        self.assertEqual(returned['sample'], SAMPLE)
        self.assertEqual(returned['source'], {'chapter_id': 'bytes', 'revision_id': revision,
                                              'claim_id': claim['claim_id'], 'range': [0, 2]})
        self.assertIsNone(returned['previous_take_id'])
        self.assertEqual(returned['alternate_take_ids'], [])

    def test_alternate_origin(self):
        revision, run = self.prepare('alternate', ['甲', '乙'])
        claim = self.claim(run, revision, 0, 2)
        earlier = self.record(claim['claim_id'])['take_id']
        later = self.record(claim['claim_id'], 'dHdv')['take_id']
        self.assertNotEqual(earlier, later)
        original = self.request('get_take', take_id=earlier)
        alternate = self.request('get_take', take_id=later)
        self.assertEqual(original['sample'], SAMPLE)
        self.assertEqual(base64.b64decode(alternate['sample']), b'two')
        self.assertEqual(alternate['previous_take_id'], earlier)
        self.assertEqual(original['alternate_take_ids'], [later])
        self.assertEqual(alternate['alternate_take_ids'], [earlier])
        self.assertEqual(original['source'], alternate['source'])
        approval = self.approve(earlier)
        self.assertEqual(approval['take_id'], earlier)
        self.assertEqual([(item['take_id'], item['approval_id']) for item in self.choices('alternate', revision)],
                         [(earlier, approval['review_id'])])

    def test_declined(self):
        revision, run = self.prepare('decline', ['甲'])
        claim = self.claim(run, revision, 0, 1)
        take = self.record(claim['claim_id'])
        result = self.request('review_take', 201, take_id=take['take_id'], verdict='declined')
        self.assertEqual(result['verdict'], 'declined')
        self.assertEqual(result['source'], take['source'])
        self.assertEqual(self.request('get_review', review_id=result['review_id']), result)
        self.assertEqual(self.choices('decline', revision), [])
        counts = self.counts()
        self.assertEqual(self.request('review_take', 400, take_id=take['take_id'], verdict='pending')['error'],
                         'invalid_verdict')
        self.assertEqual(self.counts(), counts)

    def test_repeated_review(self):
        revision, run = self.prepare('repeated', ['甲'])
        claim = self.claim(run, revision, 0, 1)
        take = self.record(claim['claim_id'])['take_id']
        self.request('review_take', 201, take_id=take, verdict='declined')
        first = self.approve(take)
        second = self.approve(take)
        self.assertNotEqual(first['review_id'], second['review_id'])
        self.assertEqual(self.request('get_review', review_id=second['review_id']), second)
        self.assertEqual([item['approval_id'] for item in self.choices('repeated', revision)],
                         [first['review_id']])

    def test_wrong_revision(self):
        left, run = self.prepare('left', ['同文'])
        right, _ = self.prepare('right', ['同文'])
        self.approved_span(run, left, 0, 1)
        for wrong in (right, 99999):
            error = self.request('available', 404, chapter_id='left', revision_id=wrong)
            self.assertEqual(error['error'], 'revision_not_found')
        self.assertEqual(self.choices('right', right), [])
        self.assertEqual(len(self.choices('left', left)), 1)

    def test_empty_recording(self):
        revision, run = self.prepare('empty', ['甲'])
        claim = self.claim(run, revision, 0, 1)
        counts = self.counts()
        response = self.request('record', 400, claim_id=claim['claim_id'], sample='')
        self.assertEqual(response['error'], 'empty_sample')
        self.assertNotIn('take_id', response)
        self.assertEqual(self.request('review_take', 404, take_id=1, verdict='approved')['error'], 'take_not_found')
        self.assertEqual(self.choices('empty', revision), [])
        self.assertEqual(self.counts(), counts)

    def test_bad_sample(self):
        revision, run = self.prepare('invalid', ['甲'])
        claim = self.claim(run, revision, 0, 1)
        counts = self.counts()
        for sample in ('!!!!', 'AA', '音', 'AA==\n', None):
            with self.subTest(sample=sample):
                result = self.request('record', 400, claim_id=claim['claim_id'], sample=sample)
                self.assertEqual(result['error'], 'invalid_sample')
        self.assertEqual(self.counts(), counts)
        self.assertEqual(self.choices('invalid', revision), [])

    def test_unknown_claim(self):
        counts = self.counts()
        result = self.request('record', 404, claim_id=99999, sample=SAMPLE)
        self.assertEqual(result['error'], 'claim_not_found')
        self.assertNotIn('take_id', result)
        self.assertEqual(self.counts(), counts)
