# Tavall Atlas Storage

## Atlas-First Storage Rule

Durable Tavall documentation and decisions are stored in the Tavall Atlas
first. This is the rule every provider (human or agent, any harness) follows
when recording something that must still be true tomorrow.

- The Atlas home is the Notion mission page "Mission: Tavall Atlas —
  Visual-First Organization" (43238458-ddfd-817b-ab11-f0948874b6e3), which
  carries dated decision sections, and the single published HTML Atlas on
  the "Tavall Atlas" page (42f38458ddfd81008f59dd8f5cf7c9cb). One existing
  publisher folds accepted sections into the HTML revision; never publish a
  competing Atlas artifact.
- Record the decision or document summary in Atlas first, with its stable
  chart ID (`chart-<kebab-id>`) where one exists. Then store the repository
  document and link the Atlas page or stable ID from it. The repository copy
  is the working detail; Atlas is the canonical locator.
- Scope: every tracked Markdown file under `docs/` that carries durable
  content — typed DESIGN, TECHNICAL, PROGRESSION, DEPLOYMENT, and POLICY
  documents and equivalent durable articles. Index and navigation files
  named `README.md` are exempt.
- Exemptions: `docs/quality/**` (this lint machinery, its catalogs, and its
  own standards documents) and `docs/atlas/**` (Atlas build output in the
  private backup repository) are not required to carry an Atlas marker.
- Accepted Atlas markers in a document: the mission page ID
  `43238458ddfd817bab11f0948874b6e3`, the Tavall Atlas page ID
  `42f38458ddfd81008f59dd8f5cf7c9cb`, a stable chart ID matching
  `chart-<kebab-id>`, or the words "Tavall Atlas" naming the canonical home.
- Enforcement starts in shadow lifecycle (`atlas.storage-first`, engine
  `atlas-storage`): findings are reported without blocking. Promotion to
  binding-ready requires the publisher workflow to confirm that new Atlas
  sections land before dependent repository documents merge.

Related authorities: Tavall Documentation Standards — POLICY, Tavall Goal
Operating Policy — Delegation & Provenance — POLICY, and JOB-08 (Atlas-first
lint rules) on the Atlas mission page.
