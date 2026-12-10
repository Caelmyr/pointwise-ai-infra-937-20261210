from postmark.desk import ingest
from postmark.ledger import Ledger
from postmark.rules import BenchFault
from postmark.samplebook import tape
from tests.support import BenchCase


class TestEditions(BenchCase):
    def test_stream_repeat_binds_exact_tape_once(self):
        expected = self.load(width=1)
        self.assertEqual(self.load(width=7), expected)
        self.assertEqual(len(self.db.audit()['snapshots']), 1)
        with self.assertRaises(BenchFault):
            self.load(sample='quoted')
        self.db = Ledger(self.path)
        self.assertEqual(self.do('edition', 'festival'), expected)

    def test_failed_seal_or_gap_does_not_publish(self):
        specimens = (b'PP1\nI1,1:x\nI1,1:y\nZ2\n', b'PP1\nI2,1:x\nZ1\n', b'PP1\nI1,1:x\nZ2\n')
        for raw in specimens:
            with self.assertRaises(BenchFault):
                ingest(self.db, 'a', (raw[:3], raw[3:]))
        self.assertEqual(self.do('editions'), [])
        self.assertFalse(self.db.audit()['snapshots'])

    def test_locate_maps_continuation_byte_and_literal_break(self):
        self.load(sample='quoted')
        column = self.do('cell', 'festival', '3')
        start = column['payload'][0]
        char = self.do('locate', 'festival', str(start + 2))
        self.assertEqual(char['glyph'], {'index': 0, 'scalar': '旧', 'byte_span': [start, start + 3]})
        self.assertEqual(self.do('locate', 'festival', str(start + 3))['glyph']['scalar'], '\n')
        self.assertEqual(self.do('locate', 'festival', '0')['field'], 'leader')

    def test_source_match_and_short_return(self):
        self.load()
        match = self.do('check-source', 'festival', body={'tape_hex': tape('ordinary').hex()})
        self.assertTrue(match['authentic'])
        changed = self.do('check-source', 'festival', body={'tape_hex': tape('ordinary')[:-1].hex()})
        self.assertFalse(changed['authentic'])
        self.assertEqual(changed['received_bytes'], match['expected_bytes'] - 1)

    def test_edition_composition_and_comparison(self):
        self.do('compose-edition', body={'edition': 'engraved', 'inscriptions': ['章', 'a\nb']})
        self.do('compose-edition', body={'edition': 'revised', 'inscriptions': ['章', '終', '末']})
        differences = self.do('compare-editions', 'engraved', 'revised')['differences']
        self.assertEqual([entry['cell'] for entry in differences], [2, 3])
        self.assertIsNone(differences[1]['left'])
        self.assertEqual(self.do('layout', 'engraved')['cells'][1]['literal_breaks'], 1)

    def test_gallery_quotes_actual_field(self):
        from csv import DictReader
        from io import StringIO

        self.load(sample='quoted')
        report = self.do('gallery', 'festival')['proof']
        rows = list(DictReader(StringIO(report)))
        self.assertEqual(rows[2]['inscription'], '旧\nR99,1:线')
        self.assertEqual(int(rows[2]['text_first']), self.do('cell', 'festival', '3')['payload'][0])
