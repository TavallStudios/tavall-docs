"""Shared lightweight helpers for Tavall git hook templates (warn-only, fail-open)."""
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import time

PROVIDERS = (
    "antigravity-cli", "claude-code", "codex", "devin", "gemini-cli", "human", "ci", "unknown",
)
UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,127}$")
TRAILER_RE = re.compile(r"^Thread:\s*(\S+)\s*$")
DEFAULT_SETTINGS = {"blocking": False, "leaseTtlMinutes": 60}


def iso_now(offset_seconds=0):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + offset_seconds))


def lease_dir():
    configured = os.environ.get("TAVALL_AI_LEASE_DIR")
    if configured:
        return configured
    root = os.environ.get("TAVALL_WORKSPACES_ROOT") or "/srv/dev-storage/workspaces"
    if not os.path.isdir(root):
        root = os.path.join(os.path.expanduser("~"), ".tavallai", "workspaces")
    return os.path.join(root, ".tavallai", "leases")


def load_settings():
    data = dict(DEFAULT_SETTINGS)
    try:
        with open(os.path.join(lease_dir(), "settings.json"), "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
        if isinstance(loaded, dict):
            data.update(loaded)
    except (OSError, ValueError):
        pass
    return data


def blocking_enabled():
    return bool(load_settings().get("blocking", False))


def read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def write_json_atomic(path, data):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    temp = os.path.join(directory, ".%s.tmp-%d-%d" % (os.path.basename(path), os.getpid(), time.time_ns()))
    payload = json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    try:
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(fd, payload.encode("utf-8"))
        finally:
            os.close(fd)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            try:
                os.unlink(temp)
            except OSError:
                pass


class FileLock:
    def __init__(self, path):
        self.path = path
        self.fd = None

    def __enter__(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.fd = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
        fcntl.flock(self.fd, fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        try:
            fcntl.flock(self.fd, fcntl.LOCK_UN)
        finally:
            os.close(self.fd)


def run_git(args, cwd=None):
    try:
        return subprocess.check_output(["git", *args], cwd=cwd or os.getcwd(),
                                       stderr=subprocess.DEVNULL, text=True).strip()
    except Exception:
        return ""


def git_info(path):
    current = os.path.abspath(path)
    if os.path.isfile(current):
        current = os.path.dirname(current)
    directory = current
    while True:
        dot_git = os.path.join(directory, ".git")
        if os.path.isdir(dot_git):
            gitdir, worktree, common = dot_git, directory, dot_git
            break
        if os.path.isfile(dot_git):
            worktree = directory
            try:
                with open(dot_git, "r", encoding="utf-8", errors="replace") as handle:
                    text = handle.read().strip()
            except OSError:
                text = ""
            target = text.split(":", 1)[1].strip() if text.startswith("gitdir:") else text
            gitdir = os.path.abspath(os.path.join(directory, target))
            parent = os.path.dirname(gitdir)
            common = os.path.dirname(parent) if os.path.basename(parent) == "worktrees" else gitdir
            break
        parent = os.path.dirname(directory)
        if parent == directory:
            return {"worktree": current, "branch": "", "headCommit": "", "repo": os.path.basename(current)}
        directory = parent
    branch = ""
    head_commit = ""
    try:
        with open(os.path.join(gitdir, "HEAD"), "r", encoding="utf-8", errors="replace") as handle:
            head = handle.read().strip()
    except OSError:
        head = ""
    if head.startswith("ref: "):
        ref = head[5:].strip()
        if ref.startswith("refs/heads/"):
            branch = ref[len("refs/heads/"):]
        for base in (common, gitdir):
            ref_file = os.path.join(base, ref)
            if os.path.isfile(ref_file):
                try:
                    with open(ref_file, "r", encoding="utf-8") as handle:
                        head_commit = handle.read().strip()
                except OSError:
                    pass
                break
    elif len(head) == 40:
        head_commit = head
    repo = os.path.basename(worktree)
    parts = worktree.split(os.sep)
    if ".worktrees" in parts:
        index = parts.index(".worktrees")
        if index + 1 < len(parts):
            repo = parts[index + 1]
    return {"worktree": worktree, "branch": branch, "headCommit": head_commit, "repo": repo}


def lease_path(lease):
    repo = lease.get("repo") or "unknown"
    safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in repo) or "unknown"
    return os.path.join(lease_dir(), safe, "%s.json" % lease["leaseId"])


def all_leases():
    root = lease_dir()
    leases = []
    try:
        entries = sorted(os.listdir(root))
    except OSError:
        return leases
    for name in entries:
        repo_dir = os.path.join(root, name)
        if name == "locks" or not os.path.isdir(repo_dir):
            continue
        try:
            files = sorted(os.listdir(repo_dir))
        except OSError:
            continue
        for filename in files:
            if filename.endswith(".json"):
                data = read_json(os.path.join(repo_dir, filename))
                if isinstance(data, dict):
                    leases.append(data)
    return leases


def resolve_thread(cwd):
    thread = os.environ.get("TAVALL_THREAD_ID")
    if thread:
        return thread, os.environ.get("TAVALL_PROVIDER") or "unknown"
    message = run_git(["log", "-1", "--format=%B"], cwd=cwd)
    provider, thread_id = extract_trailer(message)
    if thread_id:
        return thread_id, provider
    digest = hashlib.sha256(os.path.realpath(cwd).encode("utf-8")).hexdigest()[:12]
    return "unknown:" + digest, "unknown"


def extract_trailer(message):
    for line in reversed(message.splitlines()):
        match = TRAILER_RE.match(line.strip())
        if match:
            value = match.group(1)
            if ":" in value:
                provider, ident = value.split(":", 1)
                return provider, ident
    return None, None


def trailer_problem(message):
    for line in message.splitlines():
        stripped = line.strip()
        if stripped.startswith("Thread:"):
            match = TRAILER_RE.match(stripped)
            if not match:
                return "malformed 'Thread:' trailer; expected 'Thread: <provider>:<id>'"
            value = match.group(1)
            if ":" not in value:
                return "malformed 'Thread:' trailer; expected 'Thread: <provider>:<id>'"
            provider, ident = value.split(":", 1)
            if provider not in PROVIDERS:
                return "Thread provider %r is not in the canonical enum" % provider
            if provider in ("human", "ci", "unknown"):
                if not ID_RE.match(ident):
                    return "Thread id %r is malformed" % ident
            elif not (UUID_RE.match(ident) or ID_RE.match(ident)):
                return "Thread id %r is malformed" % ident
            return None
    return "missing required commit trailer 'Thread: <provider>:<id>'"


def is_exempt_subject(message):
    subject = (message.splitlines() or [""])[0]
    return subject.startswith("Merge ") or subject.startswith('Revert "')


def warn_or_fail(message, *, prefix="WARN provenance"):
    blocking = blocking_enabled()
    if blocking:
        print("%s: %s (blocking enabled)" % (prefix, message), file=sys.stderr)
        return 1
    print("%s (warn-only): %s" % (prefix, message), file=sys.stderr)
    return 0


def update_lease_and_run(cwd, files, thread=None, provider=None):
    """Record touched files for the current thread lease and active run; fail-open."""
    try:
        info = git_info(cwd)
        worktree = info["worktree"]
        if thread is None:
            thread, provider = resolve_thread(cwd)
        provider = provider or "unknown"
        now = iso_now()
        ttl = int(load_settings().get("leaseTtlMinutes", 60))
        with FileLock(os.path.join(lease_dir(), ".lock")):
            leases = all_leases()
            lease = None
            for item in leases:
                if (item.get("state") == "ACTIVE" and item.get("threadId") == thread
                        and str(item.get("worktreePath")) == worktree):
                    lease = dict(item)
                    break
            if lease is not None:
                existing = lease.get("files") if isinstance(lease.get("files"), list) else []
                lease["files"] = sorted(set(existing) | set(files))
                lease["branch"] = info["branch"]
                lease["heartbeatAt"] = now
                lease["expiresAt"] = iso_now(ttl * 60)
                lease["updatedAt"] = now
                write_json_atomic(lease_path(lease), lease)
        _update_active_run(cwd, worktree, info, files, thread, provider, now)
    except Exception:
        return


def _update_active_run(cwd, worktree, info, files, thread, provider, now):
    current = os.path.abspath(cwd)
    ai_root = None
    while True:
        candidate = os.path.join(current, ".tavallai", "tavallai.json")
        if os.path.isfile(candidate):
            ai_root = os.path.join(current, ".tavallai")
            break
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    if ai_root is None:
        return
    manifest = read_json(os.path.join(ai_root, "tavallai.json"))
    if not isinstance(manifest, dict) or manifest.get("schemaVersion") != 1 or manifest.get("directoryType") != "PROVENANCE":
        return
    lock = os.path.join(lease_dir(), "locks", "repo-%s.lock" % hashlib.sha256(ai_root.encode("utf-8")).hexdigest()[:16])
    with FileLock(lock):
        active_path = os.path.join(ai_root, "runs", "active.json")
        doc = read_json(active_path)
        if not isinstance(doc, dict) or not isinstance(doc.get("activeRun"), dict):
            return
        run = doc["activeRun"]
        if run.get("threadId") != thread:
            return
        existing = run.get("files") if isinstance(run.get("files"), list) else []
        run["files"] = sorted(set(existing) | set(files))
        run["heartbeatAt"] = now
        run["expiresAt"] = iso_now(int(load_settings().get("runTtlMinutes", 1440)) * 60)
        if info["branch"]:
            run["branch"] = info["branch"]
            git = dict(run.get("git")) if isinstance(run.get("git"), dict) else {}
            git["branch"] = info["branch"]
            if info["headCommit"]:
                git["headCommit"] = info["headCommit"]
            run["git"] = git
        doc["activeRun"] = run
        write_json_atomic(active_path, doc)


def lease_owner_warnings(cwd, files=None, thread=None):
    info = git_info(cwd)
    worktree = info["worktree"]
    branch = info["branch"]
    if thread is None:
        thread, _ = resolve_thread(cwd)
    now = iso_now()
    warnings = []
    for lease in all_leases():
        if lease.get("state") != "ACTIVE" or lease.get("threadId") == thread:
            continue
        if str(lease.get("expiresAt", "")) <= now:
            continue
        if lease.get("repo") != info["repo"]:
            continue
        shared = set(files or []) & set(lease.get("files", []) if isinstance(lease.get("files"), list) else [])
        if (str(lease.get("worktreePath")) == worktree
                or (bool(branch) and lease.get("branch") == branch) or shared):
            warnings.append(
                "worktree %s is leased by thread %s (%s) since %s, heartbeat %s, expires %s" % (
                    worktree, lease.get("threadId"), lease.get("provider"),
                    lease.get("acquiredAt"), lease.get("heartbeatAt"), lease.get("expiresAt")))
    return warnings
