from collections import namedtuple

from .cardstock import service as cards
from .editions import service as editions
from .editions.source import compose_edition, import_edition
from .inkroom import service as press
from .printshop import service as shop
from .readhead import service as scanner
from .rules import BenchFault
from .window import service as window

Command = namedtuple('Command', 'writing arguments handle')
OPEN = {
    'edition': (1, editions.get_edition), 'editions': (0, editions.list_editions),
    'cell': (2, editions.column), 'gallery': (1, editions.gallery), 'records': (1, editions.record_log),
    'stock': (1, cards.inspect), 'available': (1, cards.available), 'stock-card': (1, cards.stock_card),
    'fits': (3, cards.find_fit), 'job': (1, shop.job), 'order-card': (1, shop.manifest),
    'image': (1, press.image), 'viewed': (1, press.viewed), 'scan': (1, scanner.scan_view),
    'locate': (2, editions.locate), 'compare-editions': (2, editions.compare), 'layout': (1, editions.layout),
    'inventory': (1, cards.inventory), 'worklist': (1, shop.worklist), 'rail-proof': (1, press.rail_proof),
    'pull-report': (1, press.pull_report), 'findings': (1, scanner.findings_sheet),
    'compare-scans': (2, scanner.compare_attempts), 'operator-log': (1, scanner.operator_log),
    'paper-receipt': (1, window.paper_receipt), 'counter-log': (1, window.counter_log),
    'recipient-log': (1, window.recipient_log),
    'order-footprint': (1, cards.order_footprint), 'receipt-cell': (2, window.receipt_cell),
    'scan-index': (1, scanner.scan_index), 'capacity': (1, cards.capacity), 'die-stock': (1, shop.die_stock), 'print-queue': (1, shop.queue),
    'ink-count': (1, press.ink_count), 'print-by-serial': (1, press.print_by_serial),
    'readiness': (1, scanner.readiness), 'issues-at': (2, scanner.issues_at),
    'pickup-card': (1, window.pickup_card), 'locate-ticket': (1, window.locate_ticket),
    'edition-pickups': (1, window.edition_pickups), 'attempts': (1, scanner.attempts), 'receipt': (1, window.receipt), 'status': (1, window.card_status),
}
WRITE = {
    'register-stock': (0, cards.receive), 'sign': (0, shop.sign), 'auto-sign': (0, shop.auto_sign),
    'press': (1, press.pull),
    'compose-edition': (0, compose_edition), 'stock-delivery': (0, cards.delivery),
    'verify-order': (1, shop.verify_order), 'check-transfer': (1, press.check_transfer),
    'verify-receipt': (1, window.verify_receipt),
    'transfer-stock': (1, cards.reassign), 'check-source': (1, editions.check_source),
    'inspect': (1, scanner.inspect), 'claim': (1, window.claim),
}
COMMANDS = {name: Command(writing, n, handler) for writing, table in ((False, OPEN), (True, WRITE))
            for name, (n, handler) in table.items()}


def run(ledger, name, keys=(), data=None):
    action = COMMANDS.get(name)
    if action is None:
        raise BenchFault('unknown bench command', 404)
    if len(keys) != action.arguments:
        raise BenchFault(f'{name} requires {action.arguments} identifier(s)')
    args = (*keys, data) if action.writing else keys
    return ledger.access(action.handle, args, action.writing)


def ingest(ledger, name, parcels):
    return ledger.access(import_edition, (name, parcels), True)


def routes():
    rows = [{'method': 'POST' if action.writing else 'GET', 'path': f'/bench/{name}' + '/{id}' * action.arguments}
            for name, action in sorted(COMMANDS.items())]
    return rows + [{'method': 'POST', 'path': '/tape/{id}'}]
