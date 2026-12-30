#!/usr/bin/env python3
"""Deterministic validator for the Thread: commit trailer.

Grammar (GIT_WORKFLOW.md section 3.2 PR work-graph metadata):

    Thread: <provider>:<thread-id>

- provider is one of the canonical enum values: antigravity-cli, claude-code,
  codex, devin, gemini-cli, human, ci, unknown;
- thread-id is a UUID for harness providers, or a bounded name/run id for
  human, ci, and unknown;
- optional `Worktree: <repo>/<branch>` and `Lease: <leaseId>` trailers are
  validated for shape when present;
- merge and revert commits are exempt.

First release is warn-only: hooks pass --warn-only, while the standalone
validator exits 1 on failures unless --warn-only is supplied.

Usage:
    check_thread_trailer.py --message-file .git/COMMIT_EDITMSG
    check_thread_trailer.py --message "Fixed: Thing\n\nThread: claude-code:<uuid>"
    check_thread_trailer.py --git-range origin/main..HEAD --warn-only
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys

PROVIDERS: tuple[str, ...] = (
    "antigravity-cli",
    "claude-code",
    "codex",
    "devin",
    "gemini-cli",
    "human",
    "ci",
    "unknown",
)
PROVIDER_SET = frozenset(PROVIDERS)
UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,127}$")
THREAD_LINE_RE = re.compile(r"^Thread:\s*(\S+)\s*$")
WORKTREE_LINE_RE = re.compile(r"^Worktree:\s*(.+?)\s*$")
LEASE_LINE_RE = re.compile(r"^Lease:\s*(\S+)\s*$")
MERGE_SUBJECT = re.compile(r"^Merge ")
REVERT_SUBJECT = re.compile(r'^Revert "')


def is_exempt(message: str) -> bool:
    subject = (message.splitlines() or [""])[0]
    return bool(MERGE_SUBJECT.match(subject) or REVERT_SUBJECT.match(subject))


def extract_thread(message: str) -> tuple[str, str] | None:
    for line in reversed(message.splitlines()):
        match = THREAD_LINE_RE.match(line.strip())
        if match:
            value = match.group(1)
            if ":" in value:
                provider, thread_id = value.split(":", 1)
                return provider, thread_id
            return None
    return None


def validate_message(message: str) -> list[str]:
    """Return deterministic failure strings for one commit message; empty when valid/exempt."""
    if is_exempt(message):
        return []
    failures: list[str] = []
    thread_lines = [line.strip() for line in message.splitlines() if line.strip().startswith("Thread:")]
    if not thread_lines:
        failures.append(
            "Missing required commit trailer 'Thread: <provider>:<uuid>' (or 'Thread: human:<name>' for hand edits). "
            "Add it to the commit message; see GIT_WORKFLOW.md section 3.2.")
    else:
        for line in thread_lines:
            match = THREAD_LINE_RE.match(line)
            if not match:
                failures.append(f"Malformed Thread trailer {line!r}; expected 'Thread: <provider>:<thread-id>'")
                continue
            value = match.group(1)
            if ":" not in value:
                failures.append(f"Malformed Thread trailer {line!r}; expected 'Thread: <provider>:<thread-id>'")
                continue
            provider, thread_id = value.split(":", 1)
            if provider not in PROVIDER_SET:
                failures.append(
                    f"Thread provider {provider!r} is not in the canonical enum: {', '.join(PROVIDERS)}")
            if provider in ("human", "ci", "unknown"):
                if not ID_RE.match(thread_id):
                    failures.append(f"Thread id {thread_id!r} is malformed")
            elif not (UUID_RE.match(thread_id) or ID_RE.match(thread_id)):
                failures.append(f"Thread id {thread_id!r} is malformed")
    for line in message.splitlines():
        stripped = line.strip()
        if stripped.startswith("Worktree:"):
            match = WORKTREE_LINE_RE.match(stripped)
            if not match:
                failures.append(f"Malformed Worktree trailer {stripped!r}")
            else:
                value = match.group(1)
                if value != "None (logical only)" and "/" not in value:
                    failures.append(f"Worktree trailer {value!r} must be '<repo>/<branch>' or 'None (logical only)'")
        elif stripped.startswith("Lease:"):
            if not LEASE_LINE_RE.match(stripped):
                failures.append(f"Malformed Lease trailer {stripped!r}; expected 'Lease: <leaseId>'")
    return failures


def validate_range(git_range: str, cwd: str | None = None) -> list[tuple[str, list[str]]]:
    output = subprocess.check_output(
        ["git", "log", "--format=%H%x00%B%x1e", git_range], cwd=cwd, text=True, stderr=subprocess.PIPE)
    results: list[tuple[str, list[str]]] = []
    for record in output.split("\x1e"):
        record = record.strip("\n")
        if not record.strip():
            continue
        sha, _, message = record.partition("\x00")
        results.append((sha.strip(), validate_message(message)))
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--message-file")
    parser.add_argument("--message")
    parser.add_argument("--git-range")
    parser.add_argument("--warn-only", action="store_true")
    args = parser.parse_args(argv)

    checks: list[tuple[str, list[str]]] = []
    if args.message_file:
        with open(args.message_file, "r", encoding="utf-8", errors="replace") as handle:
            checks.append((args.message_file, validate_message(handle.read())))
    if args.message is not None:
        checks.append(("<message>", validate_message(args.message)))
    if args.git_range:
        checks.extend(validate_range(args.git_range))
    if not checks:
        parser.error("supply --message-file, --message, or --git-range")

    failed = False
    for label, failures in checks:
        for failure in failures:
            failed = True
            prefix = "WARN" if args.warn_only else "FAIL"
            print(f"{prefix} provenance.thread-trailer: {label}: {failure}", file=sys.stderr)
    if failed and not args.warn_only:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
