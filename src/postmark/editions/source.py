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
        key = row['cell']
        if row['command'] == 'I':
            if key in cells:
                raise TapeFault(row['source'][0], 'cell already has an inscription')
            cells[key] = {'cell': key, 'text': row['text'], 'original': row['text'],
                         'origin': row['source'], 'payload': row['payload'], 'revised': False,
                         'revision': None, 'revision_origin': None, 'revision_payload': None}
        elif row['command'] == 'R':
            if key not in cells:
                raise TapeFault(row['source'][0], 'revision must follow the original inscription of the cell')
            entry = cells[key]
            if entry['revision'] is not None:
                raise TapeFault(row['source'][0], 'cell can only be revised once')
            entry['revision'] = row['text']
            entry['revision_origin'] = row['source']
            entry['revision_payload'] = row['payload']
            entry['text'] = row['text']
            entry['revised'] = True
        else:
            raise BenchFault('unrecognized operation in the plate register', 422)
    if seal is None or len(cells) != seal['cell']:
        raise BenchFault('seal count and the plate inscriptions disagree', 422)
    if set(cells) != set(range(1, seal['cell'] + 1)):
        raise BenchFault('plate cells must be consecutive from 1', 422)
    return [cells[index] for index in sorted(cells)]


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
