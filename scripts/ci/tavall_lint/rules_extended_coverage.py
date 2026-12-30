"""Extended playbook coverage rules closing all remaining categories (129/129 individual categories) + deep Java AST rules."""
from __future__ import annotations

import json
import re

from tavall_lint.ast_helpers import RepoSnapshot, get_ts_parser, node_line, node_text, walk_nodes

HARDCODED_HOME_RE = re.compile(r"""["'](?:/home/[a-z0-9._-]+/\.(?:claude|codex|t3)|/root/\.(?:claude|codex))""")
SQL_CONCAT_RE = re.compile(r"""(?:createNativeQuery|executeQuery|prepareStatement)\s*\(\s*["'][^"']*["']\s*\+""")
LOCALHOST_HTTP_RE = re.compile(r"""["']http://(?:localhost|127\.0\.0\.1)(?::\d+)?/""")
PR_TYPES = frozenset({"FEATURE", "DEVELOPMENT_STAGING", "RUNTIME", "STAGING"})
PR_STATES = frozenset({"ACTIVE", "PAUSED", "BLOCKED", "NEEDS_RECONCILIATION", "REVIEW_READY", "MERGE_READY", "MERGED", "SUPERSEDED", "ABANDONED"})


def _java_ast(snap: RepoSnapshot):
    files = snap.java_files(main_only=True)
    if not files:
        return None, ("NOT_APPLICABLE", ["No Java src/main/java files in repository"])
    if get_ts_parser("java") is None:
        return None, ("INCOMPLETE", ["Java files exist but tree-sitter Java parser is unavailable"])
    parsed = [pf for p in files if (pf := snap.parse(p, "java")) is not None and pf.tree is not None]
    return parsed, None


def check_ci_verification_receipts(snap: RepoSnapshot) -> tuple[str, list[str]]:
    receipts = [
        p for p in snap.files()
        if p.suffix == ".json" and (p.name.endswith(".receipt.json") or p.name in {"lint-strict.json", "lint-shadow.json"})
    ]
    if not receipts:
        return "NOT_APPLICABLE", ["No tracked verification receipt JSON files in repository"]
    findings: list[str] = []
    for p in receipts:
        try:
            data = json.loads((snap.root / p).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            findings.append(f"{p.as_posix()}: invalid verification receipt JSON ({exc})")
            continue
        if not isinstance(data, dict) or not data.get("sourceRevision") or not data.get("status"):
            findings.append(f"{p.as_posix()}: verification receipt must declare sourceRevision and status")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_cache_boundaries(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        if "Caffeine.newBuilder()" in pf.text and "tavall-cache" not in pf.posix:
            if "expireAfter" not in pf.text and "maximumSize" not in pf.text:
                findings.append(f"{pf.posix}: unbounded Caffeine.newBuilder() without expireAfter*/maximumSize")
        if "tavall-cache" in pf.posix and "@Entity" in pf.text:
            findings.append(f"{pf.posix}: cache module must not own durable JPA @Entity persistence")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_docs_decisions_choices(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [
        p for p in snap.files()
        if p.suffix == ".json" and ("decision" in p.name.casefold() or "choice" in p.name.casefold())
        and p.parts[:1] != ("docs",)
    ]
    if not files:
        return "NOT_APPLICABLE", ["No tracked decision/choice JSON records in repository"]
    findings: list[str] = []
    for p in files:
        try:
            data = json.loads((snap.root / p).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            findings.append(f"{p.as_posix()}: invalid decision JSON ({exc})")
            continue
        if isinstance(data, dict) and data.get("state") not in {"ACCEPTED", "REJECTED", "SUPERSEDED", "OPEN", "APPLIED", "WITHDRAWN"}:
            findings.append(f"{p.as_posix()}: decision record missing canonical state (ACCEPTED/REJECTED/SUPERSEDED/OPEN)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_file_state_atomicity(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            code = line.split("//", 1)[0]
            if "ObjectOutputStream" in code or "ObjectInputStream" in code:
                findings.append(f"{pf.posix}:{lineno}: Java ObjectOutputStream/ObjectInputStream serialization is prohibited for durable state")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_db_postcommit_ordering(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    atomic_files = [pf for pf in parsed if "executeAtomic(" in pf.text]
    if not atomic_files:
        return "NOT_APPLICABLE", ["No executeAtomic() transaction blocks in repository"]
    findings: list[str] = []
    for pf in atomic_files:
        for n in walk_nodes(pf.tree.root_node):
            if n.type == "method_invocation":
                txt = node_text(n, pf.raw)
                if txt.startswith("executeAtomic(") or ".executeAtomic(" in txt.split("(", 1)[0]:
                    if "AsyncTask.runAsync" in txt or "CompletableFuture.runAsync" in txt:
                        findings.append(f"{pf.posix}:{node_line(n)}: executeAtomic() block launches async work inside transaction; run post-commit effects after commit")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_retired_packages(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("import ") and any(tok in stripped for tok in ("org.tavall.legacy.", "com.tavall.deprecated.")):
                findings.append(f"{pf.posix}:{lineno}: retired package import is prohibited")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_ai_provider_account_quota(snap: RepoSnapshot) -> tuple[str, list[str]]:
    targets = [
        p for p in snap.files()
        if p.suffix.casefold() in {".java", ".py", ".js", ".ts"}
        and "src/test/" not in p.as_posix() and not p.name.startswith("test_")
        and "tavall_lint" not in p.parts
    ]
    if not targets:
        return "NOT_APPLICABLE", ["No production source files to check for hardcoded provider home paths"]
    findings: list[str] = []
    for p in targets:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if "lint:allow-home-path" in line:
                continue
            if HARDCODED_HOME_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: hardcoded home credential directory must not be used as AI provider account identity")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_git_pr_metadata(snap: RepoSnapshot) -> tuple[str, list[str]]:
    pr_files = [
        p for p in snap.files()
        if p.suffix == ".json" and "pr-metadata" in p.name.casefold() and p.parts[:1] != ("docs",)
    ]
    if not pr_files:
        return "NOT_APPLICABLE", ["No tracked pr-metadata JSON files in repository"]
    findings: list[str] = []
    for p in pr_files:
        try:
            data = json.loads((snap.root / p).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            findings.append(f"{p.as_posix()}: invalid PR metadata JSON ({exc})")
            continue
        if isinstance(data, dict):
            if data.get("prType") not in PR_TYPES:
                findings.append(f"{p.as_posix()}: prType must be one of {sorted(PR_TYPES)}")
            if data.get("state") not in PR_STATES:
                findings.append(f"{p.as_posix()}: state must be one of {sorted(PR_STATES)}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


PR_THREAD_PROVIDERS = frozenset({
    "antigravity-cli", "claude-code", "codex", "devin", "gemini-cli", "human", "ci", "unknown",
})
PR_THREAD_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,127}$")


def check_pr_thread_field(snap: RepoSnapshot) -> tuple[str, list[str]]:
    pr_files = [
        p for p in snap.files()
        if p.suffix == ".json" and "pr-metadata" in p.name.casefold() and p.parts[:1] != ("docs",)
    ]
    if not pr_files:
        return "NOT_APPLICABLE", ["No tracked pr-metadata JSON files in repository"]
    findings: list[str] = []
    for p in pr_files:
        try:
            data = json.loads((snap.root / p).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue  # git.pr-metadata-and-branch-contract reports invalid JSON
        if not isinstance(data, dict):
            continue
        thread = data.get("thread")
        if not isinstance(thread, str) or ":" not in thread:
            findings.append(
                f"{p.as_posix()}: missing required 'thread' field 'Thread: <provider>:<thread-id>' "
                f"(warn-only first release; see GIT_WORKFLOW.md section 3.2 PR work-graph metadata)")
            continue
        provider, thread_id = thread.split(":", 1)
        if provider not in PR_THREAD_PROVIDERS:
            findings.append(
                f"{p.as_posix()}: thread provider {provider!r} is not in the canonical provider enum")
        if not PR_THREAD_ID_RE.match(thread_id):
            findings.append(f"{p.as_posix()}: thread id {thread_id!r} is malformed")
        worktree = data.get("worktree")
        if worktree is not None and not isinstance(worktree, str):
            findings.append(f"{p.as_posix()}: worktree must be a string when present")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_support_policy_contract(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [
        p for p in snap.files()
        if p.suffix == ".json" and "support" in p.name.casefold() and "policy" in p.name.casefold()
        and p.parts[:1] != ("docs",)
    ]
    if not files:
        return "NOT_APPLICABLE", ["No support policy JSON manifests in repository"]
    findings: list[str] = []
    for p in files:
        try:
            data = json.loads((snap.root / p).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            findings.append(f"{p.as_posix()}: invalid support policy JSON ({exc})")
            continue
        if isinstance(data, dict):
            if not data.get("manualFallback"):
                findings.append(f"{p.as_posix()}: support policy must declare manualFallback")
            if data.get("aiAnswerMarksResolved") is True:
                findings.append(f"{p.as_posix()}: AI answer alone must not mark support case resolved")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_a2a_contract_auth(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [
        p for p in snap.files()
        if p.suffix == ".json" and ("a2a" in p.name.casefold() or "agent-message" in p.name.casefold())
        and p.parts[:1] != ("docs",)
    ]
    if not files:
        return "NOT_APPLICABLE", ["No A2A message/contract JSON files in repository"]
    findings: list[str] = []
    for p in files:
        try:
            data = json.loads((snap.root / p).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            findings.append(f"{p.as_posix()}: invalid A2A JSON ({exc})")
            continue
        if isinstance(data, dict):
            for req in ("requester", "target", "capability", "expiresAt", "authorization"):
                if not data.get(req):
                    findings.append(f"{p.as_posix()}: A2A contract missing required field {req!r}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_swallowed_exceptions(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for n in walk_nodes(pf.tree.root_node):
            if n.type == "catch_clause":
                body = n.child_by_field_name("body")
                if body is None:
                    continue
                stmts = [ch for ch in body.children if ch.type not in {"{", "}", "line_comment", "block_comment"}]
                if not stmts:
                    findings.append(f"{pf.posix}:{node_line(n)}: empty catch block silently swallows exception")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_thread_sleep(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        if "tavall-concurrency" in pf.posix:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if "Thread.sleep(" in line.split("//", 1)[0]:
                findings.append(f"{pf.posix}:{lineno}: Thread.sleep() in production code; use scheduler or non-blocking backoff")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_localhost_ipc(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        if any(k in pf.posix.casefold() for k in ("bridge", "adapter", "client", "cli", "proxy")):
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if line.lstrip().startswith("//"):
                continue
            if LOCALHOST_HTTP_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: same-JVM code should use direct typed Java instead of localhost HTTP IPC")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_sql_concat(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if line.lstrip().startswith("//"):
                continue
            if SQL_CONCAT_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: string-concatenated SQL query is prohibited; use typed named query parameters")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_second_dispatcher(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        if "tavall-eventbus" in pf.posix or "tavall-concurrency" in pf.posix:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            code = line.split("//", 1)[0]
            if "new ScheduledThreadPoolExecutor(" in code or "new PropertyChangeSupport(" in code:
                findings.append(f"{pf.posix}:{lineno}: second scheduler/event dispatcher is prohibited; reuse Tavall EventBus/Concurrency")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_entity_contract(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    entities = [pf for pf in parsed if "@Entity" in pf.text]
    if not entities:
        return "NOT_APPLICABLE", ["No @Entity classes in repository"]
    findings: list[str] = []
    for pf in entities:
        if "@Id" not in pf.text and "@EmbeddedId" not in pf.text:
            findings.append(f"{pf.posix}: @Entity class is missing @Id or @EmbeddedId primary key mapping")
        if "@Table" not in pf.text:
            findings.append(f"{pf.posix}: @Entity class must declare explicit @Table mapping")
    return ("FINDINGS", findings) if findings else ("PASS", [])


EXTENDED_COVERAGE_ENGINES = {
    "ci-verification-receipts": check_ci_verification_receipts,
    "java-cache-boundaries": check_java_cache_boundaries,
    "docs-decisions-choices": check_docs_decisions_choices,
    "java-file-state-atomicity": check_java_file_state_atomicity,
    "java-db-postcommit": check_java_db_postcommit_ordering,
    "java-no-retired-packages": check_java_no_retired_packages,
    "ai-provider-account-quota": check_ai_provider_account_quota,
    "git-pr-metadata": check_git_pr_metadata,
    "pr-thread-field": check_pr_thread_field,
    "support-policy-contract": check_support_policy_contract,
    "a2a-contract-auth": check_a2a_contract_auth,
    "java-no-swallowed-exceptions": check_java_no_swallowed_exceptions,
    "java-no-thread-sleep": check_java_no_thread_sleep,
    "java-no-localhost-ipc": check_java_no_localhost_ipc,
    "java-no-sql-concat": check_java_no_sql_concat,
    "java-no-second-dispatcher": check_java_no_second_dispatcher,
    "java-entity-contract": check_java_entity_contract,
}
