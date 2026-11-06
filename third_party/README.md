# Source acknowledgements

StudentCrew's Python implementations use provider formats and interoperability
techniques from these MIT projects. Their licenses are retained alongside this
file and included in source distributions and wheel license metadata. The
CodexBar application and Songkeys' bridge package are not required at runtime;
StudentCrew includes its own narrow Python adaptations.

- [CodexBar](https://github.com/steipete/CodexBar/tree/897bff31731bb4b21b105f6e8bf4c32a8a8bf095),
  Peter Steinberger: Kiro SQLite identity discovery, GetUsageLimits request and
  included/overage accounting, explicitly selected V2 usage fallback, and AGY
  structured usage groups/buckets. Adapted in `src/student_crew/quota.py`.
  See [CodexBar-LICENSE](CodexBar-LICENSE).
- [claude-codex-computer-use](https://github.com/songkeys/claude-codex-computer-use/tree/df69c90d0d93919286a5ec6269a2f7700dc62faa),
  Songkeys: signed Codex launcher discovery, launching the installed native
  controller's MCP service, and advertising form elicitation support. Adapted
  in `src/student_crew/computer.py`. StudentCrew adds per-task app scope, exact
  consent matching, action/time budgets and fresh-state checks. It honors a user
  stop for the rest of the bridge session. See
  [claude-codex-computer-use-LICENSE](claude-codex-computer-use-LICENSE).

OpenAI's installed Computer Use applications are proprietary, separately
installed tools. They are not redistributed here. This bridge is an experimental
third-party interoperability layer and is not an official OpenAI integration.

## Inspiration and external tools

[firstmate](https://github.com/kunchenguid/firstmate) by Kun Chen inspired the
single-coordinator/visible-crew design and setup detect/plan/consent flow.
[no-mistakes](https://github.com/kunchenguid/no-mistakes) informed validation
practices. [agy-staff](https://github.com/keli-wen/agy-staff) by Keli Wen inspired
delegating research, implementation and review to Antigravity. These projects
informed the design.

[Herdr](https://github.com/herdrdev/herdr) is a separately installed Apache-2.0
terminal runtime; its source is not bundled here. Codex, Kiro CLI and AGY are
separate installed products with their own accounts, terms and licensing. The
[README credits](../README.md#credits-and-license) identify the respective projects.
