from postmark.inkroom import decode
from postmark.rules import BenchFault
from tests.support import BenchCase


class TestInkroom(BenchCase):
    def test_press_requires_order_signature_and_card(self):
        order = self.signed()
        self.stock('other')
        for serial, stamp in (('other', order['stamp']), ('blank-1', 'random')):
            with self.assertRaises(BenchFault):
                self.do('press', 'job-a', body={'serial': serial, 'stamp': stamp, 'press': 'bench-press'})
        self.assertFalse(self.do('order-footprint', 'blank-1')['under_press'])

    def test_pull_replay_only_at_original_press(self):
        press = self.printed()
        self.assertEqual(self.printed(), press)
        with self.assertRaises(BenchFault):
            self.do('press', 'job-a', body={'serial': 'blank-1', 'stamp': press['stamp'], 'press': 'spare-press'})
        self.assertEqual(self.do('print-by-serial', 'blank-1')['image_digest'], press['image_digest'])
        self.assertTrue(self.do('order-footprint', 'blank-1')['under_press'])

    def test_transfer_catches_changed_mark_without_changing_archive(self):
        printed = self.printed()
        original = self.do('check-transfer', 'job-a', body={'image': printed['image']})
        self.assertTrue(original['same_bytes'])
        altered = printed['image'].replace('港', '古')
        self.assertEqual(self.do('check-transfer', 'job-a', body={'image': altered})['different_rows'], [1])
        self.assertEqual(self.do('image', 'job-a'), printed)

    def test_csv_rejects_bad_quotes_and_mixed_serials(self):
        heading = 'serial,rail,cell,style,text\r\n'
        for text in ('a,face,1,letter,"x', 'a,face,1,letter,x\nb,face,2,letter,y\n', 'a,face,x,letter,b\n'):
            with self.assertRaises(BenchFault):
                decode(heading + text)

    def test_rail_report_reads_ink_not_order_labels(self):
        self.printed()
        proof = self.do('rail-proof', 'job-a')
        self.assertEqual(proof['cells'][1], {'cell': 2, 'face': '桥', 'review': None, 'cancelled': False})
        self.assertEqual(self.do('pull-report', 'bench-press')['impressions'], 4)
        self.assertEqual(self.do('pull-report', 'different')['cards'], [])

    def test_ink_count_keeps_multiline_impression(self):
        self.do('compose-edition', body={'edition': 'festival', 'inscriptions': ['上\n下', '另']})
        self.stock()
        order = self.do('sign', body={'job': 'job-a', 'edition': 'festival', 'serial': 'blank-1'})
        self.do('press', 'job-a', body={'serial': 'blank-1', 'stamp': order['stamp'], 'press': 'bench-press'})
        self.assertEqual(self.do('viewed', 'job-a')['impressions'][0]['text'], '上\n下')
        self.assertEqual(self.do('ink-count', 'job-a')['counts'][0]['row_breaks'], 1)
