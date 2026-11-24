# SKILL-INDEX

Index of the agent skills in `.agents/skills/`. Each skill is a directory containing a
`SKILL.md` with `name:` and `description:` frontmatter. This index is a human/agent
convenience and is kept in sync with the actual `SKILL.md` frontmatter.

## Registration (opencode)

OpenCode auto-discovers `.agents/skills`, so every directory with a valid `SKILL.md`
below it is advertised as a skill. Config changes reload without a restart
(`/reload` to force).

## Runtime IDs and frontmatter names

There are **20 skills**: 17 imported from `flight-school` and the three existing
Strata skills. In this OpenCode runtime, the callable ID is path-derived
(the folder name), while `name:` supplies the display name. They can differ.
Use the first column when calling the skill; the second records its frontmatter.

| Folder / runtime ID | Frontmatter name | Category |
| --- | --- | --- |
| `strata-benchmark` | `strata-benchmark` | Strata / engine |
| `strata-runtime` | `strata-runtime` | Strata / engine |
| `strata-repository` | `strata-repository` | Strata / repository |
| `taste-skill` | `design-taste-frontend` | Design / UI |
| `gpt-tasteskill` | `gpt-taste` | Design / UI |
| `redesign-skill` | `redesign-existing-projects` | Design / UI |
| `soft-skill` | `high-end-visual-design` | Design / UI |
| `minimalist-skill` | `minimalist-ui` | Design / UI |
| `brutalist-skill` | `industrial-brutalist-ui` | Design / UI |
| `stitch-skill` | `stitch-design-taste` | Design / UI |
| `image-to-code-skill` | `image-to-code` | Design / UI |
| `imagegen-frontend-web` | `imagegen-frontend-web` | Image generation |
| `imagegen-frontend-mobile` | `imagegen-frontend-mobile` | Image generation |
| `brandkit` | `brandkit` | Image generation |
| `output-skill` | `full-output-enforcement` | Quality / process |
| `testing-skill` | `testing-skill` | Quality / process |
| `artifact-delivery` | `artifact-delivery` | Quality / process |
| `github-operations` | `github-operations` | Integrations |
| `opencode-playwright-setup` | `opencode-playwright-setup` | Integrations |
| `websearch` | `websearch` | Integrations |

## Categories

### Strata / engine and repository
- **`strata-benchmark`** — native TPS experiments, frozen correctness checks and
  matched acceptance/tradeoff evidence. Requires explicit benchmark authority.
- **`strata-runtime`** — managed lifecycle, profiles and OpenCode integration;
  preserve exact process ownership, credentials and model settings.
- **`strata-repository`** — source organization, documentation and CPU-only checks;
  no implicit model loads or engine changes.

### Design / UI (implementation)
- **`design-taste-frontend`** (`taste-skill`) — default all-rounder: metric-based rules,
  strict component architecture, CSS hardware acceleration, balanced design.
- **`gpt-taste`** (`gpt-tasteskill`) — Awwwards-level design + GSAP motion; layout
  variance, AIDA structure, wide editorial typography, gapless bento grids.
- **`redesign-existing-projects`** (`redesign-skill`) — audits and upgrades existing
  sites/apps to premium quality without breaking functionality.
- **`high-end-visual-design`** (`soft-skill`) — expensive, soft-UI look: fonts, spacing,
  shadows, card structures, animations.
- **`minimalist-ui`** (`minimalist-skill`) — clean editorial interfaces, warm monochrome,
  flat bento grids, muted pastels, no gradients/heavy shadows.
- **`industrial-brutalist-ui`** (`brutalist-skill`) — Swiss print + military terminal
  aesthetics; rigid grids, extreme type-scale contrast, utilitarian color.
- **`stitch-design-taste`** (`stitch-skill`) — Google Stitch-compatible semantic design
  rules; strict typography, calibrated color, asymmetric layouts, micro-motion.
- **`image-to-code`** (`image-to-code-skill`) — image-first: generate/analyze design
  images, then implement matching code; prefers large, section-specific references.

### Image generation (references only — do not write code)
- **`imagegen-frontend-web`** — premium, conversion-aware website design reference images;
  one separate image per section.
- **`imagegen-frontend-mobile`** — premium, app-native mobile screen concepts and flows.
- **`brandkit`** (`brandkit`) — premium brand-kit boards: logo systems, identity decks,
  color palettes, typography, mockups.

### Quality / process
- **`full-output-enforcement`** (`output-skill`) — no truncation, no placeholder comments;
  exhaustive, unabridged code output.
- **`testing-skill`** — risk-based testing: reuse coverage, verify real behavior
  proportionately, stop when requirements and applicable checks are satisfied.
- **`artifact-delivery`** — deliver previews over a local loopback HTTPS webserver with a
  self-signed cert and verified links; never public hosts/CDNs or raw filesystem paths.

### Integrations
- **`github-operations`** — inspect GitHub repositories, issues, PRs, checks, and
  releases; perform remote changes only within explicit authority.
- **`opencode-playwright-setup`** — inspect, reuse, or repair headless Playwright MCP
  configuration for OpenCode V2, including WSL/root environments.
- **`websearch`** — configure, verify, and troubleshoot available search providers
  and use exposed search/fetch capabilities for current research.

## Adding or removing a skill

1. Place it at `.agents/skills/<name>/SKILL.md` with `name:` + `description:` frontmatter.
2. OpenCode advertises it automatically (no config change needed).
3. Update this index to match.
4. Verify it loads: confirm the skill ID is advertised and its `description` is present.

## Import provenance

Imported on 2026-11-08 from `/home/brajam/flight-school/.agents/skills/` at the
owner's request. All 17 skill directories are unchanged copies, including scripts
and references. This index was adapted from the source index to list only skills
actually present here; unrelated source-repository skills were not imported.
