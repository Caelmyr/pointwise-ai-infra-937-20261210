from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from urllib.parse import unquote, urlsplit

from .desk import COMMANDS, ingest, routes, run
from .rules import BenchFault


def listen(ledger, host, port):
    class Bench(BaseHTTPRequestHandler):
        timeout = 5

        def wire_length(self):
            if self.headers.get_all('Transfer-Encoding'):
                raise BenchFault('tape bench accepts length-framed requests', 415)
            submitted = self.headers.get_all('Content-Length', [])
            if len(submitted) != 1:
                raise BenchFault('request requires one Content-Length')
            value = submitted[0]
            if not value.isascii() or not value.isdecimal() or len(value) > 8:
                raise BenchFault('invalid request length')
            return int(value)

        def reply(self, code, result):
            message = json.dumps(result, ensure_ascii=False).encode('utf-8') + b'\n'
            self.send_response(code)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(message)))
            self.end_headers()
            self.wfile.write(message)

        def size(self, ceiling):
            length = self.wire_length()
            if not 1 <= length <= ceiling:
                raise BenchFault('request length outside allowance', 413)
            return length

        def elements(self, size, chunk):
            remaining = size
            while remaining:
                try:
                    packet = self.rfile.read(min(remaining, chunk))
                except TimeoutError as exc:
                    raise BenchFault('request tape stopped arriving', 408) from exc
                if not packet:
                    raise BenchFault('incomplete request body')
                yield packet
                remaining -= len(packet)

        def json_form(self):
            if self.headers.get_content_type() != 'application/json':
                raise BenchFault('expected application/json', 415)
            try:
                return json.loads(b''.join(self.elements(self.size(131072), 4096)))
            except (ValueError, UnicodeError, RecursionError) as error:
                raise BenchFault('malformed JSON form') from error

        def process(self, writing):
            try:
                path = urlsplit(self.path).path
                if not writing and path == '/healthz':
                    integrity = ledger.audit()
                    return self.reply(200, {'state': 'ready', 'snapshots': len(integrity['snapshots'])})
                if not writing and path == '/routes':
                    return self.reply(200, routes())
                _, *items = path.split('/')
                items = [unquote(element) for element in items]
                if writing and len(items) == 2 and items[0] == 'tape':
                    if self.headers.get_content_type() != 'application/octet-stream':
                        raise BenchFault('expected raw tape payload', 415)
                    return self.reply(200, ingest(ledger, items[1], self.elements(self.size(16384), 17)))
                if len(items) < 2 or items[0] != 'bench' or items[1] not in COMMANDS:
                    raise BenchFault('no such workbench action', 404)
                name = items[1]
                if COMMANDS[name].writing != writing:
                    raise BenchFault('method unavailable for bench action', 405)
                return self.reply(200, run(ledger, name, items[2:], self.json_form() if writing else None))
            except BenchFault as error:
                self.reply(error.status, {'error': str(error)})

        def do_GET(self):
            self.process(False)

        def do_POST(self):
            self.process(True)

    return ThreadingHTTPServer((host, port), Bench)
