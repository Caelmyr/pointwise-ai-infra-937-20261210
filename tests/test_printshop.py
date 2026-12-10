from postmark.rules import BenchFault
from tests.support import BenchCase


class TestPrintshop(BenchCase):
    def test_signing_idempotent_and_card_committed(self):
        order = self.signed()
        self.assertEqual(self.do('sign', body=order['request']), order)
        with self.assertRaises(BenchFault):
            self.do('sign', body={**order['request'], 'job': 'elsewhere'})
        self.assertFalse(self.do('stock', 'blank-1')['ready'])

    def test_wrong_size_does_not_bind_order_or_serial(self):
        self.load()
        self.stock(cells=2)
        with self.assertRaises(BenchFault):
            self.do('sign', body={'job': 'try', 'edition': 'festival', 'serial': 'blank-1'})
        self.assertTrue(self.do('stock', 'blank-1')['ready'])
        self.assertEqual(self.do('worklist', 'festival')['work'], [])

    def test_quoted_newlines_survive_order_round_trip(self):
        self.load(sample='quoted')
        self.stock()
        self.do('sign', body={'job': 'job-a', 'edition': 'festival', 'serial': 'blank-1'})
        slip = self.do('order-card', 'job-a')['order']
        self.assertIn('旧\\nR99,1:线', slip)
        self.assertTrue(self.do('verify-order', 'job-a', body={'order': slip})['matches'])
        altered = self.do('verify-order', 'job-a', body={'order': slip.replace('关', '古').replace('關', '古')})
        self.assertEqual(altered['different_fields'], ['impressions'])

    def test_unicode_separator_is_not_an_order_line_break(self):
        self.do('compose-edition', body={'edition': 'festival', 'inscriptions': ['a\u2028b']})
        self.stock()
        self.do('sign', body={'job': 'job-a', 'edition': 'festival', 'serial': 'blank-1'})
        slip = self.do('order-card', 'job-a')['order']
        self.assertTrue(self.do('verify-order', 'job-a', body={'order': slip})['matches'])

    def test_waiting_list_tracks_actual_pull(self):
        order = self.signed()
        self.assertEqual(self.do('print-queue', 'main')[0]['stamp'], order['stamp'])
        self.printed()
        self.assertFalse(self.do('print-queue', 'main'))
        self.assertEqual(self.do('worklist', 'festival')['ready'], 0)

    def test_die_stock_counts_repeated_scalars(self):
        self.do('compose-edition', body={'edition': 'festival', 'inscriptions': ['印印a', 'a']})
        self.stock()
        self.do('sign', body={'job': 'job-a', 'edition': 'festival', 'serial': 'blank-1'})
        dies = self.do('die-stock', 'job-a')['sets'][0]
        self.assertEqual(dies['cells'], [1, 2])
        self.assertEqual(dies['dies'], {'印': 2, 'a': 2})
