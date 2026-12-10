from ..rules import BenchFault, number
from .records import LEADER, MAX_CELL, MAX_GLYPHS


def compose(texts):
    if not isinstance(texts, (tuple, list)):
        raise BenchFault('the die compositor expects a list of inscriptions')
    cells = number(len(texts), 'total die cells', 1, MAX_CELL)
    segments = [LEADER]
    for index, value in enumerate(texts, 1):
        if not isinstance(value, str):
            raise BenchFault('each die inscription must be text')
        glyphs = number(len(value), 'inscription length', 1, MAX_GLYPHS)
        try:
            body = value.encode('utf-8')
        except UnicodeEncodeError as exc:
            raise BenchFault('die inscription includes an invalid Unicode scalar') from exc
        segments.extend((f'I{index},{glyphs}:'.encode('ascii'), body, b'\n'))
    segments.append(f'Z{cells}\n'.encode('ascii'))
    return b''.join(segments)
