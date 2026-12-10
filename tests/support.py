from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from postmark.desk import ingest, run
from postmark.ledger import Ledger
from postmark.samplebook import chunks, tape


class BenchCase(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'register.db'
        self.db = Ledger(self.path)

    def do(self, action, *keys, body=None):
        return run(self.db, action, keys, body)

    def load(self, name='festival', sample='ordinary', width=7):
        return ingest(self.db, name, chunks(tape(sample), width))

    def stock(self, serial='blank-1', cells=4, rails=None):
        return self.do('register-stock', body={'serial': serial, 'counter': 'main', 'cells': cells,
                                                'rails': ['face'] if rails is None else rails})

    def signed(self, ident='job-a', serial='blank-1'):
        self.load()
        self.stock(serial)
        return self.do('sign', body={'job': ident, 'serial': serial, 'edition': 'festival'})

    def printed(self, ident='job-a', serial='blank-1'):
        order = self.signed(ident, serial)
        return self.do('press', ident, body={'serial': serial, 'stamp': order['stamp'], 'press': 'bench-press'})

    def observed(self, image, name='check-1', job='job-a'):
        return self.do('inspect', job, body={'scan': name, 'operator': 'Luo', 'image': image})

    def collected(self, job='job-a'):
        printed = self.printed(job)
        self.observed(printed['image'], job=job)
        return self.do('claim', job, body={'ticket': 'ticket-1', 'purpose': 'exchange', 'recipient': 'Guest',
                                           'scan': 'check-1'})
