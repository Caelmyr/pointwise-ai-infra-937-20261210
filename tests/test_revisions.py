import json

from postmark.rules import BenchFault
from postmark.samplebook import chunks, tape
from postmark.desk import ingest
from postmark.wire import TapeFault
from tests.support import BenchCase


class TestRevisionTapes(BenchCase):
    def test_revision_edition_keeps_both_words_and_byte_spans(self):
        edition = ingest(self.db, 'rev', chunks(tape('revision'), 1))
        cell2 = next(row for row in edition['cells'] if row['cell'] == 2)
        self.assertEqual(cell2['original'], '关')
        self.assertEqual(cell2['text'], '關')
        self.assertEqual(cell2['revision'], '關')
        self.assertTrue(cell2['revised'])
        self.assertEqual(cell2['origin'], [13, 22])
        self.assertEqual(cell2['payload'], [18, 21])
        self.assertEqual(cell2['revision_origin'], [50, 59])
        self.assertEqual(cell2['revision_payload'], [55, 58])
        raw = tape('revision')
        self.assertEqual(raw[slice(*cell2['revision_payload'])], '關'.encode('utf-8'))
        self.assertEqual(raw[slice(*cell2['payload'])], '关'.encode('utf-8'))
        # untouched cells still carry the original-only evidence shape
        cell1 = edition['cells'][0]
        self.assertFalse(cell1['revised'])
        self.assertIsNone(cell1['revision'])
        self.assertEqual(cell1['original'], cell1['text'])

    def test_records_log_exposes_the_R_record_for_replay_review(self):
        ingest(self.db, 'rev', chunks(tape('revision'), 7))
        log = self.do('records', 'rev')
        commands = [(row['command'], row['cell']) for row in log['records']]
        self.assertEqual(commands, [('I', 1), ('I', 2), ('I', 3), ('I', 4), ('R', 2), ('Z', 4)])
        located = self.do('locate', 'rev', '55')
        self.assertEqual(located['field'], 'inscription')
        self.assertEqual(located['record']['command'], 'R')
        self.assertEqual(located['glyph'], {'index': 0, 'scalar': '關', 'byte_span': [55, 58]})

    def test_equal_final_words_still_distinguish_revision_from_plain_tape(self):
        revised = ingest(self.db, 'rev', chunks(tape('revision'), 3))
        plain = ingest(self.db, 'plain', chunks(tape('quoted'), 3))
        self.assertEqual([c['text'] for c in revised['cells']], [c['text'] for c in plain['cells']])
        self.assertTrue(any(c['revised'] for c in revised['cells']))
        self.assertFalse(any(c['revised'] for c in plain['cells']))
        self.assertNotEqual(revised['digest'], plain['digest'])
        report = self.do('compare-editions', 'rev', 'plain')
        self.assertTrue(report['same_inscriptions'])
        self.assertFalse(report['same_tape'])

    def test_ordering_and_uniqueness_violations_publish_nothing(self):
        specimens = (
            b'PP1\nR1,1:x\nI1,1:y\nZ1\n',
            b'PP1\nI1,1:x\nR1,1:y\nR1,1:z\nZ1\n',
            b'PP1\nI1,1:x\nR2,1:y\nZ1\n',
        )
        for raw in specimens:
            with self.assertRaises((TapeFault, BenchFault)):
                ingest(self.db, 'bad', chunks(raw, 2))
        self.assertEqual(self.do('editions'), [])
        self.assertFalse(self.db.audit()['snapshots'])

    def test_broken_revision_never_registers_half_edition(self):
        for width in (1, 7):
            with self.assertRaises(TapeFault) as fault:
                ingest(self.db, 'broken', chunks(tape('broken'), width))
            self.assertEqual(fault.exception.position, 57)
        self.assertEqual(self.do('editions'), [])


class TestAutoSign(BenchCase):
    def prepare(self, sample, rails=('face', 'review')):
        ingest(self.db, sample, chunks(tape(sample), 3))
        self.stock('proof-17', cells=4, rails=list(rails))

    def test_clean_edition_commits_to_exchange_counter(self):
        self.prepare('quoted', rails=('face',))
        order = self.do('auto-sign', body={'job': 'j1', 'edition': 'quoted', 'serial': 'proof-17'})
        self.assertEqual(order['route'], 'exchange')
        self.assertEqual([(m['rail'], m['style']) for m in order['impressions']],
                         [('face', 'letter')] * 4)
        self.assertEqual(order['impressions'][1]['text'], '關')

    def test_revised_edition_commits_to_review_proof_with_void_and_review_rail(self):
        self.prepare('revision')
        order = self.do('auto-sign', body={'job': 'j2', 'edition': 'revision', 'serial': 'proof-17'})
        self.assertEqual(order['route'], 'review')
        dies = {(m['rail'], m['cell'], m['style']): m['text'] for m in order['impressions']}
        self.assertEqual(dies[('face', 2, 'letter')], '关')
        self.assertEqual(dies[('face', 2, 'cancel')], 'VOID')
        self.assertEqual(dies[('review', 2, 'letter')], '關')
        self.assertNotIn(('review', 1, 'letter'), dies)
        self.assertEqual(len(order['impressions']), 6)

    def test_revision_proof_requires_review_rail_card(self):
        self.prepare('revision', rails=('face',))
        with self.assertRaises(BenchFault):
            self.do('auto-sign', body={'job': 'j3', 'edition': 'revision', 'serial': 'proof-17'})
        self.assertTrue(self.do('stock', 'proof-17')['ready'])

    def test_auto_sign_is_idempotent_and_rejects_changed_request(self):
        self.prepare('quoted')
        body = {'job': 'j4', 'edition': 'quoted', 'serial': 'proof-17'}
        first = self.do('auto-sign', body=body)
        self.assertEqual(self.do('auto-sign', body=body), first)
        with self.assertRaises(BenchFault):
            self.do('auto-sign', body={**body, 'job': 'j5'})


class TestRevisionProofChain(BenchCase):
    def setUp(self):
        super().setUp()
        ingest(self.db, 'revision', chunks(tape('revision'), 5))
        self.stock('proof-17', cells=4, rails=['face', 'review'])
        order = self.do('auto-sign', body={'job': 'rev-job', 'edition': 'revision', 'serial': 'proof-17'})
        self.press = self.do('press', 'rev-job',
                             body={'press': 'bench-press', 'serial': 'proof-17', 'stamp': order['stamp']})

    def test_rail_proof_reads_original_void_and_correction(self):
        proof = self.do('rail-proof', 'rev-job')
        self.assertEqual(proof['cells'][1],
                         {'cell': 2, 'face': '关', 'review': '關', 'cancelled': True})
        self.assertEqual(proof['cells'][0], {'cell': 1, 'face': '江', 'review': None, 'cancelled': False})

    def test_review_rail_mismatch_is_localized_and_blocks_claim(self):
        image = self.press['image'].replace('proof-17,review,2,letter,關',
                                            'proof-17,review,2,letter,古')
        result = self.observed(image, name='scan-bad', job='rev-job')
        self.assertFalse(result['accepted'])
        self.assertEqual(result['mismatches'], [
            {'rail': 'review', 'cell': 2, 'style': 'letter', 'reason': 'different-text',
             'expected': '關', 'found': '古'}])
        request = {'ticket': 't1', 'scan': 'scan-bad', 'recipient': 'Guest', 'purpose': 'review'}
        with self.assertRaises(BenchFault):
            self.do('claim', 'rev-job', body=request)
        self.assertIsNone(self.do('pickup-card', 'rev-job')['ticket'])

    def test_missing_void_cancel_is_detected_on_independent_scan(self):
        rows = self.press['image'].splitlines(keepends=True)
        image = ''.join(line for line in rows if ',cancel,' not in line)
        result = self.observed(image, name='scan-nocancel', job='rev-job')
        self.assertFalse(result['accepted'])
        self.assertEqual(result['mismatches'][0],
                         {'rail': 'face', 'cell': 2, 'style': 'cancel', 'reason': 'missing',
                          'expected': 'VOID', 'found': None})

    def test_proof_only_collects_at_review_counter_and_reopens(self):
        self.observed(self.press['image'], name='scan-good', job='rev-job')
        with self.assertRaises(BenchFault):
            self.do('claim', 'rev-job',
                    body={'ticket': 't2', 'scan': 'scan-good', 'recipient': 'Guest', 'purpose': 'exchange'})
        receipt = self.do('claim', 'rev-job',
                          body={'ticket': 't2', 'scan': 'scan-good', 'recipient': 'Guest', 'purpose': 'review'})
        self.assertEqual(receipt['kind'], 'review')
        scans = {row['scan']: row['accepted'] for row in self.do('attempts', 'rev-job')}
        self.assertEqual(scans, {'scan-good': True})
        from postmark.ledger import Ledger
        self.db = Ledger(self.path)
        self.assertEqual(self.do('receipt', 't2')['digest'], receipt['digest'])
        self.assertEqual(self.do('counter-log', 'review')['count'], 1)
        self.assertEqual(self.do('counter-log', 'exchange')['count'], 0)
        self.assertEqual(self.do('image', 'rev-job')['image_digest'], self.press['image_digest'])

    def test_receipt_certificate_round_trips_at_review_only(self):
        self.observed(self.press['image'], name='scan-good', job='rev-job')
        self.do('claim', 'rev-job',
                body={'ticket': 't3', 'scan': 'scan-good', 'recipient': 'Guest', 'purpose': 'review'})
        paper = self.do('paper-receipt', 't3')['certificate']
        self.assertEqual(self.do('verify-receipt', 'review', body={'certificate': paper})['accepted_at'], 'review')
        with self.assertRaises(BenchFault):
            self.do('verify-receipt', 'exchange', body={'certificate': paper})
        json.loads(paper)
