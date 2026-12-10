import hashlib

from ..rules import BenchFault, identifier
from ..wire import Reader, TapeFault


def receive(parcels, maker=Reader):
    reader = maker()
    source = hashlib.sha256()
    size = 0
    for piece in parcels:
        size += len(piece)
        if size > 16384:
            raise BenchFault('tape is larger than the plate bench can hold', 413)
        reader.push(piece)
        source.update(piece)
    return {'digest': source.hexdigest(), 'size': size, 'records': reader.finish()}


def transcript(decoded):
    cells = {}
    seal = None
    for row in decoded['records']:
        if row['command'] == 'Z':
            seal = row
            break
        if row['command'] != 'I':
            raise BenchFault('unrecognized operation in the plate register', 422)
        key = row['cell']
        if key in cells:
            raise TapeFault(row['source'][0], 'cell already has an inscription')
        cells[key] = row
    if seal is None or len(cells) != seal['cell']:
        raise BenchFault('seal count and the plate inscriptions disagree', 422)
    if set(cells) != set(range(1, seal['cell'] + 1)):
        raise BenchFault('plate cells must be consecutive from 1', 422)
    return [{'cell': index, 'text': item['text'], 'origin': item['source'], 'payload': item['payload']}
            for index, item in sorted(cells.items())]


def save(state, name, decoded, cells):
    name = identifier(name, 'edition')
    record = {'edition': name, 'digest': decoded['digest'], 'bytes': decoded['size'],
              'records': decoded['records'], 'cells': cells}
    register = state.setdefault('editions', {})
    current = register.get(name)
    if current is not None and current != record:
        raise BenchFault('edition identifier was already bound to a different tape', 409)
    register[name] = record
    return record


def import_edition(state, name, parcels):
    evidence = receive(parcels)
    return save(state, name, evidence, transcript(evidence))


def compose_edition(state, body):
    from ..wire import compose
    from ..rules import exact

    exact(body, 'edition', 'inscriptions')
    return import_edition(state, body['edition'], (compose(body['inscriptions']),))
