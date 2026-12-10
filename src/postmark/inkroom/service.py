import csv
from hashlib import sha256

from ..cardstock import get_stock
from ..printshop import job
from ..rules import BenchFault, exact, identifier, keyed
from .plate import optical_copy, scan_document


def pull(state, name, body):
    exact(body, 'press', 'serial', 'stamp')
    order = job(state, name)
    press = identifier(body['press'], 'press')
    piece = get_stock(state, body['serial'])
    if order['request']['serial'] != piece.serial or body['stamp'] != order['stamp']:
        raise BenchFault('press tray does not match the signed order or card', 409)
    register = state.setdefault('pulls', {})
    previous = register.get(name)
    if previous is not None:
        if previous['press'] != press:
            raise BenchFault('that physical card was already pressed elsewhere', 409)
        return previous
    material = optical_copy(piece.serial, order['impressions'])
    digest = sha256(material.encode('utf-8')).hexdigest()
    result = {'job': name, 'serial': piece.serial, 'press': press, 'stamp': order['stamp'],
              'image': material, 'image_digest': digest, 'impressions': len(order['impressions'])}
    register[name] = result
    return result


def image(state, name):
    result = keyed(state, 'pulls', name)
    if sha256(result['image'].encode('utf-8')).hexdigest() != result['image_digest']:
        raise BenchFault('archived press image does not match its print witness', 409)
    return result


def decode(document):
    try:
        return scan_document(document)
    except csv.Error as error:
        raise BenchFault(f'invalid optical scan CSV: {error}') from error


def viewed(state, name):
    archived = image(state, name)
    return {**decode(archived['image']), 'job': name, 'press': archived['press'], 'digest': archived['image_digest']}


def rail_proof(state, name):
    printout = viewed(state, name)
    rows = {}
    for item in printout['impressions']:
        key = item['cell']
        if key not in rows:
            rows[key] = {'cell': key, 'face': None, 'review': None, 'cancelled': False}
        row = rows[key]
        if item['style'] == 'cancel':
            row['cancelled'] = True
        else:
            row[item['rail']] = item['text']
    return {'job': name, 'serial': printout['serial'], 'cells': [rows[key] for key in sorted(rows)],
            'digest': printout['digest']}


def pull_report(state, press):
    place = identifier(press, 'press')
    items = []
    for name, record in sorted(state.get('pulls', {}).items()):
        if record['press'] != place:
            continue
        content = viewed(state, name)
        rails = {'face': 0, 'review': 0, 'cancel': 0}
        for mark in content['impressions']:
            rails['cancel' if mark['style'] == 'cancel' else mark['rail']] += 1
        items.append({'job': name, 'serial': content['serial'], 'digest': content['digest'], 'marks': rails})
    return {'press': place, 'cards': items, 'impressions': sum(sum(item['marks'].values()) for item in items)}


def check_transfer(state, name, body):
    exact(body, 'image')
    actual = decode(body['image'])
    expected = viewed(state, name)
    if actual['serial'] != expected['serial']:
        raise BenchFault('transfer copy refers to a different card', 409)
    seen = actual['impressions']
    wanted = expected['impressions']
    different = [idx + 1 for idx, pair in enumerate(zip(seen, wanted)) if pair[0] != pair[1]]
    different.extend(range(min(len(seen), len(wanted)) + 1, max(len(seen), len(wanted)) + 1))
    return {'job': name, 'same_image': not different, 'different_rows': different,
            'same_bytes': sha256(body['image'].encode('utf-8')).hexdigest() == expected['digest']}


def ink_count(state, name):
    card = viewed(state, name)
    rows = []
    for mark in card['impressions']:
        text = mark['text']
        rows.append({'cell': mark['cell'], 'rail': mark['rail'], 'style': mark['style'],
                     'visible': sum(not char.isspace() for char in text), 'row_breaks': text.count('\n')})
    return {'job': name, 'counts': rows, 'visible': sum(row['visible'] for row in rows)}


def print_by_serial(state, serial):
    key = identifier(serial, 'printed serial')
    assignment = state.get('card_work', {}).get(key)
    if assignment is None:
        raise BenchFault('card serial has no signed job', 404)
    return image(state, assignment)
