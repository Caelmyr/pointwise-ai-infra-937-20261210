from postmark.rules import BenchFault
from tests.support import BenchCase


class TestReadhead(BenchCase):
    def test_wrong_word_visible_in_findings_and_readiness(self):
        ink = self.printed()['image']
        result = self.observed(ink.replace('桥', '古'))
        self.assertFalse(result['accepted'])
        self.assertEqual(result['mismatches'][0], {'rail': 'face', 'cell': 2, 'style': 'letter',
                                                   'reason': 'different-text', 'expected': '桥', 'found': '古'})
        self.assertIn('桥,古', self.do('findings', 'check-1')['findings'])
        self.assertFalse(self.do('readiness', 'job-a')['verified'])
        self.assertTrue(self.do('scan-index', 'job-a')['review_needed'])

    def test_reordered_scan_rows_have_identical_acceptance(self):
        ink = self.printed()['image']
        header, *rows = ink.splitlines(keepends=True)
        self.assertTrue(self.observed(header + ''.join(reversed(rows)))['accepted'])

    def test_missing_mark_and_extra_location_detected(self):
        ink = self.printed()['image']
        edited = ink.replace('blank-1,face,2,', 'blank-1,face,5,')
        mismatches = self.observed(edited)['mismatches']
        self.assertEqual([(row['cell'], row['reason']) for row in mismatches], [(2, 'missing'), (5, 'unexpected')])
        self.assertEqual(len(self.do('issues-at', 'job-a', '5')['issues']), 1)

    def test_reuse_scan_requires_same_operator_content_and_job(self):
        ink = self.printed()['image']
        self.assertEqual(self.observed(ink), self.observed(ink))
        with self.assertRaises(BenchFault):
            self.do('inspect', 'job-a', body={'scan': 'check-1', 'operator': 'Yan', 'image': ink})
        self.assertEqual(len(self.do('attempts', 'job-a')), 1)

    def test_same_slot_twice_and_other_card_rejected(self):
        ink = self.printed()['image']
        for altered in (ink.replace('blank-1', 'other'), ink + ink.splitlines(keepends=True)[1]):
            with self.assertRaises(BenchFault):
                self.observed(altered)
        self.assertFalse(self.do('attempts', 'job-a'))

    def test_corrected_attempt_links_to_same_print(self):
        ink = self.printed()['image']
        self.observed(ink.replace('桥', '古'))
        self.observed(ink, name='check-2')
        result = self.do('compare-scans', 'check-1', 'check-2')
        self.assertEqual(result['changes'], [{'rail': 'face', 'cell': 2, 'style': 'letter',
                                              'before': '古', 'after': '桥'}])
        self.assertFalse(result['first_accepted'])
        self.assertTrue(result['second_accepted'])
        self.assertEqual(self.do('operator-log', 'Luo')['accepted'], 1)
