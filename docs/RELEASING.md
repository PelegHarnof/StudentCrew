# Preparing a release

StudentCrew is distributed as a source checkout or a GitHub source archive.
`bin/`, `config/` and `prompts/` are runtime inputs. A wheel alone is not a
supported end-user installation. The source distribution includes these files;
wheel builds check package metadata and retained licenses.
Native Windows users should clone with Git so `.gitattributes` applies the
batch launchers' CRLF line endings; an arbitrary source ZIP does not apply Git
checkout conversions.

## Validate the candidate

From a clean candidate checkout:

```sh
python3 -m pip install -e '.[dev]' build
python3 -m pytest -q
python3 tools/check_repo.py
python3 -m build
python3 tools/check_artifacts.py dist
```

CI repeats fixture tests on macOS, Ubuntu and Windows with Python 3.11 and 3.13.
It also checks documentation, source/wheel contents and Git history with a pinned,
checksum-verified Gitleaks scanner. To repeat the history scan locally using
[Gitleaks](https://github.com/gitleaks/gitleaks):

```sh
gitleaks git --log-opts='--all' --redact=100 --no-banner
```

Do not upload raw local evidence or scanner findings. Keep private task state,
settings, screenshots, tokens and personal overrides out of release archives.
The checks reduce mistakes; they do not establish that history is safe to make
public in every respect. The owner should review what publication exposes,
including Git author metadata.

Check feature wording against [live results](LIVE_RESULTS.md), not only passing
fixtures. Current live gaps are recorded there and in the README. An early
preview must keep those limits visible rather than imply universal support.
Review setup's official installer links, configured model access and
[student-program links](STUDENT_OFFERS.md) before each release.

## Publish only after approval

Merge the approved feature/documentation changes into the default branch and
require its checks to pass on that resulting commit. Review the changelog and
update `pyproject.toml` and `src/student_crew/__init__.py` together if choosing a
new version. Rebuild and recheck that exact candidate.

Retain [upstream pins and notices](../third_party/README.md). Neither the
proprietary Computer Use controller nor provider credentials belong in an
artifact. Keep runtime prerequisites and MIT adaptation credits distinct.

Changing repository visibility, creating a tag/release or publishing a package
requires the owner's explicit instruction. Preparation does not authorize those
actions. Do not automate publishing from a pull request or from an unreviewed
branch. No PyPI publication is part of the current distribution plan.
