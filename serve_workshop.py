import argparse
from contextlib import closing
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

from production.api import make_handler
from production.workshop import initialize_workshop, open_workshop


def main():
    parser = argparse.ArgumentParser(description="Serve the workshop HTTP API")
    parser.add_argument("--host", choices=("127.0.0.1",), required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--db", type=Path, default=Path(".runtime/workshop.sqlite3"))
    args = parser.parse_args()
    args.db.parent.mkdir(parents=True, exist_ok=True)
    connect = partial(open_workshop, args.db)
    with closing(connect()) as db:
        initialize_workshop(db)

    class ReadyHandler(make_handler(connect)):
        def do_GET(self):
            if self.path == "/ready":
                self._send_json(200, {"ready": True})
                return
            super().do_GET()

    with ThreadingHTTPServer((args.host, args.port), ReadyHandler) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == "__main__":
    main()
