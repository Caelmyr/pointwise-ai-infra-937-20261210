import argparse
import json
from pathlib import Path
import sys

from .desk import COMMANDS, ingest, run
from .httpbench import listen
from .ledger import Ledger
from .probes import measured, replay
from .rules import BenchFault, number
from .samplebook import CASES, chunks, demo, tape


def parser():
    tool = argparse.ArgumentParser(prog='postmark', description='Souvenir cancellation card bench')
    tool.add_argument('--db', type=Path, default=Path('data/press.db'))
    commands = tool.add_subparsers(dest='action', required=True)
    for name, command in COMMANDS.items():
        args = commands.add_parser(name)
        for i in range(command.arguments):
            args.add_argument(f'id{i}', metavar='id')
        if command.writing:
            args.add_argument('form', help='JSON filename or stdin with -')
    for name in ('demo', 'audit', 'stages'):
        commands.add_parser(name)
    stream = commands.add_parser('ingest')
    stream.add_argument('edition')
    stream.add_argument('file', help='raw PP1 file or stdin with -')
    stream.add_argument('--chunk', type=int, default=17)
    sample = commands.add_parser('load-case')
    sample.add_argument('sample', choices=CASES)
    sample.add_argument('--edition')
    sample.add_argument('--chunk', type=int, default=3)
    http = commands.add_parser('serve')
    http.add_argument('--host', default='127.0.0.1')
    http.add_argument('--port', type=int, default=8080)
    measure = commands.add_parser('bench')
    measure.add_argument('--size', type=int, default=120)
    attacks = commands.add_parser('fuzz')
    attacks.add_argument('--trials', type=int, default=1000)
    attacks.add_argument('--seed', type=int, default=577)
    return tool


def raw_read(archive, args):
    length = number(args.chunk, 'chunk length', 1, 16384)
    if args.file == '-':
        return ingest(archive, args.edition, iter(lambda: sys.stdin.buffer.read(length), b''))
    with open(args.file, 'rb') as source:
        return ingest(archive, args.edition, iter(lambda: source.read(length), b''))


def form_read(filename):
    if filename == '-':
        return json.load(sys.stdin)
    return json.loads(Path(filename).read_bytes())


def main():
    args = parser().parse_args()
    command = args.action
    try:
        if command == 'bench':
            result = measured(args.size)
        elif command == 'fuzz':
            result = replay(args.trials, args.seed)
        else:
            archive = Ledger(args.db)
            if command == 'serve':
                with listen(archive, args.host, args.port) as server:
                    server.serve_forever()
                return 0
            if command == 'audit':
                result = archive.audit()
            elif command == 'stages':
                result = archive.stages()
            elif command == 'demo':
                result = demo(archive)
            elif command == 'ingest':
                result = raw_read(archive, args)
            elif command == 'load-case':
                size = number(args.chunk, 'chunk length', 1, 16384)
                result = ingest(archive, args.edition or args.sample, chunks(tape(args.sample), size))
            else:
                handler = COMMANDS[command]
                ids = tuple(getattr(args, f'id{i}') for i in range(handler.arguments))
                result = run(archive, command, ids, form_read(args.form) if handler.writing else None)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (BenchFault, ValueError, OSError) as error:
        print(json.dumps({'error': str(error), 'status': getattr(error, 'status', 400)}, ensure_ascii=False), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
