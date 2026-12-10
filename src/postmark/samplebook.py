from pathlib import Path

from .desk import ingest, run
from .rules import BenchFault

BOOK = Path(__file__).resolve().parents[2] / 'sample_data'
CASES = ('ordinary', 'revision', 'quoted', 'broken')


def tape(name):
    if name not in CASES:
        raise BenchFault('known tapes: ' + ', '.join(CASES), 404)
    return (BOOK / f'{name}.pp1').read_bytes()


def chunks(material, size):
    for start in range(0, len(material), size):
        yield material[start:start + size]


def demo(ledger):
    edition = ingest(ledger, 'morning', chunks(tape('ordinary'), 2))
    run(ledger, 'register-stock', data={'serial': 'blue-01', 'counter': 'hall', 'cells': 4, 'rails': ['face']})
    order = run(ledger, 'sign', data={'job': 'matinee', 'edition': edition['edition'], 'serial': 'blue-01'})
    paper = run(ledger, 'press', ('matinee',), {'press': 'small-press', 'serial': 'blue-01', 'stamp': order['stamp']})
    check = run(ledger, 'inspect', ('matinee',), {'scan': 'clean-01', 'operator': 'Lea', 'image': paper['image']})
    receipt = run(ledger, 'claim', ('matinee',), {'ticket': 'picked', 'scan': 'clean-01',
                                                 'recipient': 'Guest', 'purpose': 'exchange'})
    return {'edition': edition, 'job': order, 'printed': paper, 'check': check, 'receipt': receipt}
