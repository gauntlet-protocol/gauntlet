import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import suite


class SuiteTests(unittest.TestCase):
    def test_freeze_and_inventory(self):
        self.assertTrue(suite.verify_freeze())
        self.assertEqual(len(suite.inventory()['families']), 10)

    def test_missing_frozen_file_record(self):
        saved = suite.read(suite.MANIFEST)
        saved['files'].pop(next(iter(saved['files'])))
        with patch.object(suite, 'read', return_value=saved):
            with self.assertRaisesRegex(ValueError, 'FROZEN_MISMATCH'):
                suite.verify_freeze()

    def test_duplicate_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'bad.json'
            p.write_text('{"x": 1, "x": 2}')
            with self.assertRaises(ValueError):
                suite.read(p)

    def test_replay_and_forgery(self):
        capsule = suite.evaluate()
        self.assertEqual(capsule['payload']['suite_verdict'], 'PASS')
        self.assertEqual(len(capsule['payload']['results']), 14)
        self.assertEqual(suite.verify(capsule), 'PASS')
        changed = copy.deepcopy(capsule)
        changed['payload']['assurance'] = 'ATTESTED'
        with self.assertRaisesRegex(ValueError, 'digest mismatch'):
            suite.verify(changed)
        changed['sha256'] = suite.digest(changed['payload'])
        with self.assertRaisesRegex(ValueError, 'differs from local replay'):
            suite.verify(changed)
