# Optional experimental provenance

Labcoat is **opt-in**, not an automatic rule for coding, debugging, performance work, or experiments. Invoke `/labcoat` or explicitly ask for Labcoat tracking when needed. The explicitly invoked `/prof-tools` workflow is also authorized to load and follow Labcoat for its optimization campaign; don't require the user to opt in again.

Once requested, follow `skills/labcoat/SKILL.md`: search previous experiments, commit ACTIVE notes before meaningful tests, preserve exact evidence and lineage, validate completed notes, and record KEEP/REVERT/PARTIAL/NONE decisions. Store history in an external Labcoat Git repository so production code remains clean. For concurrent workers, use separate notes, artifact directories, and isolated experiment Git repositories. Derived indexes are not worker state.

Human annotations under `notes/annotations/` take precedence within a Labcoat campaign. Reply to each and check outstanding guidance before closing experiments. In Claude Code, invoking the installed `/labcoat` plugin skill installs its session-scoped hooks. Agents that only read the skill (including `/prof-tools` when native invocation is unavailable) must run equivalent validation and annotation checks explicitly; do not assume hooks were registered.
