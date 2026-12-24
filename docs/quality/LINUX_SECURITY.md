# Linux security and workspace write isolation

> **Authority:** Binding Tavall-wide Linux permission policy for workspaces, agent write access, and CI/CD metadata attachments (owner 2026-12-24).
> **Canonical rules:** Software Factory `rules/linux-security.md`; lint rules `security.workspace-ai-readonly` and `agent.workspace-write-authorization`.

## Workspace write isolation

- Canonical repositories under `/srv/dev-storage/workspaces/<repo>` are **readable and traversable** by AI/agent Linux identities (for example `ubuntu`), but **writable only by CI/software identities**: `root`, `tavall-cloud`, and `tavall-ci`.
- CI/CD metadata directories (`.tavallci`, `.tavallcd`, `.tavallai` outside runtime leases) and workspace instruction files inherit the same boundary: agents read freely, never write directly.
- Active agent worktrees under `/srv/dev-storage/workspaces/.worktrees/<repo>/<branch>` remain writable for agent work. `.tavallai` runtime/thread state also remains writable. Generated build/cache directories (`build`, `.gradle`, `.cache`, `node_modules`, `target`, `.venv`, `dist`, `.next`, `out`, `coverage` and similar) are excluded from the read-only sweep. Canonical source, config, docs and CI/CD metadata are read-only for AI.
- Canonical `.git` directories remain writable for the linked worktree commit/push workflow; source, config, docs, metadata and build scripts in the canonical working tree stay read-only.

## Agent access rules

- Agents may read workspace files whenever needed for discovery, docs, diagnostics or implementation context.
- Agents may write under `/srv/dev-storage/workspaces` only when:
  1. the owner explicitly authorizes writing that workspace or path in the current prompt, or
  2. a declared critical incident requires an emergency change, with incident and rollback recorded.
- Agents must never use `sudo`, `chmod`, `chown`, `setfacl`, `git checkout`, `git reset`, or another command to change workspace permissions or bypass the read-only boundary unless the owner asked for that exact change in the prompt.
- When write access is missing, agents explain which path is protected, use a worktree/PR path, or ask the owner for explicit authorization. CI/software owns workspace mutations; agents propose changes through worktrees and PRs.

## Linux ACL enforcement

Apply ACLs so AI identities can read but not write and CI identities retain write. Default ACLs make new files inherit the boundary:

```sh
# Canonical workspace root
sudo setfacl -m u:ubuntu:r-X,u:tavall-cloud:rwx,u:tavall-ci:rwx,g::r-x,g:tavall-cloud:rwx,m::rwx,o::--- \
  /srv/dev-storage/workspaces
sudo setfacl -d -m u::rwx,u:ubuntu:r-X,u:tavall-cloud:rwx,u:tavall-ci:rwx,g::r-x,g:tavall-cloud:rwx,m::rwx,o::--- \
  /srv/dev-storage/workspaces

# Canonical working trees: AI read-only, CI write; exclude .git, .worktrees,
# .tavallai and generated build/cache directories.
cd /srv/dev-storage/workspaces
PRUNE='( -name .git -o -name .worktrees -o -name .tavallai -o -name build -o -name .gradle -o -name .cache -o -name node_modules -o -name target -o -name .venv -o -name venv -o -name dist -o -name .next -o -name out -o -name coverage -o -name .kotlin -o -name .idea -o -name .mvn -o -name .pnpm-store -o -name .pytest_cache -o -name __pycache__ -o -name .dart_tool -o -name .terraform -o -name .angular -o -name obj )'
find . -mindepth 1 $PRUNE -prune -o ! -type l \
  -exec setfacl -m u::r-X,u:ubuntu:r-X,u:tavall-cloud:rwX,u:tavall-ci:rwX,g::r-x,g:tavall-cloud:rwX,m::rwX,o::--- {} +
find . -mindepth 1 $PRUNE -prune -o -type d \
  -exec setfacl -d -m u::rwx,u:ubuntu:r-X,u:tavall-cloud:rwx,u:tavall-ci:rwx,g::r-x,g:tavall-cloud:rwx,m::rwx,o::--- {} +
```

Keep `.worktrees` and `.tavallai` explicitly writable by the AI identity.

Verify with `getfacl` and `test -w` as `ubuntu` (must be false on canonical files) and as `tavall-cloud` (must be true).

## CI/CD metadata format

- CI/CD metadata and lane attachments are JSON: `cd.json`, `metadata.json`, `environment.json`, `lane.json`, `workspace.json`.
- Never add `.yaml` or `.yml` files to lanes, `.tavallcd` attachments, or new CI/CD metadata.
- Lane `.tavallcd` attachments use `cd.json`; do not recreate `cd.yaml` copies.
- Keep JSON typed, pretty-printed, schema-versioned and atomically written; preserve existing fields when reconciling.

## Related

- [NEEL and service ownership](NEEL_AND_SERVICE_OWNERSHIP.md) — Linux-user permission roles.
- [CI/CD](CI_CD.md) — workspace layout and CI/CD metadata.
