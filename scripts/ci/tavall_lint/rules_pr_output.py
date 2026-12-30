"""PR output schema and inline-photo visual verification engines (owner direction 2026-12-13).

- pr.output-schema-by-type: the PR body declares `PR-Output-Type: <type>` and carries that type's
  required `##` sections and `- key: value` evidence keys (GIT_WORKFLOW.md section 4.3.2).
- pr.inline-photo-visual-verification: a UI PR embeds desktop and mobile screenshots inline and
  records `layout-geometry: overflow=0 overlap=0` plus a `vision-inspection: PASS` line naming
  every embedded photo (GIT_WORKFLOW.md section 4.3.3).

The engines take a pull-request context: the body (plus evidence comments when available) and the
changed paths. Under lint_shadow the context comes from `TAVALL_PR_BODY_FILE` (+ optional
`TAVALL_PR_FILES_FILE`) or a GitHub `pull_request` event at `GITHUB_EVENT_PATH`; without one the
rules are NOT_APPLICABLE. `scripts/ci/check_pr_output.py` runs them against a live PR.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import PurePosixPath
import re
import subprocess

from tavall_lint.ast_helpers import RepoSnapshot

# --- schema ----------------------------------------------------------------------------------

PR_OUTPUT_SCHEMAS: dict[str, dict[str, tuple[str, ...]]] = {
    "ui-frontend": {
        "sections": ("Summary", "Changes", "Tests", "Visual verification"),
        "keys": ("tested-head", "preview-url", "layout-geometry", "vision-inspection"),
    },
    "backend-service": {
        "sections": ("Summary", "Changes", "Tests"),
        "keys": ("tested-head", "test-command", "test-result", "regression-baseline"),
    },
    "infrastructure-deploy": {
        "sections": ("Summary", "Changes", "Deployment", "Rollback"),
        "keys": ("tested-head", "target-environment", "health-check", "rollback-plan"),
    },
    "docs-rules": {
        "sections": ("Summary", "Changes", "Validation"),
        "keys": ("tested-head", "validation-command", "validation-result"),
    },
    "carrier-promotion": {
        "sections": ("Summary", "Carried PRs", "Integration"),
        "keys": ("tested-head", "carried-prs", "source-tree", "integration-result"),
    },
}

TYPE_LINE = re.compile(r"(?im)^\s*(?:<!--\s*)?PR-Output-Type:\s*`?([a-z-]+)`?\s*(?:-->)?\s*$")
HEADING = re.compile(r"(?m)^\s{0,3}#{2,3}\s+(.+?)\s*#*\s*$")
KEY_LINE = re.compile(r"(?im)^\s*[-*]\s+`?([a-z][a-z0-9-]*)`?\s*:\s*(.*?)\s*$")
PLACEHOLDER = re.compile(r"(?i)^(?:|todo|tbd|n/?a|none|pending|-+|\.\.\.|<[^>]*>|\[[^\]]*\])$")
SHA40 = re.compile(r"\b[0-9a-f]{40}\b")
MEDIA_EXEMPT = re.compile(r"(?im)^\s*media-exempt:\s*(\S.*?)\s*$")

# --- UI-path classification (extends tavall-ai pr-media-lint, TavallStudios/tavall-ai#268) ----

WEB_ASSET_SUFFIXES = frozenset({
    ".html", ".htm", ".css", ".scss", ".sass", ".less",
    ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".svelte", ".astro",
})
FRONTEND_SEGMENTS = frozenset({"frontend", "webapp", "web-ui", "ui", "static", "templates", "template"})


def is_ui_path(path: str) -> bool:
    """True for a user-facing path: markup/style files anywhere, scripts under src/main or a frontend segment, page classes, templates."""
    parts = [p.lower() for p in PurePosixPath(path.replace("\\", "/")).parts]
    if not parts or "test" in parts or "tests" in parts:
        return False
    name = parts[-1]
    suffix = PurePosixPath(name).suffix
    segments = set(parts[:-1])
    if suffix in WEB_ASSET_SUFFIXES:
        markup = suffix in {".html", ".htm", ".css", ".scss", ".sass", ".less", ".vue", ".svelte", ".astro", ".tsx", ".jsx"}
        return markup or bool(segments & FRONTEND_SEGMENTS) or {"src", "main"} <= segments
    if suffix in {".java", ".kt"}:
        return "page" in name.removesuffix(suffix) or bool(segments & {"templates", "template"})
    return False


# --- body parsing ----------------------------------------------------------------------------

@dataclass(frozen=True)
class Photo:
    alt: str
    url: str

    @property
    def name(self) -> str:
        return PurePosixPath(self.url.split("?", 1)[0].split("#", 1)[0]).name

    @property
    def label(self) -> str:
        return f"{self.alt} {self.url}".casefold()


MD_IMAGE = re.compile(r"!\[([^\]]*)\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
HTML_IMG = re.compile(r"<img\b[^>]*?\bsrc\s*=\s*[\"']([^\"']+)[\"'][^>]*>", re.I)
HTML_ALT = re.compile(r"\balt\s*=\s*[\"']([^\"']*)[\"']", re.I)
MD_LINK_IMAGE = re.compile(r"(?<!!)\[([^\]]*)\]\(\s*<?([^)\s>]+\.(?:png|jpe?g|webp|gif))(?:\?[^)\s>]*)?>?\s*\)", re.I)
LOCAL_SRC = re.compile(r"^(?:file:|/home/|/tmp/|/srv/|/Users/|[A-Za-z]:\\|~/|\./|\.\./)")
IMAGE_EXT = re.compile(r"(?i)\.(png|jpe?g|webp|gif)(?:$|[?#])")
DESKTOP = re.compile(r"(?i)desktop|\b(1[2-9]\d\d|[2-3]\d{3})\s*[x×]\s*\d{3,4}\b")
MOBILE = re.compile(r"(?i)mobile|phone|\b([2-4]\d\d)\s*[x×]\s*\d{3,4}\b")
GEOMETRY = re.compile(r"(?i)overflow\s*=\s*(\d+)\D+overlap\s*=\s*(\d+)")
VERDICT = re.compile(r"(?i)^\s*\**\s*(PASS|FAIL)\b")


def strip_code(text: str) -> str:
    """Drop fenced code blocks and HTML comments (except the type line) so examples never count as evidence."""
    text = re.sub(r"(?ms)^\s*```.*?^\s*```[ \t]*$", "", text)
    return re.sub(r"(?s)<!--(?!\s*PR-Output-Type:).*?-->", "", text)


def declared_type(body: str) -> str | None:
    match = TYPE_LINE.search(body)
    return match.group(1).casefold() if match else None


def sections(body: str) -> set[str]:
    return {re.sub(r"\s+", " ", h).strip().casefold() for h in HEADING.findall(body)}


def evidence_keys(body: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for key, value in KEY_LINE.findall(body):
        out.setdefault(key.casefold(), value.strip())
    return out


def inline_photos(text: str) -> list[Photo]:
    photos = [Photo(alt, url) for alt, url in MD_IMAGE.findall(text)]
    for match in HTML_IMG.finditer(text):
        alt = HTML_ALT.search(match.group(0))
        photos.append(Photo(alt.group(1) if alt else "", match.group(1)))
    return [p for p in photos if IMAGE_EXT.search(p.url) or "user-attachments" in p.url or "raw=true" in p.url]


# --- pr.output-schema-by-type ----------------------------------------------------------------

def output_schema_problems(body: str, changed: list[str] | None = None) -> list[str]:
    """Findings for one PR body against its declared output type (and ui-frontend when UI paths change)."""
    text = strip_code(body)
    kind = declared_type(text)
    if kind is None:
        return [f"PR body has no `PR-Output-Type: <type>` line; declare one of {', '.join(PR_OUTPUT_SCHEMAS)}"]
    if kind not in PR_OUTPUT_SCHEMAS:
        return [f"unknown PR output type `{kind}`; use one of {', '.join(PR_OUTPUT_SCHEMAS)}"]
    kinds = [kind]
    ui = sorted(p for p in (changed or []) if is_ui_path(p))
    if ui and kind != "ui-frontend" and not MEDIA_EXEMPT.search(text):
        kinds.append("ui-frontend")
    have_sections, keys = sections(text), evidence_keys(text)
    findings: list[str] = []
    for each in kinds:
        schema = PR_OUTPUT_SCHEMAS[each]
        why = "" if each == kind else f" (diff touches UI paths: {', '.join(ui[:3])})"
        for section in schema["sections"]:
            if section.casefold() not in have_sections:
                findings.append(f"{each}: missing `## {section}` section{why}")
        for key in schema["keys"]:
            value = keys.get(key)
            if value is None:
                findings.append(f"{each}: missing evidence key `- {key}: <value>`{why}")
            elif PLACEHOLDER.fullmatch(value):
                findings.append(f"{each}: evidence key `{key}` has a placeholder value `{value or '(empty)'}`")
    head = keys.get("tested-head")
    if head is not None and not PLACEHOLDER.fullmatch(head) and not SHA40.search(head):
        findings.append("`tested-head` must name the exact 40-character commit the evidence covers")
    return list(dict.fromkeys(findings))


# --- pr.inline-photo-visual-verification -----------------------------------------------------

def requires_visual_verification(body: str, changed: list[str] | None) -> bool:
    text = strip_code(body)
    if MEDIA_EXEMPT.search(text):
        return False
    return declared_type(text) == "ui-frontend" or any(is_ui_path(p) for p in changed or [])


def inline_photo_problems(body: str, comments: list[str] | None = None) -> list[str]:
    """Findings for the photo evidence of a UI PR across its body and evidence comments."""
    text = "\n\n".join([body, *(comments or [])])
    clean = strip_code(text)
    exempt = MEDIA_EXEMPT.search(clean)
    if exempt:
        return [] if exempt.group(1).strip() else ["`media-exempt:` needs a non-empty reason"]
    photos = inline_photos(clean)
    findings: list[str] = []
    link_only = [url for _alt, url in MD_LINK_IMAGE.findall(clean)]
    if not photos:
        findings.append("no inline screenshot; embed photos with `![alt](url)` or `<img>`, not a link list")
        if link_only:
            findings.append(f"link-only screenshots do not count as inline photos: {', '.join(link_only[:4])}")
        return findings
    for photo in photos:
        if LOCAL_SRC.match(photo.url):
            findings.append(f"photo `{photo.url}` is a local path; publish it to a durable PR-visible URL")
    if not any(DESKTOP.search(p.label) for p in photos):
        findings.append("no desktop-viewport photo (name it `desktop` or e.g. `1440x900` in the alt text or file name)")
    if not any(MOBILE.search(p.label) and not DESKTOP.search(p.label) for p in photos):
        findings.append("no mobile-viewport photo (name it `mobile` or e.g. `390x844` in the alt text or file name)")
    keys = evidence_keys(clean)
    geometry = keys.get("layout-geometry")
    match = GEOMETRY.search(geometry or "")
    if geometry is None:
        findings.append("missing `- layout-geometry: overflow=0 overlap=0` measured on the captured pages")
    elif not match:
        findings.append(f"`layout-geometry` must read `overflow=<n> overlap=<n>`, got `{geometry}`")
    elif match.group(1) != "0" or match.group(2) != "0":
        findings.append(f"visual defect measured (overflow={match.group(1)}, overlap={match.group(2)}); fix the layout and recapture before merge")
    vision = keys.get("vision-inspection")
    if vision is None:
        findings.append("missing `- vision-inspection: PASS <photo names>`; open every inline photo and inspect it")
    else:
        verdict = VERDICT.match(vision)
        if not verdict:
            findings.append(f"`vision-inspection` must start with PASS or FAIL, got `{vision[:60]}`")
        elif verdict.group(1).upper() == "FAIL":
            findings.append("vision inspection reported FAIL; fix the visual defect and recapture before merge")
        missing = sorted({p.name for p in photos if p.name and p.name.casefold() not in vision.casefold()})
        if missing:
            findings.append(f"`vision-inspection` does not name inline photo(s): {', '.join(missing)}")
    return findings


# --- pull-request context --------------------------------------------------------------------

@dataclass(frozen=True)
class PrContext:
    body: str
    changed: list[str]
    comments: list[str]


def _read(path: str | None) -> str | None:
    if not path:
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    except OSError:
        return None


def parse_files(text: str | None) -> list[str]:
    if not text:
        return []
    stripped = text.strip()
    if stripped.startswith("["):
        try:
            return [str(p) for p in json.loads(stripped)]
        except ValueError:
            pass
    return [line.strip() for line in stripped.splitlines() if line.strip()]


def _diff_names(root, base: str) -> list[str]:
    out = subprocess.run(["git", "diff", "--name-only", f"{base}...HEAD"], cwd=root, capture_output=True, text=True)
    return parse_files(out.stdout) if out.returncode == 0 else []


def pr_context(snap: RepoSnapshot, env: dict[str, str] | None = None) -> PrContext | None:
    """The PR body/changed paths from TAVALL_PR_BODY_FILE or a GitHub pull_request event, else None."""
    env = os.environ if env is None else env
    body = _read(env.get("TAVALL_PR_BODY_FILE"))
    if body is not None:
        files = parse_files(_read(env.get("TAVALL_PR_FILES_FILE")))
        comments = [c for c in (_read(p) for p in env.get("TAVALL_PR_COMMENT_FILES", "").split(os.pathsep) if p) if c]
        return PrContext(body, files, comments)
    event = _read(env.get("GITHUB_EVENT_PATH"))
    if event:
        try:
            pull = json.loads(event).get("pull_request")
        except ValueError:
            pull = None
        if isinstance(pull, dict):
            base = (pull.get("base") or {}).get("sha") or ""
            return PrContext(pull.get("body") or "", _diff_names(snap.root, base) if base else [], [])
    return None


def check_pr_output_schema_by_type(snap: RepoSnapshot) -> tuple[str, list[str]]:
    ctx = pr_context(snap)
    if ctx is None:
        return "NOT_APPLICABLE", ["No pull-request context (TAVALL_PR_BODY_FILE or pull_request event)"]
    findings = output_schema_problems(ctx.body, ctx.changed)
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_pr_inline_photo_visual_verification(snap: RepoSnapshot) -> tuple[str, list[str]]:
    ctx = pr_context(snap)
    if ctx is None:
        return "NOT_APPLICABLE", ["No pull-request context (TAVALL_PR_BODY_FILE or pull_request event)"]
    if not requires_visual_verification(ctx.body, ctx.changed):
        return "NOT_APPLICABLE", ["Not a UI PR (no ui-frontend output type, no UI path, or media-exempt)"]
    findings = inline_photo_problems(ctx.body, ctx.comments)
    return ("FINDINGS", findings) if findings else ("PASS", [])


PR_OUTPUT_ENGINES = {
    "pr-output-schema-by-type": check_pr_output_schema_by_type,
    "pr-inline-photo-visual-verification": check_pr_inline_photo_visual_verification,
}
