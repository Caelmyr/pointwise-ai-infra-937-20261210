from csv import writer
from io import StringIO

from ..rules import BenchFault, keyed


def get_edition(state, name):
    return keyed(state, 'editions', name)


def list_editions(state):
    return [{key: edition[key] for key in ('edition', 'digest', 'bytes')}
            for _, edition in sorted(state.get('editions', {}).items())]


def column(state, name, label):
    if not isinstance(label, str) or not label.isascii() or not label.isdecimal() or not 1 <= len(label) <= 2:
        raise BenchFault('cell needs a decimal number')
    row = get_edition(state, name)
    index = int(label)
    for item in row['cells']:
        if item['cell'] == index:
            return {'edition': name, **item}
    raise BenchFault('edition has no such cell', 404)


def gallery(state, name):
    edition = get_edition(state, name)
    buffer = StringIO(newline='')
    table = writer(buffer, lineterminator='\r\n')
    table.writerow(('cell', 'inscription', 'record_first', 'record_stop', 'text_first', 'text_stop'))
    for item in edition['cells']:
        table.writerow((item['cell'], item['text'], *item['origin'], *item['payload']))
    return {'edition': name, 'proof': buffer.getvalue(), 'digest': edition['digest']}


def record_log(state, name):
    edition = get_edition(state, name)
    return {'edition': name, 'records': edition['records'], 'bytes': edition['bytes']}


def locate(state, name, label):
    if not isinstance(label, str) or not label.isascii() or not label.isdecimal() or len(label) > 5:
        raise BenchFault('tape offset must be a zero-based byte position')
    position = int(label)
    edition = get_edition(state, name)
    if position >= edition['bytes']:
        raise BenchFault('tape has no byte at this position', 404)
    for row in edition['records']:
        start, stop = row['source']
        if start <= position < stop:
            field = 'header'
            glyph = None
            payload = row['payload']
            if position == stop - 1:
                field = 'terminator'
            elif payload and payload[0] <= position < payload[1]:
                beginning = payload[0]
                for index, char in enumerate(row['text']):
                    end = beginning + len(char.encode('utf-8'))
                    if position < end:
                        glyph = {'index': index, 'scalar': char, 'byte_span': [beginning, end]}
                        break
                    beginning = end
                field = 'inscription'
            return {'edition': name, 'byte': position, 'field': field, 'record': row, 'glyph': glyph}
    return {'edition': name, 'byte': position, 'field': 'leader', 'record': None, 'glyph': None}


def compare(state, first, second):
    left = get_edition(state, first)
    right = get_edition(state, second)
    before = {row['cell']: row for row in left['cells']}
    after = {row['cell']: row for row in right['cells']}
    differences = []
    for cell in sorted(before.keys() | after.keys()):
        old = before.get(cell)
        new = after.get(cell)
        if old is None or new is None or old['text'] != new['text']:
            differences.append({'cell': cell, 'left': old, 'right': new})
    return {'left': first, 'right': second, 'same_tape': left['digest'] == right['digest'],
            'same_inscriptions': not differences, 'differences': differences}


def layout(state, name):
    edition = get_edition(state, name)
    output = []
    for value in edition['cells']:
        letter = value['text']
        output.append({'cell': value['cell'], 'scalars': len(letter), 'utf8_bytes': len(letter.encode('utf-8')),
                       'literal_breaks': letter.count('\n')})
    return {'edition': name, 'cells': output, 'ink_scalars': sum(row['scalars'] for row in output)}


def check_source(state, name, body):
    from hashlib import sha256
    from ..rules import exact

    exact(body, 'tape_hex')
    material = body['tape_hex']
    if not isinstance(material, str) or len(material) > 32768:
        raise BenchFault('returned tape copy must be encoded as hexadecimal')
    try:
        raw = bytes.fromhex(material)
    except ValueError as exc:
        raise BenchFault('returned tape copy contains malformed hexadecimal') from exc
    edition = get_edition(state, name)
    return {'edition': name, 'received_bytes': len(raw), 'expected_bytes': edition['bytes'],
            'authentic': sha256(raw).hexdigest() == edition['digest']}
