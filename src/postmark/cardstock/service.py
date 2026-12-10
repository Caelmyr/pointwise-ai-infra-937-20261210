from csv import writer
from io import StringIO

from ..rules import BenchFault, identifier, keyed, number
from .contracts import Stock


def receive(state, form):
    item = Stock.read(form)
    stock = state.setdefault('cardstock', {})
    before = stock.get(item.serial)
    printed = item.export()
    if before is not None and before != printed:
        raise BenchFault('card serial is already assigned to a different blank', 409)
    stock[item.serial] = printed
    return printed


def get_stock(state, serial):
    return Stock.read(keyed(state, 'cardstock', serial))


def inspect(state, serial):
    stock = get_stock(state, serial)
    work = state.get('card_work', {}).get(stock.serial)
    return {**stock.export(), 'job': work, 'ready': work is None}


def available(state, counter):
    place = identifier(counter, 'counter')
    serials = [key for key, card in sorted(state.get('cardstock', {}).items()) if card['counter'] == place]
    return [inspect(state, key) for key in serials]


def stock_card(state, counter):
    raw = available(state, counter)
    target = StringIO(newline='')
    rows = writer(target, lineterminator='\n')
    rows.writerow(('counter', 'serial', 'cells', 'tracks', 'assigned_work'))
    for row in raw:
        rows.writerow((counter, row['serial'], row['cells'], '+'.join(row['rails']), row['job'] or ''))
    return {'counter': counter, 'stock_card': target.getvalue(), 'count': len(raw)}


def find_fit(state, counter, cells, rail):
    if isinstance(cells, str) and cells.isdecimal() and cells.isascii() and len(cells) <= 2:
        cells = int(cells)
    count = number(cells, 'requested cells', 1, 32)
    if rail not in ('face', 'review'):
        raise BenchFault('unsupported production rail')
    cards = [row for row in available(state, counter) if row['ready'] and row['cells'] >= count and rail in row['rails']]
    return sorted(cards, key=lambda row: (row['cells'], len(row['rails']), row['serial']))


def delivery(state, body):
    from ..rules import exact
    from .contracts import stock_forms

    exact(body, 'counter', 'sheet')
    place = identifier(body['counter'], 'counter')
    forms = stock_forms(place, body['sheet'])
    stock = state.get('cardstock', {})
    for form in forms:
        previous = stock.get(form.serial)
        if previous is not None and previous != form.export():
            raise BenchFault(f'card {form.serial} disagrees with existing stock', 409)
    for form in forms:
        receive(state, form.export())
    return {'counter': place, 'count': len(forms), 'serials': [item.serial for item in forms]}


def inventory(state, counter):
    rows = available(state, counter)
    bands = {}
    for card in rows:
        band = (card['cells'], tuple(card['rails']))
        if band not in bands:
            bands[band] = {'cells': band[0], 'rails': list(band[1]), 'free': [], 'assigned': []}
        row = bands[band]
        if card['ready']:
            row['free'].append(card['serial'])
        else:
            row['assigned'].append({'serial': card['serial'], 'job': card['job']})
    summary = [bands[key] for key in sorted(bands)]
    return {'counter': counter, 'formats': summary, 'total': len(rows),
            'free': sum(len(row['free']) for row in summary)}


def reassign(state, serial, body):
    from ..rules import exact

    exact(body, 'previous', 'counter')
    before = get_stock(state, serial)
    expected = identifier(body['previous'], 'previous counter')
    destination = identifier(body['counter'], 'new counter')
    if before.counter == destination:
        return inspect(state, serial)
    if before.counter != expected:
        raise BenchFault('blank moved since the transfer card was written', 409)
    if serial in state.get('card_work', {}):
        raise BenchFault('blank under print order cannot be transferred', 409)
    updated = Stock(before.serial, destination, before.cells, before.rails)
    state['cardstock'][serial] = updated.export()
    return inspect(state, serial)


def capacity(state, counter):
    report = inventory(state, counter)
    result = {}
    for rail in ('face', 'review'):
        matching = [row for row in report['formats'] if rail in row['rails']]
        result[rail] = {'latest_capacity': sum(row['cells'] * len(row['free']) for row in matching),
                        'largest_blank': max((row['cells'] for row in matching if row['free']), default=0)}
    return {'counter': counter, 'capacity': result, 'blank_formats': len(report['formats'])}


def order_footprint(state, serial):
    card = inspect(state, serial)
    work = card['job']
    return {'serial': serial, 'counter': card['counter'], 'job': work,
            'under_press': work is not None and work in state.get('pulls', {})}
