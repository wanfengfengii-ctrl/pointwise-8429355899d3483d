from tests import WorkshopCase


class ChapterTests(WorkshopCase):
    def test_claim_pins_revision(self):
        chapter = 'garden-read'
        before = self.request('current', chapter_id=chapter)
        claim = self.claim(self.seed_run_id, before['revision_id'], 0, 1)
        after = self.edit(chapter, before['revision_id'], 'insert', at=0, words=['新导语'])
        self.assertEqual(self.reinitialize(), self.seed_run_id)
        saved = self.request('get_claim', claim_id=claim['claim_id'])
        self.assertEqual(saved, claim)
        self.assertEqual(saved['revision_id'], before['revision_id'])
        self.assertEqual(saved['words'], ['前言'])
        self.assertEqual(self.request('current', chapter_id=chapter), after)
        self.assertEqual(after['words'][:2], ['新导语', '前言'])
        self.assertEqual(self.request('revision', chapter_id=chapter, revision_id=before['revision_id']), before)

    def test_import_conflict(self):
        first = self.request('chapter_import', 201, chapter_id='first', words=['甲', '甲'])
        counts = self.counts()
        duplicate = self.request('chapter_import', 409, chapter_id='first', words=['乙'])
        self.assertEqual(duplicate['error'], 'chapter_exists')
        for words in ([], [''], [3], ['甲', None]):
            with self.subTest(words=words):
                invalid = self.request('chapter_import', 400, chapter_id='invalid', words=words)
                self.assertEqual(invalid['error'], 'invalid_words')
        self.assertEqual(self.request('current', 404, chapter_id='invalid')['error'], 'chapter_not_found')
        self.assertEqual(self.request('current', chapter_id='first'), first)
        self.assertEqual(self.counts(), counts)

    def test_stale_edit(self):
        initial, _ = self.prepare('walk', ['甲', '乙'])
        saved = self.edit('walk', initial, 'insert', at=1, words=['先'])
        counts = self.counts()
        error = self.request('edit', 409, chapter_id='walk', base_revision_id=initial,
                             action='delete', start=0, end=1)
        self.assertEqual(error['error'], 'stale_revision')
        self.assertEqual(error['current_revision_id'], saved['revision_id'])
        self.assertEqual(self.request('current', chapter_id='walk'), saved)
        self.assertEqual(saved['words'], ['甲', '先', '乙'])
        self.assertEqual(self.counts(), counts)

    def test_invalid_range(self):
        revision, _ = self.prepare('range', ['甲', '乙', '丙'])
        original = self.request('current', chapter_id='range')
        counts = self.counts()
        commands = [
            ('delete', {'start': 1, 'end': 1}, 'invalid_range'),
            ('delete', {'start': 2, 'end': 1}, 'invalid_range'),
            ('move', {'start': 0, 'end': 4, 'at': 0}, 'invalid_range'),
            ('move', {'start': 0, 'end': 1, 'at': 4}, 'invalid_boundary'),
            ('copy', {'start': False, 'end': 1, 'at': 3}, 'invalid_range'),
            ('copy', {'start': 0, 'end': 1, 'at': 1.0}, 'invalid_boundary'),
            ('insert', {'at': -1, 'words': ['丁']}, 'invalid_boundary'),
            ('insert', {'at': 3, 'words': []}, 'invalid_words'),
        ]
        for action, fields, code in commands:
            with self.subTest(action=action, fields=fields):
                response = self.request('edit', 400, chapter_id='range', base_revision_id=revision,
                                        action=action, **fields)
                self.assertEqual(response['error'], code)
        self.assertEqual(self.request('current', chapter_id='range'), original)
        self.assertEqual(self.counts(), counts)

    def test_edit_boundaries(self):
        initial, _ = self.prepare('boundary', ['甲', '乙', '丙', '丁'])
        last = self.edit('boundary', initial, 'move', start=0, end=2, at=4)
        self.assertEqual(last['words'], ['丙', '丁', '甲', '乙'])
        previous = last['revision_id']
        for at in (1, 2, 3):
            moved = self.edit('boundary', previous, 'move', start=1, end=3, at=at)
            self.assertEqual(moved['parent_id'], previous)
            self.assertNotEqual(moved['revision_id'], previous)
            self.assertEqual(moved['words'], last['words'])
            previous = moved['revision_id']
        copied = self.edit('boundary', previous, 'copy', start=1, end=2, at=4)
        self.assertEqual(copied['words'], ['丙', '丁', '甲', '乙', '丁'])
        cleared = self.edit('boundary', copied['revision_id'], 'delete', start=0, end=5)
        self.assertEqual(cleared['words'], [])
        self.assertEqual(self.request('current', chapter_id='boundary'), cleared)
