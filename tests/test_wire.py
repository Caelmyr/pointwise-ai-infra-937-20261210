import random
import unittest

from postmark.rules import BenchFault
from postmark.samplebook import tape
from postmark.wire import Reader, TapeFault, compose


def collect(*plugs):
    reader = Reader()
    for plug in plugs:
        reader.push(plug)
    return reader.finish()


class TestWire(unittest.TestCase):
    def test_every_cut_including_scalar_payload(self):
        raw = tape('quoted')
        expected = collect(raw)
        self.assertEqual(expected[2]['text'], '旧\nR99,1:线')
        for stop in range(len(raw) + 1):
            self.assertEqual(collect(raw[:stop], b'', raw[stop:]), expected, stop)
        self.assertEqual(collect(*(bytes((byte,)) for byte in raw)), expected)

    def test_glyph_span_keeps_original_scalars(self):
        text = 'e\u0301🦋\u2028'
        raw = compose([text])
        output = collect(raw)[0]
        self.assertIn(b'I1,4:', raw)
        self.assertEqual(output['text'], text)
        start, stop = output['payload']
        self.assertEqual(raw[start:stop], text.encode('utf-8'))
        self.assertEqual(output['source'], [4, stop + 1])

    def test_open_tail_never_seals_or_recovers(self):
        raw = b'PP1\nI1,1:' + '關'.encode()[:2]
        decoder = Reader()
        decoder.push(raw)
        self.assertEqual(decoder.progress()['waiting_for_glyphs'], 1)
        with self.assertRaises(TapeFault) as stop:
            decoder.finish()
        self.assertEqual(stop.exception.position, len(raw))
        with self.assertRaises(TapeFault) as after:
            decoder.push(b'\x9c\nZ1\n')
        self.assertIs(stop.exception, after.exception)

    def test_malformed_transitions_reject(self):
        for raw in (b'PP1\nI01,1:x\nZ1\n', b'PP1\nI1,0:\nZ1\n', b'PP1\nI1,1:\xff\nZ1\n',
                    b'PP1\nI1,1:xx\nZ1\n', b'PP1\nI1,1:x\nZ1\nX', b'PX'):
            with self.subTest(raw=raw):
                with self.assertRaises(TapeFault):
                    collect(raw[:9], raw[9:])

    def test_compose_limits_and_scalars(self):
        for inks in ([], [''], ['\ud800'], ['a'*65], [5], ['a']*33, 'a'):
            with self.subTest(inks=repr(inks)):
                with self.assertRaises(BenchFault):
                    compose(inks)

    def test_seeded_partition_not_dependent_on_parcel_layout(self):
        source = tape('ordinary')
        expected = collect(source)
        prng = random.Random(57)
        for _ in range(20):
            points = [0, *sorted(prng.sample(range(len(source)), 7)), len(source)]
            self.assertEqual(collect(*(source[a:b] for a, b in zip(points, points[1:]))), expected)

    def test_revision_record_parses_at_every_cut(self):
        raw = tape('revision')
        expected = collect(raw)
        self.assertEqual([row['command'] for row in expected], ['I', 'I', 'I', 'I', 'R', 'Z'])
        revision = expected[4]
        self.assertEqual((revision['command'], revision['cell'], revision['text']), ('R', 2, '關'))
        self.assertEqual(revision['source'], [50, 59])
        self.assertEqual(revision['payload'], [55, 58])
        self.assertEqual(raw[55:58], '關'.encode('utf-8'))
        for cut in range(len(raw) + 1):
            self.assertEqual(collect(raw[:cut], b'', raw[cut:]), expected, cut)

    def test_revision_payload_keeps_literal_breaks_and_verb_lookalikes(self):
        # The R99,1: line inside a glyph field is payload, never an actual record.
        raw = tape('quoted')
        rows = collect(*(bytes((byte,)) for byte in raw))
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[2]['text'], '旧\nR99,1:线')
        self.assertEqual(rows[2]['source'], [22, 41])

    def test_truncated_multibyte_revision_fault_is_stable(self):
        raw = tape('broken')
        offsets = []
        for width in (1, 7, len(raw)):
            with self.assertRaises(TapeFault) as stop:
                reader = Reader()
                for piece in (raw[i:i + width] for i in range(0, len(raw), width)):
                    reader.push(piece)
                reader.finish()
            offsets.append(stop.exception.position)
        self.assertEqual(offsets, [len(raw)] * 3)
