from postmark.rules import BenchFault
from tests.support import BenchCase


class TestCardstock(BenchCase):
    def test_exact_replay_and_identity_conflict(self):
        self.assertEqual(self.stock(), self.stock())
        self.assertEqual(len(self.db.audit()['snapshots']), 1)
        with self.assertRaises(BenchFault):
            self.stock(cells=8)
        self.assertEqual(self.do('stock', 'blank-1')['cells'], 4)

    def test_fit_keeps_independent_physical_rails(self):
        self.stock('tiny', 3, ['face', 'review'])
        self.stock('roomy', 6, ['face', 'review'])
        self.stock('face-only', 4)
        self.assertEqual([row['serial'] for row in self.do('fits', 'main', '4', 'review')], ['roomy'])
        self.assertEqual([row['serial'] for row in self.do('fits', 'main', '4', 'face')], ['face-only', 'roomy'])

    def test_delivery_conflict_does_not_add_preceding_rows(self):
        self.stock()
        sheet = 'serial,cells,tracks\nnew,8,face+review\nblank-1,9,face\n'
        with self.assertRaises(BenchFault):
            self.do('stock-delivery', body={'counter': 'main', 'sheet': sheet})
        self.assertEqual(self.do('inventory', 'main')['total'], 1)
        okay = self.do('stock-delivery', body={'counter': 'main', 'sheet': sheet.split('blank-1')[0]})
        self.assertEqual(okay['serials'], ['new'])

    def test_assigned_blank_is_not_capacity(self):
        self.signed()
        self.stock('unused', 8, ['face', 'review'])
        info = self.do('capacity', 'main')['capacity']
        self.assertEqual(info['face']['latest_capacity'], 8)
        self.assertEqual(info['review']['largest_blank'], 8)
        self.assertEqual(self.do('inventory', 'main')['free'], 1)

    def test_transfer_checks_location_and_open_work(self):
        self.signed()
        self.stock('other')
        with self.assertRaises(BenchFault):
            self.do('transfer-stock', 'blank-1', body={'previous': 'main', 'counter': 'annex'})
        with self.assertRaises(BenchFault):
            self.do('transfer-stock', 'other', body={'previous': 'old', 'counter': 'annex'})
        moved = self.do('transfer-stock', 'other', body={'previous': 'main', 'counter': 'annex'})
        self.assertEqual(moved['counter'], 'annex')
        self.assertFalse(self.do('order-footprint', 'blank-1')['under_press'])

    def test_delivery_rejects_duplicate_serial_and_bad_rail_order(self):
        for bad in ('a,4,face\na,4,face\n', 'a,4,review+face\n'):
            with self.assertRaises(BenchFault):
                self.do('stock-delivery', body={'counter': 'main', 'sheet': 'serial,cells,tracks\n' + bad})
        self.assertEqual(self.do('stock-card', 'main')['count'], 0)
