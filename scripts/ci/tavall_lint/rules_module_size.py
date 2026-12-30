"""Pack: module.* size rule (Docs #201, owner direction 2026-12-09).

An oversized Gradle module is a likely symptom of a missed module split
(one responsibility per module, API/system/feature boundaries). This engine
counts tracked files under each module's ``src/main/`` (test files under
``src/test/`` are counted and reported separately, never against the
ceiling) and reports modules over the WARN ceiling, and modules over the
FINDING ceiling as findings. Ceilings were measured 2026-12-09 over 165
Gradle modules in the canonical workspaces (main files p50=12, p90=65,
p95=106, p97=301, p99=990, max=1012; 144 modules / p90=64 / p97=184 when
nested worktree copies are excluded): WARN 60 is approximately p90 rounded
down to a round ten, FINDING 300 is approximately p97 rounded. The rule is
shadow/proposed until the owner promotes it; promotion must split the WARN
tier (review signal) from the FINDING tier (blocking, in strict mode).

Module discovery uses tracked ``build.gradle(.kts)`` files with tracked
files under ``src/main/``; nested modules claim their own files by
longest-prefix match, so ``--module`` scoping works through the snapshot.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from tavall_lint.ast_helpers import RepoSnapshot

WARN_MAX_MAIN_FILES = 60
FINDING_MAX_MAIN_FILES = 300

_EXCLUDED_PARTS = frozenset({"build", ".gradle", "node_modules", ".git"})
_BUILD_NAMES = frozenset({"build.gradle.kts", "build.gradle"})
_SOURCE_ROOTS = frozenset({"java", "kotlin", "scala", "groovy"})


def _excluded(posix: str) -> bool:
    return any(part in _EXCLUDED_PARTS for part in Path(posix).parts)


def _module_dirs(files: list[Path]) -> dict[str, str]:
    """Map module directory posix ('' for root) to its build file posix."""
    modules: dict[str, str] = {}
    for p in files:
        if p.name in _BUILD_NAMES and not _excluded(p.as_posix()):
            modules["/".join(p.parts[:-1])] = p.as_posix()
    with_main = set()
    for p in files:
        parts = p.parts
        if len(parts) >= 3 and parts[0] == "src" and parts[1] == "main":
            with_main.add("")
        # module-relative src/main: find '<mod>/src/main' prefixes generically below
        for idx in range(len(parts) - 2):
            if parts[idx] == "src" and parts[idx + 1] == "main":
                with_main.add("/".join(parts[:idx]))
    return {mod: build for mod, build in modules.items() if mod in with_main}


def _owner_module(posix: str, module_dirs: list[str]) -> str | None:
    owner: str | None = None
    for mod in module_dirs:
        if mod == "" or posix == mod or posix.startswith(mod + "/"):
            if owner is None or len(mod) > len(owner):
                owner = mod
    return owner


def _package_clusters(main_rels: list[tuple[str, ...]]) -> list[tuple[str, int]]:
    """Largest split-candidate clusters among module-relative main paths.

    Paths are tuples relative to ``src/main``. Java/Kotlin/Scala/Groovy
    files cluster by the first package segment after the package prefix
    common to all such files; other files cluster by their first segment
    under ``src/main`` (for example ``resources``).
    """
    pkg_dirs: list[tuple[str, ...]] = []
    others: Counter[str] = Counter()
    for rel in main_rels:
        if len(rel) >= 3 and rel[0] in _SOURCE_ROOTS:
            pkg_dirs.append(rel[1:-1])
        elif rel:
            others[rel[0] if len(rel) > 1 else "(root)"] += 1
    clusters: Counter[str] = Counter(others)
    if pkg_dirs:
        common: tuple[str, ...] = pkg_dirs[0]
        for pkg in pkg_dirs[1:]:
            keep = 0
            while keep < len(common) and keep < len(pkg) and common[keep] == pkg[keep]:
                keep += 1
            common = common[:keep]
        for pkg in pkg_dirs:
            rest = pkg[len(common):]
            if rest:
                clusters[".".join(common + (rest[0],)) or rest[0]] += 1
            else:
                clusters[".".join(common) or "(root package)"] += 1
    return sorted(clusters.items(), key=lambda item: (-item[1], item[0]))


def check_module_max_files_per_module(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [p for p in snap.files() if not _excluded(p.as_posix())]
    modules = _module_dirs(files)
    if not modules:
        return "NOT_APPLICABLE", [
            "No Gradle modules (build.gradle(.kts) with tracked src/main files) in repository"
        ]
    module_dirs = sorted(modules, key=len, reverse=True)
    main_counts: Counter[str] = Counter()
    test_counts: Counter[str] = Counter()
    main_rels: dict[str, list[tuple[str, ...]]] = {mod: [] for mod in modules}
    for p in files:
        posix = p.as_posix()
        owner = _owner_module(posix, module_dirs)
        if owner is None:
            continue
        rest = Path(posix[len(owner) + 1:] if owner else posix).parts
        if len(rest) >= 3 and rest[0] == "src" and rest[1] == "main":
            main_counts[owner] += 1
            main_rels[owner].append(rest[2:])
        elif len(rest) >= 3 and rest[0] == "src" and rest[1] == "test":
            test_counts[owner] += 1
    flagged: list[tuple[int, str, str]] = []
    for mod in sorted(modules):
        main_count = main_counts.get(mod, 0)
        if main_count <= WARN_MAX_MAIN_FILES:
            continue
        tier = "FINDING" if main_count > FINDING_MAX_MAIN_FILES else "WARN"
        ceiling = FINDING_MAX_MAIN_FILES if tier == "FINDING" else WARN_MAX_MAIN_FILES
        clusters = _package_clusters(main_rels[mod])[:3]
        cluster_text = ", ".join(f"{name} ({count})" for name, count in clusters) or "(none)"
        label = mod if mod else "(root)"
        flagged.append((
            main_count,
            mod,
            f"{modules[mod]}:1: {tier} module '{label}' has {main_count} main files under "
            f"src/main (test: {test_counts.get(mod, 0)} files under src/test) exceeding the "
            f"{tier} ceiling of {ceiling} main files (WARN ceiling {WARN_MAX_MAIN_FILES}, "
            f"FINDING ceiling {FINDING_MAX_MAIN_FILES}); largest package clusters: "
            f"{cluster_text}; split the module by package cluster so each module keeps "
            f"one responsibility, with shared contracts in an API module",
        ))
    if not flagged:
        return "PASS", []
    flagged.sort(key=lambda item: (-item[0], item[1]))
    return "FINDINGS", [message for _, _, message in flagged]


MODULE_SIZE_ENGINES = {
    "module-max-files-per-module": check_module_max_files_per_module,
}
