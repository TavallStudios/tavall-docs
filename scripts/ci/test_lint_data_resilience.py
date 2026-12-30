"""Real-repository checks for data.operation-classification-fail-closed and runtime.db-outage-non-restarting-health."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tavall_lint.ast_helpers import RepoSnapshot  # noqa: E402
from tavall_lint.rules_data_resilience import (  # noqa: E402
    check_data_operation_classification,
    check_db_outage_non_restarting_health,
)


def git_repo(files: dict[str, str]) -> Path:
    root = Path(tempfile.mkdtemp(prefix="lint-resilience-"))
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    return root


MAIN = "svc/src/main/java/org/tavall/svc/"


class OperationClassificationTest(unittest.TestCase):
    def test_settlement_declared_offline_acceptable_is_a_finding(self):
        root = git_repo({MAIN + "billing/InvoiceSettlementHandler.java":
                         "class InvoiceSettlementHandler { Object c = DataOperationClass.OPTIMISTICALLY_MERGEABLE; }\n"})
        status, findings = check_data_operation_classification(RepoSnapshot(root))
        self.assertEqual(status, "FINDINGS")
        self.assertIn("GLOBALLY_AUTHORITY_REQUIRED", findings[0])

    def test_authority_required_settlement_and_classified_profile_pass(self):
        root = git_repo({
            MAIN + "billing/InvoiceSettlementHandler.java":
                "class A { Object c = DataOperationClass.GLOBALLY_AUTHORITY_REQUIRED; }\n",
            MAIN + "profile/ProfileWriter.java":
                "class B { Object r = MutationRecord.builder()\n .owner(\"p\")\n "
                ".operationClass(DataOperationClass.OPTIMISTICALLY_MERGEABLE)\n .build(); }\n",
        })
        self.assertEqual(check_data_operation_classification(RepoSnapshot(root)), ("PASS", []))

    def test_builder_chain_without_classification_is_a_finding(self):
        root = git_repo({MAIN + "profile/ProfileWriter.java":
                         "class B { Object r = MutationRecord.builder().owner(\"p\").recordId(\"x\").build(); }\n"})
        status, findings = check_data_operation_classification(RepoSnapshot(root))
        self.assertEqual(status, "FINDINGS")
        self.assertIn(".operationClass", findings[0])

    def test_comments_and_contract_modules_are_ignored(self):
        root = git_repo({
            MAIN + "lease/LeaseNotes.java": "class L { // DataOperationClass.APPEND_ONLY is wrong here\n }\n",
            "tavall-database-resilience-api/src/main/java/org/tavall/database/resilience/lease/X.java":
                "class X { Object c = DataOperationClass.APPEND_ONLY; }\n",
        })
        self.assertEqual(check_data_operation_classification(RepoSnapshot(root))[0], "PASS")

    def test_repository_without_resilience_contracts_is_not_applicable(self):
        root = git_repo({MAIN + "A.java": "class A {}\n"})
        self.assertEqual(check_data_operation_classification(RepoSnapshot(root))[0], "NOT_APPLICABLE")


class NonRestartingHealthTest(unittest.TestCase):
    def test_liveness_calling_the_database_is_a_finding(self):
        root = git_repo({MAIN + "health/ServiceLivenessCheck.java":
                         "class ServiceLivenessCheck { boolean isLive() { return dataSource.getConnection().isValid(2); } }\n"})
        status, findings = check_db_outage_non_restarting_health(RepoSnapshot(root))
        self.assertEqual(status, "FINDINGS")
        self.assertIn("readiness", findings[0])

    def test_spring_liveness_group_with_db_is_a_finding(self):
        root = git_repo({"app/src/main/resources/application.yml":
                         "management:\n  endpoint:\n    health:\n      group:\n        liveness:\n          include: livenessState,db\n"})
        status, findings = check_db_outage_non_restarting_health(RepoSnapshot(root))
        self.assertEqual(status, "FINDINGS")

    def test_process_only_liveness_and_db_readiness_pass(self):
        root = git_repo({
            MAIN + "health/ServiceLivenessCheck.java": "class ServiceLivenessCheck { boolean isLive() { return true; } }\n",
            MAIN + "health/ReadinessCheck.java": "class ReadinessCheck { boolean ready() { return dataSource.getConnection().isValid(2); } }\n",
            "app/src/main/resources/application.properties":
                "management.endpoint.health.group.liveness.include=livenessState\n"
                "management.endpoint.health.group.readiness.include=readinessState,db\n",
        })
        self.assertEqual(check_db_outage_non_restarting_health(RepoSnapshot(root)), ("PASS", []))

    def test_repository_without_liveness_is_not_applicable(self):
        root = git_repo({MAIN + "A.java": "class A {}\n"})
        self.assertEqual(check_db_outage_non_restarting_health(RepoSnapshot(root))[0], "NOT_APPLICABLE")


if __name__ == "__main__":
    unittest.main()
