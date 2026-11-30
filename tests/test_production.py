from tests import WorkshopCase


class ProductionTests(WorkshopCase):
    def _coverage_rejection(self, chapter, revision, take_ids, *, missing, overlaps=(), unavailable=()):
        before = self.counts()
        response = self.publish(chapter, revision, take_ids, status=422)
        self.assertEqual(response['error'], 'incomplete')
        self.assertEqual(response['revision_id'], revision)
        self.assertEqual(response['missing'], missing)
        self.assertEqual(response['overlaps'], list(overlaps))
        self.assertEqual(response['unavailable'], list(unavailable))
        self.assertNotIn('sheet_id', response)
        self.assertEqual(self.counts(), before)
        return response

    def test_same_text_different_history(self):
        phrase = ['请', '向', '左']
        original = ['序言'] + phrase + phrase
        histories = [('moved-approved', 4, 7, 7), ('moved-other', 1, 4, 4)]
        expected_spans = [[0, 3], [7, 10]]
        expected_gaps = [[[3, 10]], [[0, 7]]]
        expected = []
        actual = []
        missing = []
        intermediate = []
        final = []
        for index, (chapter, start, end, at) in enumerate(histories):
            base, run = self.prepare(chapter, original)
            take_id, approval_id = self.approved_span(run, base, 4, 7)
            moved = self.edit(chapter, base, 'move', start=start, end=end, at=0)
            target = self.edit(chapter, moved['revision_id'], 'insert', at=at, words=phrase)
            intermediate.append(moved['words'])
            final.append(target['words'])
            choices = self.choices(chapter, target['revision_id'])
            reply = self.publish(chapter, target['revision_id'], [take_id], status=422)
            self.assertEqual(reply['error'], 'incomplete')
            self.assertNotIn('sheet_id', reply)
            self.assertEqual(reply['overlaps'], [])
            self.assertEqual(reply['unavailable'], [])
            self.assertEqual([choice['source']['revision_id'] for choice in choices], [base])
            self.assertEqual([choice['source']['range'] for choice in choices], [[4, 7]])
            expected.append([{'range': expected_spans[index], 'take_id': take_id, 'approval_id': approval_id}])
            actual.append([{key: choice[key] for key in ('range', 'take_id', 'approval_id')} for choice in choices])
            missing.append(reply['missing'])
        self.assertEqual(intermediate, [phrase + ['序言'] + phrase] * 2)
        self.assertEqual(final, [phrase + ['序言'] + phrase + phrase] * 2)
        self.scenario('v5', {'original': original, 'approved_range': [4, 7],
                             'histories': [{'move': [4, 7, 0], 'insert': [7, phrase]},
                                           {'move': [1, 4, 0], 'insert': [4, phrase]}]},
                      expected, actual, expected_gaps, missing,
                      ['chapter/edits.py', 'chapter/revisions.py', 'review/projection.py',
                       'review/reuse.py', 'production/selections.py', 'review/gaps.py'],
                      '标出原末三词，逐次搬移或插入，再从十个词位中手工扣除适用段。')
        self.assertEqual(self.counts()['sheets'], 0)

    def test_copy_origin(self):
        base, run = self.prepare('copy', ['请', '向', '左'])
        take, approval = self.approved_span(run, base, 0, 3)
        target = self.edit('copy', base, 'copy', start=0, end=3, at=0)
        self.assertEqual(target['words'], ['请', '向', '左', '请', '向', '左'])
        choices = self.choices('copy', target['revision_id'])
        self.assertEqual([(item['range'], item['take_id'], item['approval_id']) for item in choices],
                         [([3, 6], take, approval)])
        self._coverage_rejection('copy', target['revision_id'], [take], missing=[[0, 3]])

    def test_interrupted_span(self):
        chapter = 'interrupted'
        base, run = self.prepare(chapter, ['请', '向', '左'])
        take, approval = self.approved_span(run, base, 0, 3)
        source = self.request('get_take', take_id=take)['source']
        interrupted = self.edit(chapter, base, 'insert', at=1, words=['先'])['revision_id']
        absent = self.choices(chapter, interrupted)
        inapplicable = [{'take_id': take, 'reason': 'not_applicable', 'source': source}]
        gap = self._coverage_rejection(chapter, interrupted, [take], missing=[[0, 4]], unavailable=inapplicable)
        recovered = self.edit(chapter, interrupted, 'delete', start=1, end=2)['revision_id']
        usable = self.choices(chapter, recovered)
        issued = self.publish(chapter, recovered, [take])
        removed = self.edit(chapter, recovered, 'delete', start=1, end=2)['revision_id']
        retyped = self.edit(chapter, removed, 'insert', at=1, words=['向'])
        self.assertEqual(retyped['words'], ['请', '向', '左'])
        final = self.choices(chapter, retyped['revision_id'])
        final_gap = self._coverage_rejection(chapter, retyped['revision_id'], [take], missing=[[0, 3]],
                                             unavailable=inapplicable)
        self.assertEqual(self.request('get_review', review_id=approval)['verdict'], 'approved')
        self.assertEqual(self.request('history', sheet_id=issued['sheet_id']), issued)
        self.scenario('v6', {'words': ['请', '向', '左'], 'approved_range': [0, 3],
                             'edits': [['insert', 1, ['先']], ['delete', 1, 2],
                                       ['delete', 1, 2], ['insert', 1, ['向']]]},
                      [[], [[take, approval, [0, 3]]], []],
                      [[[item['take_id'], item['approval_id'], item['range']] for item in result]
                       for result in (absent, usable, final)],
                      [[[0, 4]], [[0, 3]], [[0, 3]]],
                      [gap['missing'], [line['range'] for line in issued['lines']], final_gap['missing']],
                      ['chapter/edits.py', 'review/scopes.py', 'review/projection.py', 'production/issue.py'],
                      '保留原三词标记，插词断开、删除插词接合、删除原词再写同文则丢失标记。')

    def test_recovered(self):
        base, run = self.prepare('recover', ['请', '向', '左', '停'])
        take, approval = self.approved_span(run, base, 0, 3)
        split = self.edit('recover', base, 'insert', at=1, words=['先'])['revision_id']
        self.assertEqual(self.choices('recover', split), [])
        self.stop_service()
        self.start_service()
        joined = self.edit('recover', split, 'delete', start=1, end=2)['revision_id']
        moved = self.edit('recover', joined, 'move', start=0, end=3, at=4)['revision_id']
        self.assertEqual([(item['take_id'], item['approval_id'], item['range'])
                          for item in self.choices('recover', moved)], [(take, approval, [1, 4])])
        self._coverage_rejection('recover', moved, [take], missing=[[0, 1]])

    def test_reordered_members(self):
        base, run = self.prepare('order', ['请', '向', '左'])
        take, approval = self.approved_span(run, base, 0, 3)
        reordered = self.edit('order', base, 'move', start=1, end=2, at=0)
        self.assertEqual(reordered['words'], ['向', '请', '左'])
        self.assertEqual(self.choices('order', reordered['revision_id']), [])
        restored = self.edit('order', reordered['revision_id'], 'move', start=0, end=1, at=2)
        self.assertEqual([item['approval_id'] for item in self.choices('order', restored['revision_id'])], [approval])
        self.assertEqual(self.publish('order', restored['revision_id'], [take])['lines'][0]['range'], [0, 3])

    def test_incomplete_sheet(self):
        base, run = self.prepare('tail', ['一', '二', '三', '四'])
        take, _ = self.approved_span(run, base, 0, 2)
        self._coverage_rejection('tail', base, [take], missing=[[2, 4]])
        self._coverage_rejection('tail', base, [], missing=[[0, 4]])

    def test_overlap(self):
        base, run = self.prepare('overlap', ['一', '二', '三', '四'])
        left, _ = self.approved_span(run, base, 0, 3)
        right, _ = self.approved_span(run, base, 2, 4)
        self._coverage_rejection('overlap', base, [right, left], missing=[], overlaps=[[2, 3]])
        self._coverage_rejection('overlap', base, [right, right, left], missing=[], overlaps=[[2, 4]])

    def test_unavailable_choice(self):
        base, run = self.prepare('unavailable', ['一', '二', '三'])
        take, _ = self.approved_span(run, base, 0, 2)
        changed = self.edit('unavailable', base, 'delete', start=0, end=1)['revision_id']
        self._coverage_rejection('unavailable', changed, [take, 99999], missing=[[0, 2]], unavailable=[
            {'take_id': take, 'reason': 'not_applicable', 'source': self.request('get_take', take_id=take)['source']},
            {'take_id': 99999, 'reason': 'take_not_found'},
        ])

    def test_empty_target(self):
        base, run = self.prepare('zero', ['甲'])
        take, _ = self.approved_span(run, base, 0, 1)
        zero = self.edit('zero', base, 'delete', start=0, end=1)['revision_id']
        self.assertEqual(self.choices('zero', zero), [])
        empty_run = self.request('open_run', 201, chapter_id='zero', revision_id=zero)['run_id']
        self.assertEqual(self.request('claim', 400, run_id=empty_run, revision_id=zero,
                                      start=0, end=0, reader='唐')['error'], 'invalid_range')
        self._coverage_rejection('zero', zero, [take], missing=[], unavailable=[
            {'take_id': take, 'reason': 'not_applicable', 'source': self.request('get_take', take_id=take)['source']},
        ])
        issued = self.publish('zero', zero, [])
        self.assertEqual(issued['words'], [])
        self.assertEqual(issued['lines'], [])
        self.assertEqual(self.request('history', sheet_id=issued['sheet_id']), issued)

    def test_sorted_lines(self):
        base, run = self.prepare('sort', ['甲', '乙', '丙'])
        late, late_approval = self.approved_span(run, base, 2, 3)
        early, early_approval = self.approved_span(run, base, 0, 2)
        self.assertEqual([item['take_id'] for item in self.choices('sort', base)], [early, late])
        sheet = self.publish('sort', base, [late, early])
        self.assertEqual([(line['line_number'], line['take_id'], line['approval_id'], line['range'])
                          for line in sheet['lines']], [(1, early, early_approval, [0, 2]),
                                                        (2, late, late_approval, [2, 3])])

    def test_frozen_sheet(self):
        chapter = 'freeze'
        base, run = self.prepare(chapter, ['甲', '乙', '丙'])
        first, first_approval = self.approved_span(run, base, 0, 1)
        second, second_approval = self.approved_span(run, base, 1, 3)
        original = self.publish(chapter, base, [second, first])
        moved = self.edit(chapter, base, 'move', start=1, end=3, at=0)
        self.stop_service()
        self.reinitialize()
        self.start_service()
        old = self.request('history', sheet_id=original['sheet_id'])
        self.assertEqual(old, original)
        self.assertEqual(old['revision_id'], base)
        self.assertEqual(old['words'], ['甲', '乙', '丙'])
        self.assertEqual(self.request('current', chapter_id=chapter), moved)
        choices = self.choices(chapter, moved['revision_id'])
        self.assertEqual([(item['take_id'], item['approval_id'], item['range']) for item in choices],
                         [(second, second_approval, [0, 2]), (first, first_approval, [2, 3])])
        bad_edit = self.request('edit', 409, chapter_id=chapter, base_revision_id=base,
                                action='delete', start=0, end=1)
        self.assertEqual(bad_edit['current_revision_id'], moved['revision_id'])
        self.assertEqual(self.request('current', chapter_id=chapter), moved)
        self.assertEqual(self.choices(chapter, moved['revision_id']), choices)
        new = self.publish(chapter, moved['revision_id'], [first, second])
        self.assertNotEqual(new['sheet_id'], old['sheet_id'])
        self.assertEqual(new['words'], ['乙', '丙', '甲'])
        self.assertEqual([line['source']['range'] for line in new['lines']], [[1, 3], [0, 1]])
        self.assertEqual([line['range'] for line in new['lines']], [[0, 2], [2, 3]])
        self.assertEqual(self.request('history', sheet_id=old['sheet_id']), original)

    def test_stale_publish(self):
        base, run = self.prepare('stale-publish', ['甲'])
        take, _ = self.approved_span(run, base, 0, 1)
        after = self.edit('stale-publish', base, 'insert', at=0, words=['新'])
        counts = self.counts()
        result = self.publish('stale-publish', base, [take], status=409)
        self.assertEqual(result['error'], 'stale_revision')
        self.assertEqual(result['current_revision_id'], after['revision_id'])
        self.assertEqual(self.counts(), counts)

    def test_unknown_sheet(self):
        error = self.request('history', 404, sheet_id=99999)
        self.assertEqual(error['error'], 'sheet_not_found')
