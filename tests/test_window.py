from postmark.ledger import Ledger
from postmark.rules import BenchFault
from tests.support import BenchCase


class TestWindow(BenchCase):
    def request(self, scan='check-1', ticket='ticket-1', purpose='exchange'):
        return {'ticket': ticket, 'purpose': purpose, 'recipient': 'Guest', 'scan': scan}

    def test_failed_scan_refuses_claim_until_corrected(self):
        ink = self.printed()['image']
        self.observed(ink.replace('桥', '古'))
        with self.assertRaises(BenchFault):
            self.do('claim', 'job-a', body=self.request())
        self.assertEqual(self.do('pickup-card', 'job-a')['stage'], 'awaiting-scan')
        self.observed(ink, name='check-2')
        self.assertEqual(self.do('pickup-card', 'job-a')['stage'], 'ready')
        outcome = self.do('claim', 'job-a', body=self.request('check-2'))
        self.assertEqual(outcome['ticket'], 'ticket-1')
        self.assertEqual(len(self.do('attempts', 'job-a')), 2)

    def test_receipt_reopens_with_independent_print_chain(self):
        outcome = self.collected()
        fingerprints = self.db.audit()
        self.db = Ledger(self.path)
        self.assertEqual(self.do('receipt', 'ticket-1'), outcome)
        self.assertEqual(self.do('locate-ticket', 'job-a')['digest'], outcome['digest'])
        self.assertEqual(self.do('receipt-cell', 'ticket-1', '2')['impressions'][0]['text'], '桥')
        self.assertEqual(self.db.audit(), fingerprints)

    def test_correct_scan_cannot_be_used_at_other_counter(self):
        self.observed(self.printed()['image'])
        with self.assertRaises(BenchFault):
            self.do('claim', 'job-a', body=self.request(purpose='review'))
        self.assertIsNone(self.do('status', 'job-a')['claimed'])
        self.assertEqual(self.do('counter-log', 'review')['count'], 0)

    def test_second_ticket_cannot_claim_same_card(self):
        old = self.collected()
        self.assertEqual(self.do('claim', 'job-a', body=self.request()), old)
        with self.assertRaises(BenchFault):
            self.do('claim', 'job-a', body=self.request(ticket='second'))
        self.assertEqual(self.do('recipient-log', 'Guest')['total'], 1)

    def test_paper_certificate_is_verified_against_counter(self):
        self.collected()
        document = self.do('paper-receipt', 'ticket-1')['certificate']
        approved = self.do('verify-receipt', 'exchange', body={'certificate': document})
        self.assertEqual(approved['accepted_at'], 'exchange')
        for purpose, text in (('review', document), ('exchange', document.replace('Guest', 'Yan'))):
            with self.assertRaises(BenchFault):
                self.do('verify-receipt', purpose, body={'certificate': text})

    def test_valid_scan_of_other_physical_card_is_rejected(self):
        ink = self.printed()['image']
        self.printed('job-b', 'blank-2')
        self.observed(ink)
        with self.assertRaises(BenchFault):
            self.do('claim', 'job-b', body=self.request())
        progress = self.do('edition-pickups', 'festival')['pickup']
        self.assertEqual([row['stage'] for row in progress], ['ready', 'awaiting-scan'])
