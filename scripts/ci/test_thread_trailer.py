#!/usr/bin/env python3
"""Tests for check_thread_trailer.py and the git hook templates. Run: python3 scripts/ci/test_thread_trailer.py"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CI_DIR = Path(__file__).resolve().parent
REPO_ROOT = CI_DIR.parents[1]
HOOKS_DIR = REPO_ROOT / "scripts" / "git-hooks"
sys.path.insert(0, str(CI_DIR))
import check_thread_trailer as trailer  # noqa: E402


def iso_offset(minutes: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


class TrailerGrammarTest(unittest.TestCase):
    def test_valid_trailers(self):
        self.assertEqual([], trailer.validate_message(
            "Fixed: Something\n\nThread: claude-code:11111111-2222-3333-4444-555555555555"))
        self.assertEqual([], trailer.validate_message("Docs: Update\n\nThread: human:tj"))
        self.assertEqual([], trailer.validate_message("Test: Run\n\nThread: ci:run-20261223-1"))
        self.assertEqual([], trailer.validate_message(
            "Changed: Work\n\nThread: codex:11111111-2222-3333-4444-555555555555\n"
            "Worktree: tavall-docs/working/test\nLease: abc-123"))

    def test_missing_and_malformed(self):
        self.assertTrue(any("Missing required commit trailer" in f for f in trailer.validate_message("Fixed: No trailer")))
        self.assertTrue(any("not in the canonical enum" in f for f in trailer.validate_message(
            "Fixed: Bad\n\nThread: Codex:11111111-2222-3333-4444-555555555555")))
        self.assertTrue(any("Malformed" in f for f in trailer.validate_message(
            "Fixed: Bad\n\nThread: codex")))
        self.assertTrue(any("Worktree trailer" in f for f in trailer.validate_message(
            "Fixed: Bad\n\nThread: human:tj\nWorktree: nodash")))

    def test_merge_and_revert_are_exempt(self):
        self.assertEqual([], trailer.validate_message("Merge pull request #1 from x/y"))
        self.assertEqual([], trailer.validate_message('Revert "Fixed: Thing"'))
        self.assertTrue(trailer.validate_message("Fixed: Thing"))

    def test_extract_thread(self):
        self.assertEqual(("claude-code", "abc-123"),
                         trailer.extract_thread("Fixed: x\n\nThread: claude-code:abc-123"))

    def test_cli_warn_only_and_strict_exit(self):
        strict = subprocess.run([sys.executable, str(CI_DIR / "check_thread_trailer.py"),
                                 "--message", "Fixed: No trailer"], capture_output=True, text=True)
        self.assertEqual(1, strict.returncode)
        self.assertIn("FAIL provenance.thread-trailer", strict.stderr)
        warn = subprocess.run([sys.executable, str(CI_DIR / "check_thread_trailer.py"),
                               "--message", "Fixed: No trailer", "--warn-only"], capture_output=True, text=True)
        self.assertEqual(0, warn.returncode)
        self.assertIn("WARN provenance.thread-trailer", warn.stderr)


class GitHookTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.repo = base / "repo"
        self.repo.mkdir()
        self.leases = base / "leases"
        self.env = dict(os.environ, TAVALL_AI_LEASE_DIR=str(self.leases), TAVALL_WORKSPACES_ROOT=str(base / "workspaces"),
                        TAVALL_THREAD_ID="thread-a", TAVALL_PROVIDER="claude-code")
        self.git("init", "-q", "-b", "working/hook-test")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Test")
        self.git("config", "core.hooksPath", str(HOOKS_DIR))
        (self.repo / "a.txt").write_text("one\n", encoding="utf-8")
        self.git("add", "a.txt")
        self.git("commit", "-q", "-m", "Docs: Add fixture\n\nThread: claude-code:11111111-2222-3333-4444-555555555555")

    def git(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(["git", *args], cwd=self.repo, env=self.env, capture_output=True,
                              text=True, check=check)

    def write_lease(self, lease_id: str, thread: str, files: list[str], *, state: str = "ACTIVE") -> Path:
        lease = {
            "schemaVersion": 1, "leaseId": lease_id, "repo": self.repo.name, "branch": "working/hook-test",
            "worktreePath": str(self.repo.resolve()), "threadId": thread, "provider": "codex",
            "principal": f"codex:{thread}", "files": files,
            "acquiredAt": iso_offset(-10), "heartbeatAt": iso_offset(-1), "expiresAt": iso_offset(60),
            "state": state, "updatedAt": iso_offset(-1),
        }
        path = self.leases / self.repo.name / f"{lease_id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(lease), encoding="utf-8")
        return path

    def set_blocking(self, value: bool) -> None:
        self.leases.mkdir(parents=True, exist_ok=True)
        (self.leases / "settings.json").write_text(json.dumps({"schemaVersion": 1, "blocking": value}),
                                                   encoding="utf-8")

    def test_commit_msg_warns_without_blocking(self):
        (self.repo / "b.txt").write_text("two\n", encoding="utf-8")
        self.git("add", "b.txt")
        proc = self.git("commit", "-q", "-m", "Changed: Add b", check=False)
        self.assertEqual(0, proc.returncode, proc.stderr)
        self.assertIn("WARN provenance.thread-trailer", proc.stderr)

    def test_pre_commit_lease_denial_warn_only_and_blocking(self):
        self.write_lease("lease-other", "thread-b", ["a.txt"])
        (self.repo / "b.txt").write_text("two\n", encoding="utf-8")
        self.git("add", "b.txt")
        proc = self.git("commit", "-q", "-m", "Changed: Add b\n\nThread: claude-code:11111111-2222-3333-4444-555555555555", check=False)
        self.assertEqual(0, proc.returncode, proc.stderr)
        self.assertIn("WARN provenance.worktree-lease-owner", proc.stderr)

        self.set_blocking(True)
        (self.repo / "c.txt").write_text("three\n", encoding="utf-8")
        self.git("add", "c.txt")
        proc = self.git("commit", "-q", "-m", "Changed: Add c\n\nThread: claude-code:11111111-2222-3333-4444-555555555555", check=False)
        self.assertNotEqual(0, proc.returncode)
        self.assertIn("blocking enabled", proc.stderr)
        self.set_blocking(False)

    def test_post_commit_records_files_in_lease(self):
        lease_path = self.write_lease("lease-a", "thread-a", [])
        (self.repo / "b.txt").write_text("two\n", encoding="utf-8")
        self.git("add", "b.txt")
        self.git("commit", "-q", "-m", "Changed: Add b\n\nThread: claude-code:11111111-2222-3333-4444-555555555555")
        lease = json.loads(lease_path.read_text(encoding="utf-8"))
        self.assertIn("b.txt", lease["files"])

    def test_pre_push_warns_on_overlapping_open_branch_files(self):
        (self.repo / "b.txt").write_text("two\n", encoding="utf-8")
        self.git("add", "b.txt")
        self.git("commit", "-q", "-m", "Changed: Add b\n\nThread: claude-code:11111111-2222-3333-4444-555555555555")
        self.write_lease("lease-c", "thread-c", ["b.txt"])
        proc = subprocess.run([str(HOOKS_DIR / "pre-push")], cwd=self.repo, env=self.env,
                              input="", capture_output=True, text=True)
        self.assertEqual(0, proc.returncode)
        self.assertIn("WARN provenance.overlapping-open-branches", proc.stderr)

    def test_hooks_fail_open_when_store_broken(self):
        blocker = Path(self.temp.name) / "not-a-dir"
        blocker.write_text("x", encoding="utf-8")
        env = dict(self.env, TAVALL_AI_LEASE_DIR=str(blocker))
        (self.repo / "b.txt").write_text("two\n", encoding="utf-8")
        subprocess.run(["git", "add", "b.txt"], cwd=self.repo, env=env, check=True)
        proc = subprocess.run(["git", "commit", "-q", "-m", "Changed: Add b\n\nThread: claude-code:bad"],
                              cwd=self.repo, env=env, capture_output=True, text=True)
        self.assertEqual(0, proc.returncode, proc.stderr)


if __name__ == "__main__":
    unittest.main()
