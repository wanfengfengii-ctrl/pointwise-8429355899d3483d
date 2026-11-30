from tests import WorkshopCase


class WorkshopTests(WorkshopCase):
    def test_reinitialize(self):
        seed = self.request('current', chapter_id='garden-read')
        revision = seed['revision_id']
        run = self.seed_run_id
        left = self.claim(run, revision, 0, 4)
        first = self.record(left['claim_id'])
        alternate = self.record(left['claim_id'], 'dHdv')
        approval = self.approve(first['take_id'])
        declined = self.request('review_take', 201, take_id=alternate['take_id'], verdict='declined')
        last, _ = self.approved_span(run, revision, 4, 7)
        issued = self.publish('garden-read', revision, [last, first['take_id']])
        edited = self.edit('garden-read', revision, 'insert', at=0, words=['补白'])
        counts = self.counts()
        routes = [
            ('get_claim', {'claim_id': left['claim_id']}),
            ('run_coverage', {'run_id': run}),
            ('get_take', {'take_id': first['take_id']}),
            ('get_take', {'take_id': alternate['take_id']}),
            ('get_review', {'review_id': approval['review_id']}),
            ('get_review', {'review_id': declined['review_id']}),
            ('history', {'sheet_id': issued['sheet_id']}),
            ('available', {'chapter_id': 'garden-read', 'revision_id': edited['revision_id']}),
        ]
        previous = [self.request(route, **request) for route, request in routes]
        self.stop_service()
        self.assertEqual(self.reinitialize(), run)
        self.assertEqual(self.reinitialize(), run)
        self.start_service()
        self.assertEqual(self.counts(), counts)
        self.assertEqual(self.request('current', chapter_id='garden-read'), edited)
        self.assertEqual([self.request(route, **request) for route, request in routes], previous)
        self.assertEqual(previous[0]['words'], ['前言', '请', '向', '左'])
        self.assertEqual(previous[2]['alternate_take_ids'], [alternate['take_id']])
        self.assertEqual(previous[3]['sample'], 'dHdv')
        self.assertEqual(previous[6], issued)
        self.assertEqual([take['range'] for take in previous[7]['takes']], [[1, 5], [5, 8]])
