# Piuma roadmap

A working checklist for the next releases. Items below are planned work, not features already available in the beta.

## Version milestones

- Current: **1.0.0 Beta**. Increment the patch version only after a complete tier is implemented and validated: **P0 → 1.0.1**, **P1 (all sections) → 1.0.2**, **P2 → 1.0.3**. Keep the Beta label while release validation is pending. See [versioning policy](docs/versioning.md) and [changelog](CHANGELOG.md).

## Already working

- [x] File explorer, root-folder header and custom file icons.
- [x] Multiple documents with movable, closable tabs.
- [x] Syntax highlighting with multiline context.
- [x] Automatic pairs, indentation and line-editing shortcuts.
- [x] Python diagnostics, inline messages, hover details and gutter markers.
- [x] Atomic saves, encoding detection and configurable autosave.
- [x] Searchable, persistent settings.
- [x] Python execution, stdin, live output and process stopping.
- [x] Interpreter discovery and workspace interpreter selection.
- [x] Package installation, upgrades, uninstallation and installed-package filtering.
- [x] Local distributions, requirements import/export, `.venv` creation and pip bootstrap.

## P0 — Protect work and finish the basics

- [x] Offer **Save / Discard / Cancel** when closing a modified document or the application.
- [x] Add **Save As**, including extension changes and duplicate-tab handling.
- [x] Restore the previous workspace, open files and cursor positions.
- [x] Recover untitled and unsaved buffers after a crash or interrupted shutdown.
  - [x] Add typed, versioned recovery snapshots with atomic replacement and corruption validation.
  - [x] Capture modified buffers and offer restoration at startup.
  - [x] Protect external disk changes, intentional discards and concurrent windows.
  - [x] Verify abrupt process exit, stale locks, missing files, duplicate versions and retriable storage failures.
- [x] Watch files for external changes and offer reload, with confirmation for unsaved buffers and safe handling of missing/unreadable files.
- [x] Define mixed line endings: preserve unchanged lines; edited and inserted lines use the first detected style.
- [ ] Test native Windows behavior: DirectWrite, display scaling, AZERTY/AltGr, Python discovery, user installs and process-tree cleanup.
- [ ] Verify macOS font rendering, process stopping and keyboard behavior.

## P1 — Everyday editing

- [x] Open PNG, JPEG, WebP and SVG files from the explorer in image-preview tabs, with zoom, fit-to-window, pixel dimensions, a checkerboard transparency background, reload and session restoration.
- [x] Find and replace in the active file, with case, whole-word and regex options.
  - [x] Add a typed search engine and validate full replacement plans before editing.
  - [x] Connect search controls, highlights, shortcuts and undoable replacements.
  - [x] Time-bound regex matching and validate replacements before applying edits.
- [x] Search across a workspace and open results at the matching line.
  - [x] Add bounded, cancellable search with Git ignore rules and open-buffer snapshots.
  - [x] Add the results view and safe file/line navigation, with stale-result rejection and Unicode match selection.
  - [x] Move search into a compact sidebar that keeps the editor visible; add live queries, highlighted snippets, file counts and single-click navigation.
- [ ] Add a quick file picker and a command palette.
- [ ] Add explorer actions for new files, new folders, rename, move and delete.
- [x] Detect indentation style and width from the current file (tabs or consistent 2/4/8 spaces; preferences for ambiguous files).
- [ ] Highlight matching delimiters and add indentation guides.
- [ ] Add document formatting and optional format-on-save.
- [x] Add **Ctrl+right-click** definition navigation: resolve a function or other symbol in local/project source (functions, classes, variables and imports), then open its source file at the defining line. Exclude Python built-ins; leave the cursor unchanged when no definition is found.
  - [x] Add typed, bounded project-source resolution with unsaved-buffer snapshots.
  - [x] Connect the mouse gesture and safe asynchronous navigation; reject stale source/target results and allow ambiguous choices to be cancelled.
- [ ] Integrate Python completion, signature help, go-to-definition and references through a language server.
- [ ] Add multiple cursors and selection of the next matching occurrence.
- [ ] Make keyboard shortcuts discoverable and configurable.
- [ ] Add macOS-native equivalents for editor commands.

## P1 — Running Python

- [ ] Add a restart action that stops and reruns the same configuration.
- [ ] Save reusable run configurations per workspace.
- [ ] Support module execution and test-runner configurations.
- [ ] Run selected code or a code cell without replacing the active file's normal run behavior.
- [ ] Offer a debugger with breakpoints, stepping, stack frames and variable inspection.
- [ ] Improve ANSI output and carriage-return handling for progress displays.
- [ ] Add an optional PTY-backed terminal for programs that require a real terminal.
- [ ] Make traceback locations navigable by keyboard as well as Ctrl+click.

## P1 — Packages and environments

- [ ] Show outdated packages and allow selected upgrades.
- [ ] Show dependency relationships and run consistency checks.
- [ ] Offer a wheel directory and explicit offline mode for dependency resolution.
- [ ] Distinguish project dependencies from the complete installed-environment inventory when exporting requirements.
- [ ] Expose package-index and proxy configuration without putting credentials in logs or project files.
- [ ] Add environment details and a refresh/rescan action to the interpreter picker.
- [ ] Handle package operations against Piuma's own runtime environment explicitly.
- [ ] Keep a retriable operation history and allow installation logs to be saved.
- [ ] Improve operation progress and explain recoverable installation failures in the UI.

## P2 — Workspace and interface

- [ ] Add recent files and recent folders to the welcome screen.
- [ ] Add split editors and tab pinning.
- [ ] Offer theme and syntax-palette choices.
- [ ] Improve keyboard navigation, focus visibility and screen-reader labels across all pages.
- [ ] Audit small-window layouts, high-DPI screens and mixed-DPI monitor changes.
- [ ] Benchmark large files, highlighting, diagnostics and large output streams.
- [ ] Add workspace-specific settings where global preferences are insufficient.

## Validation progress

- [x] Regenerate and inspect every README screenshot; add an isolated, reproducible capture script and image-preview/sidebar-search gallery entries.

- [x] Fix dark palette fallback and styled widget backgrounds; refresh notification and recovery screenshots.

- [x] Make headless tests portable to Windows: load bundled fonts, compare paths structurally and accept native subprocess line endings.
- [ ] Complete interactive Windows validation (DirectWrite, scaling, AZERTY/AltGr and process trees); headless checks do not replace this.

## Release engineering

- [ ] Choose a project license and add third-party font/icon notices.
- [ ] Add project metadata and a documented supported Python/platform matrix.
- [x] Centralize the application version and reuse it in Qt metadata, default window construction, screenshot generation and network user agents.
- [ ] Add CI for core and Qt tests on Windows, Linux and macOS.
- [ ] Add linting and formatting checks to CI.
- [ ] Build and test a standalone Windows distribution.
- [ ] Resolve external Python safely in frozen builds; never treat the Piuma executable as a Python interpreter.
- [ ] Include Ruff, Qt plugins, fonts and SVG assets in release builds.
- [ ] Test a clean installation, first launch and the missing-interpreter/missing-pip paths.
- [ ] Document release packaging, versioning and screenshot updates.

## Code quality

- [x] Model detected indentation with an immutable typed dataclass; keep dictionary conversion at the settings boundary.
- [ ] Gradually replace unstructured domain records with typed dataclasses or validated models as those components evolve.

## Done means

- The feature works through the application UI, including cancellation and failure paths.
- Existing documents and processes remain intact when an operation fails.
- Behavior changes have relevant tests, and existing checks still pass.
- Labels and messages are in English.
- Documentation and screenshots match the implemented behavior.
