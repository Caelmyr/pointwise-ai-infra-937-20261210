import hashlib
import json

from ..cardstock import get_stock
from ..editions import get_edition
from ..rules import BenchFault, keyed
from .contracts import ROUTES, impression, order_form


def sign_inner(state, requested, route, impressions):
    if route not in ROUTES:
        raise BenchFault('unrecognized destination counter')
    stock = get_stock(state, requested['serial'])
    edition = get_edition(state, requested['edition'])
    archive = state.setdefault('jobs', {})
    previous = archive.get(requested['job'])
    if previous is not None:
        if previous['request'] != requested or previous['route'] != route or previous['impressions'] != impressions:
            raise BenchFault('print job already contains different commitments', 409)
        return previous
    used = state.setdefault('card_work', {})
    if stock.serial in used:
        raise BenchFault('blank already belongs to a different job', 409)
    if len(edition['cells']) > stock.cells or route not in ('exchange', 'review'):
        raise BenchFault('edition does not fit cardstock', 409)
    if not impressions or len(impressions) > 96:
        raise BenchFault('job needs a nonempty bounded set of impressions')
    observed = {}
    for row in impressions:
        item = impression(row['rail'], row['cell'], row['style'], row['text'])
        key = item['rail'], item['cell'], item['style']
        if key in observed or item['rail'] not in stock.rails or item['cell'] > len(edition['cells']):
            raise BenchFault('impression duplicates a die or does not fit the card', 409)
        observed[key] = item
    if {item['cell'] for item in observed.values() if item['rail'] == 'face' and item['style'] == 'letter'} != set(range(1, len(edition['cells']) + 1)):
        raise BenchFault('normal face inscription missing', 409)
    if route == 'exchange' and any(key[0] == 'review' or key[2] == 'cancel' for key in observed):
        raise BenchFault('exchange jobs cannot carry the review or cancellation dies', 409)
    value = {'job': requested['job'], 'request': requested, 'route': route, 'edition_digest': edition['digest'],
             'counter': stock.counter, 'impressions': impressions}
    raw = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode('ascii')
    value['stamp'] = hashlib.sha256(raw).hexdigest()
    archive[requested['job']] = value
    used[stock.serial] = requested['job']
    return value


def sign(state, body):
    requested = order_form(body)
    edition = get_edition(state, requested['edition'])
    impressions = [impression('face', row['cell'], 'letter', row['text']) for row in edition['cells']]
    return sign_inner(state, requested, 'exchange', impressions)


def auto_sign(state, body):
    requested = order_form(body)
    edition = get_edition(state, requested['edition'])
    revised = [row for row in edition['cells'] if row['revised']]
    if not revised:
        # Clean edition: print the final words on the face and send it to the exchange counter.
        impressions = [impression('face', row['cell'], 'letter', row['text']) for row in edition['cells']]
        return sign_inner(state, requested, 'exchange', impressions)
    # Revision proof: keep the original words on the face, cancel revised cells with VOID
    # and print the corrected words beside them on the review rail. Review counter only.
    impressions = []
    for row in edition['cells']:
        impressions.append(impression('face', row['cell'], 'letter', row['original']))
    for row in revised:
        impressions.append(impression('face', row['cell'], 'cancel', 'VOID'))
        impressions.append(impression('review', row['cell'], 'letter', row['text']))
    return sign_inner(state, requested, 'review', impressions)


def job(state, name):
    return keyed(state, 'jobs', name)


def manifest(state, name):
    record = job(state, name)
    lines = [f'STAMP ORDER 1 {record["job"]} {record["stamp"]}',
             f'CARD {record["request"]["serial"]} {record["route"]}']
    for item in record['impressions']:
        wording = json.dumps(item['text'], ensure_ascii=False)
        lines.append(f'{item["rail"]} {item["cell"]:02} {item["style"]} {wording}')
    return {'job': name, 'order': '\n'.join(lines) + '\n'}


def verify_order(state, name, body):
    from ..rules import exact
    from .contracts import read_order

    exact(body, 'order')
    slip = read_order(body['order'])
    original = job(state, name)
    expected = {key: original[key] for key in ('job', 'stamp', 'route', 'impressions')}
    expected['serial'] = original['request']['serial']
    changed = [field for field in expected if slip[field] != expected[field]]
    return {'job': name, 'matches': not changed, 'different_fields': changed}


def worklist(state, edition):
    record = get_edition(state, edition)
    todo = []
    for name, item in sorted(state.get('jobs', {}).items()):
        if item['request']['edition'] != edition:
            continue
        pulled = name in state.get('pulls', {})
        todo.append({'job': name, 'serial': item['request']['serial'], 'destination': item['route'],
                     'impressions': len(item['impressions']), 'printed': pulled})
    return {'edition': edition, 'digest': record['digest'], 'work': todo,
            'ready': sum(not task['printed'] for task in todo)}


def die_stock(state, name):
    item = job(state, name)
    cover = {}
    for mark in item['impressions']:
        lane = mark['rail'] + '-' + mark['style']
        if lane not in cover:
            cover[lane] = {'rail': mark['rail'], 'style': mark['style'], 'cells': [], 'dies': {}}
        lane_dies = cover[lane]
        lane_dies['cells'].append(mark['cell'])
        for glyph in mark['text']:
            lane_dies['dies'][glyph] = lane_dies['dies'].get(glyph, 0) + 1
    return {'job': name, 'stamp': item['stamp'], 'sets': [cover[key] for key in sorted(cover)]}


def queue(state, counter):
    from ..rules import identifier

    place = identifier(counter, 'counter')
    waiting = [item for item in state.get('jobs', {}).values()
               if item['counter'] == place and item['job'] not in state.get('pulls', {})]
    return [{'job': row['job'], 'serial': row['request']['serial'], 'route': row['route'], 'stamp': row['stamp']}
            for row in sorted(waiting, key=lambda row: row['job'])]
