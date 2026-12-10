from ..rules import BenchFault, exact, identifier, number

ROUTES = ('exchange', 'review')


def order_form(body):
    exact(body, 'job', 'edition', 'serial')
    return {key: identifier(body[key], key) for key in ('job', 'edition', 'serial')}


def impression(rail, cell, style, text):
    if rail not in ('face', 'review') or style not in ('letter', 'cancel'):
        raise BenchFault('invalid impression rail or ink style')
    if not isinstance(text, str) or not 1 <= len(text) <= 64 or any(0xD800 <= ord(c) <= 0xDFFF for c in text):
        raise BenchFault('impression text needs one to 64 Unicode characters')
    column = number(cell, 'impression cell', 1, 32)
    if style == 'cancel' and (rail != 'face' or text != 'VOID'):
        raise BenchFault('cancel impression requires VOID on the face')
    if rail == 'review' and style != 'letter':
        raise BenchFault('review rails take letters only')
    return {'rail': rail, 'cell': column, 'style': style, 'text': text}


def read_order(text):
    import json
    import re

    if not isinstance(text, str) or len(text) > 12288 or not text.endswith('\n'):
        raise BenchFault('order slip requires a bounded newline-terminated document')
    parts = text[:-1].split('\n')
    if not 3 <= len(parts) <= 98:
        raise BenchFault('order slip has an invalid line count')
    first = parts[0].split(' ')
    if len(first) != 5 or first[:3] != ['STAMP', 'ORDER', '1'] or not re.fullmatch('[a-f0-9]{64}', first[4]):
        raise BenchFault('order slip has an invalid signature heading')
    next_line = parts[1].split(' ')
    if len(next_line) != 3 or next_line[0] != 'CARD' or next_line[2] not in ROUTES:
        raise BenchFault('order slip has an invalid card heading')
    marks = []
    for line in parts[2:]:
        columns = line.split(' ', 3)
        if len(columns) != 4 or not re.fullmatch('[0-9]{2}', columns[1]):
            raise BenchFault('order slip has an invalid die line')
        rail, cell, style, quoted = columns
        try:
            glyphs = json.loads(quoted)
        except ValueError as exc:
            raise BenchFault('order slip contains invalid quoted word') from exc
        marks.append(impression(rail, int(cell), style, glyphs))
    return {'job': identifier(first[3], 'job'), 'stamp': first[4], 'serial': identifier(next_line[1], 'card'),
            'route': next_line[2], 'impressions': marks}
