"""Checks on the owning feature, even when only one of its Java files changed."""
from pathlib import Path
import re

from tavall_lint.ast_helpers import RepoSnapshot

MANIFEST = Path(".tavallcd/module.yaml")
HOOKS = ["load", "start", "activate", "quiesce", "drain", "close"]
FEATURE = re.compile(r"(?:Module Type|Primary type)[* |:—-]+`?FEATURE\b", re.I)
COMMENTS = re.compile(r'//[^\n]*|/\*.*?\*/|""".*?"""|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', re.S)
DIRECT = re.compile(
    r"\bnew\s+(?:java\.net\.)?(?:Socket|ServerSocket|DatagramSocket|MulticastSocket)\s*\("
    r"|\b(?:SocketChannel|ServerSocketChannel|DatagramChannel)\s*\.\s*open\s*\("
    r"|\bHttpClient\s*\.\s*(?:newHttpClient|newBuilder)\s*\("
    r"|\b(?:ManagedChannelBuilder|NettyChannelBuilder)\s*\.\s*forAddress\s*\("
)


def _features(snap):
    owners = set()
    for path in set(snap.files()) | set(getattr(snap, "output_changes", ())):
        if path.parts[-2:] == MANIFEST.parts:
            owners.add(path.parent.parent)
        elif path.name == "README.md":
            owners.add(path.parent)
        elif "src/main/" in path.as_posix():
            owners.add(Path(path.as_posix().split("src/main/", 1)[0]))
    for owner in sorted(owners):
        readme = snap.parse(owner / "README.md")
        declared = readme and FEATURE.search(readme.text)
        manifest = owner / MANIFEST
        if not (snap.root / manifest).is_file():
            if declared:
                yield owner, None
            continue
        try:
            import yaml
        except ImportError as exc:
            raise ValueError("PyYAML required to verify module descriptors") from exc
        parsed = snap.parse(manifest)
        try:
            spec = yaml.safe_load(parsed.text) if parsed else None
        except yaml.YAMLError as exc:
            raise ValueError(f"{manifest}: invalid YAML") from exc
        if not isinstance(spec, dict):
            raise ValueError(f"{manifest}: unreadable module descriptor")
        if declared or spec.get("type") == "FEATURE":
            yield owner, spec


def reloadable(snap: RepoSnapshot):
    try:
        owners = list(_features(snap))
    except ValueError as exc:
        return "INCOMPLETE", [str(exc)]
    if not owners:
        return "NOT_APPLICABLE", ["No feature owner in scope"]
    findings = []
    for owner, spec in owners:
        path = owner / MANIFEST
        if spec is None:
            findings.append(f"{path}:1: declared FEATURE lacks its release descriptor")
            continue
        policy = spec.get("reloadPolicy")
        if not isinstance(policy, dict):
            policy = {}
        limit = policy.get("drainTimeoutSeconds")
        expected = owner.name or snap.root.name
        if (spec.get("type") != "FEATURE" or spec.get("moduleId") != expected
                or not isinstance(spec.get("entrypoint"), str) or not spec["entrypoint"].strip()
                or policy.get("hotReloadable") is not True
                or policy.get("isolationMode") != "CLASSLOADER_ISOLATED"
                or policy.get("cleanupPreviousGeneration") is not True
                or type(limit) is not int or limit <= 0 or policy.get("lifecycleHooks") != HOOKS):
            findings.append(f"{path}:1: require matching FEATURE identity, entrypoint, isolation, "
                            "bounded drain, ordered lifecycle and retired generation cleanup")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def transport(snap: RepoSnapshot):
    try:
        owners = {owner for owner, _ in _features(snap)}
    except ValueError as exc:
        return "INCOMPLETE", [str(exc)]
    findings = []
    inspected = False
    for path in snap.java_files():
        if "/src/main/java/" not in "/" + path.as_posix():
            continue
        if Path(path.as_posix().split("src/main/java/", 1)[0]) not in owners:
            continue
        inspected = True
        source = snap.parse(path)
        if not source:
            return "INCOMPLETE", [f"{path}: cannot read feature source"]
        code = COMMENTS.sub(lambda m: re.sub(r"[^\n]", " ", m[0]), source.text)
        for match in DIRECT.finditer(code):
            line = code.count("\n", 0, match.start()) + 1
            findings.append(f"{path}:{line}: move direct transport to the owning provider and inject "
                            "the Tavall service contract into the feature")
    if not inspected:
        return "NOT_APPLICABLE", ["No JVM feature sources in scope"]
    return ("FINDINGS", findings) if findings else ("PASS", [])


JVM_FEATURE_ENGINES = {"module-reloadable-jvm-feature": reloadable, "java-feature-transport": transport}
