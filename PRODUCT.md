# Product

## Register

product

## Users

A solo developer/quant who generates HTML reports and Markdown docs across many local workspaces. Uses the viewer via Tailscale — no public exposure, no auth. Context: desktop browser, focused work sessions, wants to get in and out fast.

## Product Purpose

A self-hosted, read-only file browser and preview tool for local HTML and Markdown files. No upload, no write, no auth. Start it with `python3 app.py` and browse `~/projects` from a browser. Success: click a report, it renders fully in seconds.

## Brand Personality

Precise, quiet, fast. GitHub Light as the visual anchor — familiar, low-fatigue, not trying to be an app. The UI should disappear; the content is the product.

## Anti-references

- VS Code Explorer: no tree-panel sidebar, no tab bar, no editor-app chrome
- File manager (Finder/Explorer): no icon grids, no desktop metaphor, no drag handles
- SaaS dashboard: no cards, no metric widgets, no nav rails, no marketing chrome

## Design Principles

1. **Content first**: the viewer is a frame, not a destination. It should dissolve when a file is open.
2. **Zero configuration friction**: one URL, one click to any file. No modals, no settings flows, no onboarding.
3. **GitHub-native familiarity**: use GitHub Light tokens exactly — no reinterpretation. The user already reads code and reports in this palette daily.
4. **Full-page commit**: when a file opens, it fills the viewport. Navigation is the browser (back/forward), not persistent sidebar chrome.
5. **Readable density**: file lists should be scannable at a glance — enough metadata (size, date) without crowding.

## Accessibility & Inclusion

WCAG AA minimum. Single user, no specific known needs. Keyboard navigation for power use (arrow keys through file list, Enter to open). Reduced motion respected.
