import json
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from production.api import post_json
from tests import WorkshopCase


class HttpTests(WorkshopCase):
    def test_json_request_errors_leave_domain_unchanged(self):
        before = self.counts()
        cases = [
            ('chapter_import', b'{"chapter_id":', 'application/json', 400, 'invalid_json'),
            ('chapter_import', b'{"chapter_id":"\\ud800","words":["x"]}', 'application/json', 400, 'invalid_json'),
            ('chapter_import', b'[]', 'application/json', 400, 'invalid_request'),
            ('chapter_import', b'{}', 'text/plain', 415, 'invalid_content_type'),
        ]
        for route, data, media, status, code in cases:
            with self.subTest(code=code):
                request = Request(f'{self.url}/{route}', data=data, headers={'Content-Type': media})
                with self.assertRaises(HTTPError) as raised:
                    urlopen(request, timeout=5)
                with raised.exception as response:
                    self.assertEqual(response.code, status)
                    self.assertEqual(response.headers.get_content_type(), 'application/json')
                    self.assertEqual(json.load(response)['error'], code)
        self.assertEqual(self.request('chapter_import', 400, chapter_id='no-words')['error'], 'invalid_request')
        self.assertEqual(self.request('unknown_route', 404)['error'], 'route_not_found')
        self.assertEqual(self.counts(), before)

    def test_concurrent_edits_have_one_current_winner(self):
        base, _ = self.prepare('race', ['甲'])
        inputs = [{'chapter_id': 'race', 'base_revision_id': base, 'action': 'insert', 'at': 1, 'words': [word]}
                  for word in ('乙', '丙')]
        counts = self.counts()
        with ThreadPoolExecutor(max_workers=2) as executor:
            responses = list(executor.map(lambda data: post_json(self.url, 'edit', data), inputs))
        self.assertEqual(sorted(status for status, _ in responses), [201, 409])
        winner = next(result for status, result in responses if status == 201)
        loser = next(result for status, result in responses if status == 409)
        self.assertEqual(loser['error'], 'stale_revision')
        self.assertEqual(loser['current_revision_id'], winner['revision_id'])
        self.assertIn(winner['words'], [['甲', '乙'], ['甲', '丙']])
        self.assertEqual(self.request('current', chapter_id='race'), winner)
        final = self.counts()
        self.assertEqual(final['revisions'], counts['revisions'] + 1)
        self.assertEqual(final['word_origins'], counts['word_origins'] + 1)
