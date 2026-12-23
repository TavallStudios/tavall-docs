"""Universal third-party clean-room, license/terms, SSOT and wrapper enforcement rules."""
from __future__ import annotations

import json
import re
from pathlib import Path

from tavall_lint.ast_helpers import RepoSnapshot

RAW_SUBPROCESS_PATTERNS = (
    re.compile(r"\bsubprocess\.(?:run|Popen|check_output|check_call|call)\s*\("),
    re.compile(r"\bos\.(?:system|popen|execv|execve|execvp|spawnv|spawnvp)\s*\("),
    re.compile(r"\bnew\s+ProcessBuilder\s*\("),
    re.compile(r"\bRuntime\.getRuntime\(\)\.exec\s*\("),
    re.compile(r"\bchild_process\.(?:exec|execFile|spawn|execSync|spawnSync)\s*\("),
)
VENDOR_IMPORT_PATTERNS = (
    re.compile(r"^\s*import\s+(?:com\.microsoft\.playwright|org\.bytedeco\.opencv|org\.opencv|org\.kohsuke\.github|net\.bramp\.ffmpeg|com\.stripe\.|com\.paypal\.|software\.amazon\.awssdk)\b"),
    re.compile(r"^\s*(?:from|import)\s+(?:playwright|cv2|ffmpeg|stripe|boto3|botocore|pygithub|PyGithub|openai|anthropic)\b"),
    re.compile(r"""require\s*\(\s*["'](?:playwright|puppeteer|@aws-sdk/|stripe|@octokit/|openai|@anthropic-ai/)"""),
    re.compile(r"""^\s*import\s+.*from\s+["'](?:playwright|puppeteer|@aws-sdk/|stripe|@octokit/|openai|@anthropic-ai/)"""),
)
NON_CLEANROOM_PATTERNS = (
    re.compile(r"--allow-local-runner\b"),
    re.compile(r"--local-test\b"),
)
SOURCE_SUFFIXES = {".java", ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".sh"}
SKIP_DIRS = {".git", "node_modules", "build", "dist", ".gradle", ".venv", "venv", "__pycache__", ".worktrees", "archive", "docs", "evidence"}
PERMISSIVE = {"mit", "apache-2.0", "bsd-2-clause", "bsd-3-clause", "isc", "psf-2.0", "zlib", "unlicense", "cc0-1.0", "boost-1.0", "python-2.0", "artistic-2.0", "postgresql"}
WEAK = {"mpl-2.0", "lgpl-2.1-only", "lgpl-2.1-or-later", "lgpl-3.0-only", "lgpl-3.0-or-later", "epl-2.0", "epl-1.0", "cddl-1.0", "cddl-1.1", "gpl-2.0-only with classpath-exception-2.0", "gpl-2.0-only-with-classpath-exception-2.0", "gpl-2.0-or-later with classpath-exception-2.0", "gpl-2.0-or-later-with-classpath-exception-2.0"}
STRONG = {"gpl-2.0-only", "gpl-2.0-or-later", "gpl-3.0-only", "gpl-3.0-or-later", "agpl-3.0-only", "agpl-3.0-or-later"}
RESTRICTIVE = {"busl-1.1", "elastic-2.0", "sspl-1.0", "commons-clause", "polyform-noncommercial-1.0.0", "remotion-license", "server-side-public-license", "rsalv2", "source-available"}
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _ssot(snap: RepoSnapshot) -> tuple[Path, dict | None, list[str]]:
    path = snap.root / "thirdparty" / "ssot.json"
    if not path.is_file():
        return path, None, []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return path, None, [f"thirdparty/ssot.json: invalid SSOT JSON: {exc}"]
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        return path, None, ["thirdparty/ssot.json: SSOT must contain an entries list"]
    return path, data, []


def _is_wrapper_path(relative: str) -> bool:
    low = relative.casefold()
    if any(part in low for part in ("/wrappers/", "tavall_lint/wrappers/", "scripts/ci/", "tavall_security/cleanroom.py", "tavall_security/enforcement.py")):
        return True
    parts = Path(relative).parts
    return bool(parts and parts[0].startswith("tavall-"))


def _is_test_or_fixture(relative: str) -> bool:
    low = relative.casefold()
    parts = Path(relative).parts
    return "/tests/" in f"/{low}" or "/test/" in f"/{low}" or any(part in {"fixtures", "testdata", "__tests__"} for part in parts) or Path(relative).name.startswith("test_") or Path(relative).name.endswith(("Test.java", ".test.js", ".test.mjs", ".test.ts"))


def _license_class(spdx: str | None) -> str:
    if not spdx:
        return "unknown"
    normalized = " ".join(str(spdx).strip().casefold().split())
    if normalized in PERMISSIVE:
        return "permissive"
    if normalized in WEAK:
        return "weak-copyleft"
    if normalized in STRONG:
        return "strong-copyleft"
    if normalized in RESTRICTIVE:
        return "restrictive"
    return "unknown"


def check_thirdparty_cleanroom_attestation(snap: RepoSnapshot) -> tuple[str, list[str]]:
    path, data, errors = _ssot(snap)
    if data is None:
        return ("NOT_APPLICABLE", ["No thirdparty/ssot.json in repository"]) if not errors else ("FINDINGS", errors)
    findings = list(errors)
    for entry in data["entries"]:
        if not isinstance(entry, dict):
            findings.append("thirdparty/ssot.json: entry must be an object")
            continue
        label = entry.get("id") or entry.get("name") or "<entry>"
        verification = entry.get("verification") if isinstance(entry.get("verification"), dict) else {}
        if verification.get("status") != "ALLOW":
            findings.append(f"thirdparty/ssot.json: {label} cleanroom verification status is {verification.get('status')!r}, not ALLOW")
            continue
        cleanroom = verification.get("cleanroom") if isinstance(verification.get("cleanroom"), dict) else {}
        if not isinstance(cleanroom.get("verdictSha256"), str) or not SHA256_RE.fullmatch(cleanroom["verdictSha256"]):
            findings.append(f"thirdparty/ssot.json: {label} ALLOW requires cleanroom.verdictSha256")
        if not cleanroom.get("attestation") or not cleanroom.get("policyHash"):
            findings.append(f"thirdparty/ssot.json: {label} ALLOW requires cleanroom attestation and policyHash")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_thirdparty_license_terms(snap: RepoSnapshot) -> tuple[str, list[str]]:
    path, data, errors = _ssot(snap)
    if data is None:
        return ("NOT_APPLICABLE", ["No thirdparty/ssot.json in repository"]) if not errors else ("FINDINGS", errors)
    findings = list(errors)
    for entry in data["entries"]:
        if not isinstance(entry, dict):
            continue
        label = entry.get("id") or entry.get("name") or "<entry>"
        lic = entry.get("license") if isinstance(entry.get("license"), dict) else {}
        classification = lic.get("classification")
        computed = _license_class(lic.get("spdx"))
        if classification not in {"permissive", "weak-copyleft", "strong-copyleft", "restrictive", "unknown"}:
            findings.append(f"thirdparty/ssot.json: {label} invalid license classification {classification!r}")
        elif computed == "unknown":
            findings.append(f"thirdparty/ssot.json: {label} license {lic.get('spdx')!r} is not in the approved SPDX policy catalog")
        elif classification != computed and not (classification == "restrictive" and computed == "strong-copyleft"):
            findings.append(f"thirdparty/ssot.json: {label} license classification {classification!r} disagrees with SPDX {lic.get('spdx')!r}")
        effective = computed if computed != "unknown" else classification
        containment = entry.get("containment") if isinstance(entry.get("containment"), dict) else {}
        if effective == "permissive":
            if lic.get("modificationAllowed") is not True:
                findings.append(f"thirdparty/ssot.json: {label} permissive license must allow modification/hardening/forking")
            if lic.get("noticeRequired") and not (lic.get("noticeFiles") or lic.get("attribution") or lic.get("noticesHandled")):
                findings.append(f"thirdparty/ssot.json: {label} permissive notice obligations are not recorded")
        elif effective == "weak-copyleft":
            if containment.get("boundary") not in {"clean-process", "process", "dynamic-link", "clean-ipc", "separate-process"}:
                findings.append(f"thirdparty/ssot.json: {label} weak-copyleft dependency requires a clean process/dynamic boundary")
            if not (containment.get("patchStack") or containment.get("patchProvenance")):
                findings.append(f"thirdparty/ssot.json: {label} weak-copyleft dependency requires clean patch provenance")
        elif effective in {"strong-copyleft", "restrictive"}:
            resolved = lic.get("termsConflictResolved") is True
            isolated = containment.get("isolated") is True and containment.get("boundary") in {"clean-process", "process", "dynamic-link", "clean-ipc", "separate-process"}
            if not (resolved or isolated or containment.get("replacement")):
                findings.append(f"thirdparty/ssot.json: {label} {effective} license/terms conflict must be isolated within terms, resolved or replaced")
        else:
            findings.append(f"thirdparty/ssot.json: {label} unknown license classification fails closed")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def _scan_source(snap: RepoSnapshot, patterns: tuple[re.Pattern[str], ...], label: str) -> tuple[str, list[str]]:
    path, data, errors = _ssot(snap)
    if data is None:
        return ("NOT_APPLICABLE", ["No thirdparty/ssot.json in repository"]) if not errors else ("FINDINGS", errors)
    findings: list[str] = []
    for relative in snap.files():
        if relative.suffix not in SOURCE_SUFFIXES:
            continue
        posix = relative.as_posix()
        if set(relative.parts) & SKIP_DIRS or _is_wrapper_path(posix) or _is_test_or_fixture(posix):
            continue
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            stripped = line.lstrip()
            if stripped.startswith(("//", "#", "*")):
                continue
            if any(pattern.search(line) for pattern in patterns):
                findings.append(f"{pf.posix}:{lineno}: {label}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_thirdparty_no_raw_subprocess_outside_wrapper(snap: RepoSnapshot) -> tuple[str, list[str]]:
    return _scan_source(snap, RAW_SUBPROCESS_PATTERNS, "raw third-party subprocess invocation outside an approved tavall-* wrapper")


def check_thirdparty_no_vendor_imports_outside_wrapper(snap: RepoSnapshot) -> tuple[str, list[str]]:
    return _scan_source(snap, VENDOR_IMPORT_PATTERNS, "third-party SDK/native import outside its owning tavall-<tool> wrapper")


def check_thirdparty_no_non_cleanroom_artifacts(snap: RepoSnapshot) -> tuple[str, list[str]]:
    return _scan_source(snap, NON_CLEANROOM_PATTERNS, "non-cleanroom local-test/runner flag used outside tests")


def check_thirdparty_ssot_coverage(snap: RepoSnapshot) -> tuple[str, list[str]]:
    manifests = [p for p in snap.files() if p.name in {"package.json", "pyproject.toml", "build.gradle", "build.gradle.kts", "pom.xml"} or (p.name.startswith("requirements") and p.name.endswith(".txt"))]
    if not manifests:
        return "NOT_APPLICABLE", ["No third-party dependency manifests in repository"]
    path = snap.root / "thirdparty" / "ssot.json"
    if not path.is_file():
        return "FINDINGS", [f"{manifests[0].as_posix()}: repository has dependency manifests but no canonical thirdparty/ssot.json"]
    _path, data, errors = _ssot(snap)
    if data is None:
        return "FINDINGS", errors
    names = {str(entry.get("name", "")).casefold() for entry in data["entries"] if isinstance(entry, dict)}
    findings: list[str] = []
    for relative in manifests:
        if relative.name == "package.json":
            try:
                pkg = json.loads((snap.root / relative).read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            for section in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"):
                deps = pkg.get(section) if isinstance(pkg, dict) else None
                if not isinstance(deps, dict):
                    continue
                for name in deps:
                    if isinstance(name, str) and not name.startswith("tavall-") and name.casefold() not in names:
                        findings.append(f"{relative.as_posix()}: dependency {name} is not in the canonical third-party SSOT")
        elif relative.name == "pyproject.toml":
            try:
                import tomllib
                data_toml = tomllib.loads((snap.root / relative).read_text(encoding="utf-8"))
            except Exception:
                continue
            specs = []
            project = data_toml.get("project") if isinstance(data_toml, dict) else None
            if isinstance(project, dict) and isinstance(project.get("dependencies"), list):
                specs.extend(project["dependencies"])
            optional = project.get("optional-dependencies") if isinstance(project, dict) else None
            if isinstance(optional, dict):
                for values in optional.values():
                    if isinstance(values, list):
                        specs.extend(values)
            for spec in specs:
                if not isinstance(spec, str):
                    continue
                match = re.match(r"^([A-Za-z0-9_.-]+)", spec.strip())
                if not match:
                    continue
                name = match.group(1)
                if name.casefold() not in {"tavall-security", "tavall-cleanroom"} and not name.startswith("tavall-") and name.casefold() not in names:
                    findings.append(f"{relative.as_posix()}: dependency {name} is not in the canonical third-party SSOT")
    return ("FINDINGS", findings) if findings else ("PASS", [])


THIRDPARTY_ENGINES = {
    "thirdparty-cleanroom-attestation": check_thirdparty_cleanroom_attestation,
    "thirdparty-license-terms": check_thirdparty_license_terms,
    "thirdparty-no-raw-subprocess": check_thirdparty_no_raw_subprocess_outside_wrapper,
    "thirdparty-no-vendor-imports": check_thirdparty_no_vendor_imports_outside_wrapper,
    "thirdparty-no-non-cleanroom-artifacts": check_thirdparty_no_non_cleanroom_artifacts,
    "thirdparty-ssot-coverage": check_thirdparty_ssot_coverage,
}
