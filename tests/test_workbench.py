from concurrent.futures import ThreadPoolExecutor
from io import BytesIO, StringIO
import json
import sqlite3
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from postmark.__main__ import main
from postmark.desk import routes, run
from postmark.ledger import Ledger
from postmark.rules import BenchFault
from postmark.samplebook import tape
from tests.support import BenchCase


class TestWorkbench(BenchCase):
    def cli(self, *command, stdin=''):
        output, errors = StringIO(), StringIO()
        args = ['postmark', '--db', str(self.path), *command]
        with patch('sys.argv', args), patch('sys.stdin', StringIO(stdin)), redirect_stdout(output), redirect_stderr(errors):
            result = main()
        return result, output.getvalue(), errors.getvalue()

    def test_cli_demo_then_separate_invocation_reads_receipt(self):
        status, payload, errors = self.cli('demo')
        self.assertEqual((status, errors), (0, ''))
        demo = json.loads(payload)
        self.assertEqual(demo['receipt']['request']['purpose'], 'exchange')
        status, payload, errors = self.cli('receipt', 'picked')
        self.assertEqual((status, errors), (0, ''))
        self.assertEqual(json.loads(payload), demo['receipt'])

    def test_cli_refuses_truncation_and_does_not_create_register_entry(self):
        status, output, errors = self.cli('load-case', 'broken', '--chunk', '1')
        self.assertNotEqual(status, 0)
        self.assertEqual(output, '')
        self.assertIn('byte', errors)
        found, output, errors = self.cli('editions')
        self.assertEqual((found, json.loads(output), errors), (0, [], ''))

    def test_cli_reads_utf8_from_real_file_and_restricts_chunk_length(self):
        copy = self.path.with_name('office.pp1')
        copy.write_bytes(tape('quoted'))
        good, output, errors = self.cli('ingest', 'copy', str(copy), '--chunk', '1')
        self.assertEqual((good, errors), (0, ''))
        self.assertEqual(json.loads(output)['cells'][2]['text'], '旧\nR99,1:线')
        failed, _, errors = self.cli('ingest', 'other', str(copy), '--chunk', '0')
        self.assertNotEqual(failed, 0)
        self.assertIn('chunk length', errors)

    def test_cli_reads_json_form_and_rejects_extra_keys(self):
        details = {'serial': 'abc', 'counter': 'south', 'cells': 4, 'rails': ['face']}
        good, data, _ = self.cli('register-stock', '-', stdin=json.dumps(details))
        self.assertEqual(good, 0)
        self.assertEqual(json.loads(data), details)
        status, output, errors = self.cli('register-stock', '-', stdin=json.dumps({**details, 'unknown': True}))
        self.assertNotEqual(status, 0)
        self.assertEqual(output, '')
        self.assertIn('expected fields', errors)

    def test_route_schema_exposes_binary_and_json_workbench(self):
        pairs = {(row['method'], row['path']) for row in routes()}
        self.assertIn(('POST', '/tape/{id}'), pairs)
        for action in ('compose-edition', 'sign', 'press/{id}', 'inspect/{id}', 'claim/{id}'):
            self.assertIn(('POST', '/bench/' + action), pairs)
        for action in ('edition/{id}', 'image/{id}', 'receipt/{id}', 'pickup-card/{id}'):
            self.assertIn(('GET', '/bench/' + action), pairs)
        with self.assertRaises(BenchFault):
            run(self.db, 'image')

    def test_competing_order_writes_preserve_one_claim_on_blank(self):
        self.load()
        self.stock()

        def reserve(name):
            try:
                return run(Ledger(self.path), 'sign', data={'job': name, 'edition': 'festival', 'serial': 'blank-1'})
            except BenchFault as fault:
                return fault.status

        with ThreadPoolExecutor(max_workers=2) as queue:
            first, second = list(queue.map(reserve, ('one', 'two')))
        orders = [value for value in (first, second) if isinstance(value, dict)]
        self.assertEqual(len(orders), 1)
        self.assertIn(409, (first, second))
        self.assertEqual(orders[0]['job'], self.do('stock', 'blank-1')['job'])

    def test_audit_rejects_broken_ancestral_chain(self):
        self.load()
        self.stock()
        with sqlite3.connect(self.path) as database:
            database.execute("UPDATE press_archive SET snapshot = ? WHERE revision = 1", (b'{}',))
        with self.assertRaises(BenchFault) as failure:
            self.db.audit()
        self.assertIn('revision 1', str(failure.exception))

    def test_bad_binary_form_does_not_consume_archive(self):
        fake_input = type('Console', (), {'buffer': BytesIO(b'PP1\nI1,1:\xff\nZ1\n')})()
        args = ['postmark', '--db', str(self.path), 'ingest', 'bad', '-', '--chunk', '1']
        with patch('sys.argv', args), patch('sys.stdin', fake_input), redirect_stderr(StringIO()) as errors:
            status = main()
        self.assertNotEqual(status, 0)
        self.assertIn('invalid UTF-8', errors.getvalue())
        self.assertEqual(self.db.audit()['snapshots'], [])

    def test_cli_stage_trace_reports_sample_and_handoff(self):
        self.assertEqual(self.cli('demo')[0], 0)
        status, payload, error = self.cli('stages')
        self.assertEqual((status, error), (0, ''))
        stages = json.loads(payload)
        self.assertEqual(stages[2]['count_changes'], {'jobs': 1})
        self.assertEqual(stages[-1]['count_changes'], {'receipts': 1})
