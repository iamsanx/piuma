# Versions and roadmap milestones

The current application version is **1.0.0 Beta**. The runtime source of truth is the immutable `APP_VERSION` dataclass in `core/version.py`. Startup, Qt application metadata, the default window version, documentation captures and PyPI user agents use this value.

## Milestone policy

Increment the patch number once a complete priority tier is implemented and validated:

| Completed tier | Planned version |
| --- | --- |
| All P0 work, including native Windows and macOS validation | 1.0.1 Beta |
| All P1 sections: editing, running Python, packages and environments | 1.0.2 Beta |
| All P2 workspace and interface work | 1.0.3 Beta |

A feature commit within a tier does not complete the tier. Automated offscreen tests do not count as native platform validation. Keep unchecked checks visible when the corresponding operating system or hardware is unavailable; never bump a milestone version just to bypass them.

## Completing a milestone

1. Review every item in the tier in `TODO.md`, including failure/cancellation paths and native checks.
2. Run the relevant tests and record platform validation evidence.
3. Increment `APP_VERSION.patch` in `core/version.py` and update the README badge, project-status text and footer in the same commit.
4. Add a dated entry to `CHANGELOG.md` with completed work, validation and limitations.
5. Update the roadmap and refresh screenshots if the interface changed.

The `Beta` label remains until release-engineering and supported-platform validation justify a stable release. Git tags and published builds are separate release actions.
