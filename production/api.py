import inspect
import json
from contextlib import closing, contextmanager
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from chapter.edits import edit_chapter
from chapter.imports import import_chapter
from chapter.reading import get_current_revision, get_revision
from chapter.revisions import WorkshopError
from audition.service import dispatch_audition
from production.history import get_sheet
from production.issue import publish_sheet
from review.decisions import get_review, review_take
from review.reuse import available_takes
from sessions.claims import claim_segment, get_claim
from sessions.coverage import get_run_coverage
from sessions.runs import open_run
from sessions.segments import plan_segments
from takes.intake import record_take
from takes.lookup import get_take, get_take_alternates


def _available(db, chapter_id, revision_id):
    takes = available_takes(db, chapter_id, revision_id)
    return {'chapter_id': chapter_id, 'revision_id': revision_id, 'takes': [take.as_json() for take in takes]}


def _add_plan(db, run_id, ranges):
    segments = plan_segments(db, run_id, ranges)
    return {'run_id': run_id, 'segments': [[segment.start, segment.end] for segment in segments]}


def _read_take(db, take_id):
    take = get_take(db, take_id)
    return {**take.as_json(include_sample=True), 'alternate_take_ids': get_take_alternates(db, take_id)}


def _present(result):
    return result.as_json() if hasattr(result, 'as_json') else result


_ROUTES = {
    '/chapter_import': (201, import_chapter),
    '/edit': (201, edit_chapter),
    '/claim': (201, claim_segment),
    '/record': (201, record_take),
    '/review_take': (201, review_take),
    '/available': (200, _available),
    '/publish': (201, publish_sheet),
    '/history': (200, get_sheet),
    '/revision': (200, get_revision),
    '/current': (200, get_current_revision),
    '/open_run': (201, open_run),
    '/plan_segments': (201, _add_plan),
    '/run_coverage': (200, get_run_coverage),
    '/get_claim': (200, get_claim),
    '/get_take': (200, _read_take),
    '/get_review': (200, get_review),
}


def dispatch_request(db, method, path, body):
    if method != 'POST':
        return 405, {'error': 'method_not_allowed', 'message': 'Use POST with a JSON object'}
    if path == '/audition':
        if not isinstance(body, dict):
            return 400, {'error': 'invalid_request', 'message': 'Expected a JSON object'}
        try:
            with db:
                db.execute('BEGIN IMMEDIATE')
                status, response = dispatch_audition(db, body)
        except WorkshopError as error:
            return error.status, error.body
        return status, response
    route = _ROUTES.get(path)
    if route is None:
        return 404, {'error': 'route_not_found', 'message': 'Unknown workshop route'}
    if not isinstance(body, dict):
        return 400, {'error': 'invalid_request', 'message': 'Expected a JSON object'}
    status, operation = route
    try:
        arguments = inspect.signature(operation).bind(db, **body)
    except TypeError:
        return 400, {'error': 'invalid_request', 'message': 'Missing or unexpected request fields'}
    try:
        with db:
            db.execute('BEGIN IMMEDIATE' if status == 201 else 'BEGIN')
            result = operation(*arguments.args, **arguments.kwargs)
            response = asdict(result) if operation is open_run else _present(result)
    except WorkshopError as error:
        return error.status, error.body
    return status, response


def make_handler(connect):
    class WorkshopHandler(BaseHTTPRequestHandler):
        def _send_json(self, status, body):
            encoded = json.dumps(body, ensure_ascii=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def do_POST(self):
            if self.headers.get_content_type() != 'application/json':
                self._send_json(415, {'error': 'invalid_content_type', 'message': 'Use application/json'})
                return
            try:
                size = int(self.headers.get('Content-Length', ''))
                if size < 0:
                    raise ValueError('negative content length')
            except ValueError:
                self._send_json(400, {'error': 'invalid_length', 'message': 'Provide a valid content length'})
                return
            if size > 1024 * 1024:
                self._send_json(413, {'error': 'body_too_large', 'message': 'JSON request exceeds 1 MiB'})
                return
            try:
                raw = self.rfile.read(size)
                if len(raw) != size:
                    raise ValueError('incomplete request body')
                body = json.loads(raw.decode('utf-8'))
                json.dumps(body, ensure_ascii=False, allow_nan=False).encode('utf-8')
            except (ValueError, RecursionError):
                self._send_json(400, {'error': 'invalid_json', 'message': 'Expected valid UTF-8 JSON'})
                return
            with closing(connect()) as db:
                status, result = dispatch_request(db, 'POST', self.path, body)
            self._send_json(status, result)

        def do_GET(self):
            self._send_json(405, {'error': 'method_not_allowed', 'message': 'Use POST with a JSON object'})

        def log_message(self, format, *args):
            return

    return WorkshopHandler


def serve_http(connect, port=8765):
    with ThreadingHTTPServer(('127.0.0.1', port), make_handler(connect)) as server:
        server.serve_forever()


@contextmanager
def running_http(connect):
    with ThreadingHTTPServer(('127.0.0.1', 0), make_handler(connect)) as server:
        worker = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
        worker.start()
        try:
            yield f'http://127.0.0.1:{server.server_port}'
        finally:
            server.shutdown()
            worker.join()


def post_json(base_url, route, body):
    request = Request(base_url + '/' + route, data=json.dumps(body).encode('utf-8'),
                      headers={'Content-Type': 'application/json'}, method='POST')
    try:
        response = urlopen(request, timeout=5)
    except HTTPError as failure:
        response = failure
    with response:
        return response.status, json.load(response)
