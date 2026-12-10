from hashlib import sha256
import json

from ..inkroom import image
from ..printshop import job
from ..readhead import scan_view
from ..rules import BenchFault, keyed
from .contracts import handoff


def seal(value):
    payload = {key: item for key, item in value.items() if key != 'digest'}
    return sha256(json.dumps(payload, ensure_ascii=True, separators=(',', ':'), sort_keys=True).encode('ascii')).hexdigest()


def claim(state, name, body):
    form = handoff(body)
    record = job(state, name)
    printed = image(state, name)
    archive = state.setdefault('receipts', {})
    ticket = form['ticket']
    old = archive.get(ticket)
    if old is not None:
        if old['request'] != form or old['job'] != name:
            raise BenchFault('ticket identifier already represents a different handoff', 409)
        return old
    if record['route'] != form['purpose']:
        raise BenchFault('the printed item belongs to a different recipient counter', 409)
    verified = scan_view(state, form['scan'])
    if not verified['accepted'] or verified['job'] != name or verified['image_digest'] != printed['image_digest']:
        raise BenchFault('no successful independent scan for that ticket and print', 409)
    claims = state.setdefault('job_claims', {})
    if name in claims:
        raise BenchFault('this printed card is already claimed', 409)
    value = {'ticket': ticket, 'job': name, 'serial': printed['serial'], 'request': form, 'kind': record['route'],
             'face': verified['observed']['impressions'], 'edition_digest': record['edition_digest']}
    value['digest'] = seal(value)
    archive[ticket] = value
    claims[name] = ticket
    return value


def receipt(state, ticket):
    value = keyed(state, 'receipts', ticket)
    if state.get('job_claims', {}).get(value['job']) != ticket:
        raise BenchFault('receipt and pickup register disagree', 409)
    if value['digest'] != seal(value):
        raise BenchFault('receipt content does not match its signed checksum', 409)
    return value


def card_status(state, name):
    item = job(state, name)
    print_state = state.get('pulls', {}).get(name)
    ticket = state.get('job_claims', {}).get(name)
    valid = [row['scan'] for row in state.get('inspections', {}).values()
             if print_state is not None and row['job'] == name and row['accepted'] and
             row['image_digest'] == print_state['image_digest']]
    return {'job': name, 'route': item['route'], 'printed': print_state is not None,
            'eligible_scans': sorted(valid), 'claimed': ticket, 'redeemable': bool(valid) and item['route'] == 'exchange'}


def paper_receipt(state, ticket):
    value = receipt(state, ticket)
    return {'ticket': ticket, 'certificate': json.dumps(value, sort_keys=True, ensure_ascii=False) + '\n'}


def verify_receipt(state, purpose, body):
    from ..rules import exact
    from .contracts import check_envelope

    exact(body, 'certificate')
    if not isinstance(body['certificate'], str) or len(body['certificate']) > 16384:
        raise BenchFault('receipt certificate must be bounded text')
    try:
        payload = check_envelope(json.loads(body['certificate']))
    except (ValueError, RecursionError) as exc:
        raise BenchFault('receipt certificate is malformed JSON') from exc
    if purpose not in ('exchange', 'review'):
        raise BenchFault('counter purpose must be exchange or review')
    if seal(payload) != payload['digest']:
        raise BenchFault('receipt certificate failed its integrity check', 409)
    archived = receipt(state, payload['ticket'])
    if payload != archived or archived['kind'] != purpose:
        raise BenchFault('certificate does not belong in this counter register', 409)
    return {'ticket': archived['ticket'], 'accepted_at': purpose, 'serial': archived['serial']}


def counter_log(state, purpose):
    if purpose not in ('exchange', 'review'):
        raise BenchFault('counter purpose must be exchange or review')
    rows = []
    for ticket, record in sorted(state.get('receipts', {}).items()):
        if record['kind'] == purpose:
            document = receipt(state, ticket)
            rows.append({'ticket': ticket, 'serial': document['serial'], 'job': document['job'],
                         'recipient': document['request']['recipient'], 'digest': document['digest']})
    return {'purpose': purpose, 'count': len(rows), 'receipts': rows}


def recipient_log(state, who):
    from ..rules import identifier

    recipient = identifier(who, 'recipient')
    ledgers = {purpose: [row for row in counter_log(state, purpose)['receipts'] if row['recipient'] == recipient]
               for purpose in ('exchange', 'review')}
    return {'recipient': recipient, 'counters': ledgers, 'total': sum(len(rows) for rows in ledgers.values())}


def pickup_card(state, name):
    status = card_status(state, name)
    result = {'job': name, 'counter': status['route'], 'ticket': status['claimed']}
    if status['claimed']:
        claim_record = receipt(state, status['claimed'])
        result.update(stage='collected', next=None, serial=claim_record['serial'])
    elif not status['printed']:
        result.update(stage='awaiting-print', next='press')
    elif not status['eligible_scans']:
        result.update(stage='awaiting-scan', next='inspect')
    else:
        result.update(stage='ready', next='claim', scans=status['eligible_scans'])
    return result


def locate_ticket(state, name):
    status = card_status(state, name)
    pointer = status['claimed']
    if pointer is None:
        raise BenchFault('requested job has no assigned receipt', 404)
    document = receipt(state, pointer)
    return {'job': name, 'ticket': pointer, 'purpose': document['kind'], 'digest': document['digest'],
            'recipient': document['request']['recipient'], 'serial': document['serial']}


def edition_pickups(state, edition):
    from ..editions import get_edition

    source = get_edition(state, edition)
    records = [pickup_card(state, name) for name, item in sorted(state.get('jobs', {}).items())
               if item['request']['edition'] == edition]
    return {'edition': edition, 'digest': source['digest'], 'pickup': records}


def receipt_cell(state, ticket, index):
    from ..rules import number

    cell = number(int(index) if index.isascii() and index.isdecimal() and len(index) <= 2 else None, 'cell', 1, 32)
    return {'ticket': ticket, 'cell': cell,
            'impressions': [mark for mark in receipt(state, ticket)['face'] if mark['cell'] == cell]}
