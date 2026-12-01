# Source acknowledgements

StudentCrew's Python implementations use provider formats and interoperability
techniques from these MIT projects. Their licenses are retained alongside this
file and included in source distributions and wheel license metadata. StudentCrew includes its own CodexBar quota reader adaptation.

- [CodexBar](https://github.com/steipete/CodexBar/tree/897bff31731bb4b21b105f6e8bf4c32a8a8bf095),
  Peter Steinberger: Kiro SQLite identity discovery, GetUsageLimits request and
  included/overage accounting, and AGY structured usage groups/buckets. Adapted in `src/student_crew/quota.py`.
  See [CodexBar-LICENSE](CodexBar-LICENSE).
- [claude-codex-computer-use](https://github.com/songkeys/claude-codex-computer-use/tree/df69c90d0d93919286a5ec6269a2f7700dc62faa),
  Songkeys: the signed-launcher technique used by StudentCrew's original
  Computer Use bridge. This notice is retained for that earlier work.
  See [claude-codex-computer-use-LICENSE](claude-codex-computer-use-LICENSE).

[LCU](https://github.com/amontlabs/lcu) is the separately installed MIT-licensed
runtime adapter for StudentCrew's optional Mac app testing. The LCU package
and the proprietary ChatGPT desktop runtime are installed separately.

## Inspiration and external tools

[firstmate](https://github.com/kunchenguid/firstmate) by Kun Chen inspired the
single-coordinator/visible-crew design and setup detect/plan/consent flow.
[no-mistakes](https://github.com/kunchenguid/no-mistakes) informed validation
practices. These projects informed the design.

[Herdr](https://github.com/herdrdev/herdr) is a separately installed Apache-2.0
terminal runtime; its source is not bundled here. Codex, Kiro CLI and AGY are
separate installed products with their own accounts, terms and licensing. The
[README credits](../README.md#credits) identify the respective projects.
