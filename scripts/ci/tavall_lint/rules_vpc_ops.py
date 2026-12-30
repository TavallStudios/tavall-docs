"""Delegate VPC operation evidence to the existing Tavall AI execution gate."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from tavall_lint.ast_helpers import RepoSnapshot


def check_vpc_ops_evidence(snap: RepoSnapshot) -> tuple[str, list[str]]:
    explicit = os.environ.get('TAVALL_EXECUTION_EVIDENCE_RECORD')
    records = [Path(explicit)] if explicit else sorted((snap.root / '.tavallai' / 'execution').glob('**/record.json'))
    if not records:
        return 'NOT_APPLICABLE', ['No agent execution records supplied; the agent handoff gate requires opsNetwork separately']
    plugin = Path(os.environ.get('TAVALL_PLUGIN_ROOT', '/srv/dev-storage/.ai/plugins/Tavall'))
    validator = plugin / 'agents/tavall-orchestrator/tools/execution-evidence/ops_network.py'
    if not validator.is_file():
        return 'INCOMPLETE', ['Canonical VPC execution-evidence validator is unavailable']
    findings = []
    for record in records:
        try:
            result = subprocess.run([sys.executable, str(validator), '--record', str(record)],
                                    capture_output=True, text=True, timeout=20, check=False)
        except (OSError, subprocess.TimeoutExpired) as error:
            return 'INCOMPLETE', [f'VPC evidence validator failed: {error}']
        if result.returncode:
            findings.append(f'{record}: {result.stdout.strip() or result.stderr.strip()}')
    return ('FINDINGS', findings) if findings else ('PASS', [])


VPC_OPS_ENGINES = {'agent-vpc-operations-evidence': check_vpc_ops_evidence}
