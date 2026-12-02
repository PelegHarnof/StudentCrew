# Source acknowledgements

StudentCrew adapts its quota reader from CodexBar. The MIT notice is included
in source distributions and wheel license metadata.

- [CodexBar](https://github.com/steipete/CodexBar/tree/897bff31731bb4b21b105f6e8bf4c32a8a8bf095),
  Peter Steinberger: Kiro SQLite identity discovery, GetUsageLimits request and
  included/overage accounting, and AGY structured usage groups/buckets. Adapted in `src/student_crew/quota.py`.
  See [CodexBar-LICENSE](CodexBar-LICENSE).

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
