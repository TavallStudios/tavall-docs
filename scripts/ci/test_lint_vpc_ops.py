"""VPC rule adapter fails closed when the canonical validator or receipts are absent."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tavall_lint.ast_helpers import RepoSnapshot
from tavall_lint.rules_vpc_ops import check_vpc_ops_evidence


class VpcLintTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.record = self.root / '.tavallai/execution/test/record.json'
        self.record.parent.mkdir(parents=True)
        self.plugin = Path(os.environ.get('TAVALL_VPC_VALIDATOR_TEST_ROOT',
                           '/srv/dev-storage/.ai/plugins/Tavall'))

    def test_no_execution_record_is_explicitly_not_applicable(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual('NOT_APPLICABLE', check_vpc_ops_evidence(RepoSnapshot(self.root))[0])

    def test_missing_validator_is_incomplete(self):
        self.record.write_text('{}')
        with patch.dict(os.environ, {'TAVALL_PLUGIN_ROOT': str(self.root / 'missing')}, clear=True):
            self.assertEqual('INCOMPLETE', check_vpc_ops_evidence(RepoSnapshot(self.root))[0])

    def test_actual_validator_rejects_missing_evidence(self):
        self.record.write_text('{}')
        with patch.dict(os.environ, {'TAVALL_PLUGIN_ROOT': str(self.plugin)}, clear=True):
            self.assertEqual('FINDINGS', check_vpc_ops_evidence(RepoSnapshot(self.root))[0])

    def test_actual_validator_accepts_non_ops_reason(self):
        self.record.write_text(json.dumps({'opsNetwork': {'status': 'NOT_APPLICABLE', 'reason': 'text-only fixture'}}))
        with patch.dict(os.environ, {'TAVALL_PLUGIN_ROOT': str(self.plugin)}, clear=True):
            self.assertEqual('PASS', check_vpc_ops_evidence(RepoSnapshot(self.root))[0])


if __name__ == '__main__':
    unittest.main()
