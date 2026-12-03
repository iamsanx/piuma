<div align="center">

<img src="docs/assets/banner.svg" alt="Piuma — write Python, run it, and install what you need." width="100%" />

<br />

[![Version](https://img.shields.io/badge/version-1.0.0_beta-B2A5D3?style=flat-square&labelColor=24212B)](#project-status)
[![Python](https://img.shields.io/badge/Python-3.10%2B-82B8EF?style=flat-square&logo=python&logoColor=white&labelColor=24212B)](https://www.python.org/downloads/)
[![Qt](https://img.shields.io/badge/Qt-PySide6-80C7BB?style=flat-square&logo=qt&logoColor=white&labelColor=24212B)](https://doc.qt.io/qtforpython-6/)
[![Tests](https://img.shields.io/badge/tests-200-E5C07B?style=flat-square&labelColor=24212B)](#development)

**A desktop Python editor with an integrated runner and package manager.**

[Get started](#get-started) · [Screenshots](#screenshots) · [Features](#features) · [Shortcuts](#keyboard-shortcuts) · [Roadmap](TODO.md)

</div>

<br />

![Piuma editor with syntax highlighting, file tabs and a completed Python run](docs/screenshots/editor.png)

Piuma brings the editor, Python execution and dependency management into one window. Write a script, press **F5**, answer `input()` prompts in the output panel, and install missing packages from the sidebar.

After the initial source installation, these workflows do not require a separate terminal window.

## Screenshots

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/screenshots/diagnostics.png"><img src="docs/screenshots/diagnostics.png" alt="An undefined Python name highlighted with a red line background and an inline error message" width="100%" /></a>
      <br /><strong>Errors where you write.</strong><br />Inline messages, line highlights and full details on hover.
    </td>
    <td width="50%" valign="top">
      <a href="docs/screenshots/packages.png"><img src="docs/screenshots/packages.png" alt="The package manager showing installed packages and the successful installation log for a local demonstration wheel" width="100%" /></a>
      <br /><strong>Dependencies without the terminal.</strong><br />Find, install and manage packages in the Python environment used by Run.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/screenshots/settings.png"><img src="docs/screenshots/settings.png" alt="Piuma settings with autosave, font and editor preferences" width="100%" /></a>
      <br /><strong>Your editor settings.</strong><br />Searchable preferences that apply immediately and persist between launches.
    </td>
    <td width="50%" valign="top">
      <a href="docs/screenshots/welcome.png"><img src="docs/screenshots/welcome.png" alt="The Piuma welcome screen with new file, open file and open folder actions" width="100%" /></a>
      <br /><strong>A place to start.</strong><br />Create a file, open an existing one or choose a project folder.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/screenshots/images.png"><img src="docs/screenshots/images.png" alt="An SVG image in a Piuma preview tab with a transparency checkerboard, dimensions and zoom controls" width="100%" /></a>
      <br /><strong>Inspect your assets.</strong><br />PNG, JPEG, WebP and SVG previews with zoom and transparency.
    </td>
    <td width="50%" valign="top">
      <a href="docs/screenshots/external-changes.png"><img src="docs/screenshots/external-changes.png" alt="A Python document preserved in the editor while a status-bar button reports an external disk change" width="100%" /></a>
      <br /><strong>Stay in control of changes.</strong><br />External-file notifications and explicit, safe reloading.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/screenshots/workspace-search.png"><img src="docs/screenshots/workspace-search.png" alt="Compact sidebar search with highlighted grouped matches while the selected source remains visible in the editor" width="100%" /></a>
      <br /><strong>Search beside your code.</strong><br />Live sidebar results, file counts and one-click navigation without leaving the editor.
    </td>
    <td width="50%" valign="top">
      <a href="docs/screenshots/definitions.png"><img src="docs/screenshots/definitions.png" alt="A local Python function definition opened from another source file using Ctrl and right-click" width="100%" /></a>
      <br /><strong>Follow project definitions.</strong><br />Ctrl+right-click navigates local symbols while preserving unsaved work.
    </td>
  </tr>
</table>

<sub>Real application captures from an isolated demonstration workspace, including sidebar search beside the active editor. Click an image to open it at full size.</sub>

## Features

| Area | Available now |
| :--- | :--- |
| **Images** | Open PNG, JPEG, WebP and SVG in read-only preview tabs, with dimensions, transparency checkerboard, zoom, fit and reload. |
| **Editor** | Single-click file opening, movable tabs, custom SVG file icons, line numbers and an active-line highlight. |
| **Syntax highlighting** | Pygments language detection and a dark palette, with whole-document tokenization to preserve multiline strings and comments. |
| **Definition navigation** | Ctrl+right-click resolves Python project functions, classes, variables and imports, including unsaved named buffers. Built-ins are skipped. |
| **Workspace search** | VS Code-style sidebar search keeps the editor visible, with live results, compact matching options, grouped counts and highlighted snippets. |
| **Find/replace** | Active-file search with case, whole-word and Python regex options, match highlighting, wrapped navigation and undoable replacements. |
| **Editing tools** | Automatic bracket and quote pairs, selection wrapping, detected file indentation, line duplication, line movement and comment toggling for supported file types. |
| **Python diagnostics** | Ruff checks for undefined names, syntax errors and common mistakes. Errors appear in the gutter, under the code and beside the affected line. |
| **Run** | Interpreter discovery, workspace virtual environments, script arguments, working-directory selection, live output, stdin and process stopping. |
| **Packages** | PyPI lookup by exact name, installation with version constraints, upgrades, uninstallation, local distributions and requirements import/export. |
| **Environments** | Create a workspace `.venv`, install pip when available through `ensurepip`, and share the selected interpreter between Run and Packages. |
| **Saving** | Save As, Save / Discard / Cancel prompts, atomic writes, configurable autosave, encoding/BOM detection and preservation of unchanged mixed line endings. |
| **Sessions** | Restore the previous workspace, saved file tabs, tab order, active file, cursor selection and scroll positions after a normal exit. |
| **Preferences** | Font, size, wrapping, whitespace, indentation, automatic pairs, diagnostics, tabs, hidden files, autosave and run options. |

### Write → run → install

1. **Open a folder** from the welcome screen or sidebar.
2. **Open a Python file** or create a new document with `Ctrl+N`.
3. **Choose an interpreter** in the run bar. Project `.venv`, `venv` and `env` folders are detected.
4. **Press F5.** Piuma saves the active document before running it. New documents ask for a file location first.
5. **Use Packages** if a dependency is missing. Enter a requirement such as `requests`, `requests==2.32.3` or `numpy>=1.26,<3`, then choose **Install**.

The output panel shows stdout and stderr, the exit state and elapsed time. Its input field supports programs that call `input()`. Use **Ctrl+click** on a traceback location to open the corresponding file and line.

For a project-specific environment, open **Packages → Create .venv**. Piuma creates it in the current workspace and switches the runner and package manager to its Python interpreter.

## Get started

### Requirements

- **Python 3.10 or newer**, with pip and virtual-environment support.
- A desktop environment capable of running Qt applications.
- Internet access for the initial dependencies and PyPI downloads. Local package files can also be installed from the GUI.

From the project directory:

**Windows — PowerShell or Command Prompt**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

**Linux / macOS**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

These commands use the virtual environment directly; activation is optional.

<details>
<summary><strong>Setup and troubleshooting</strong></summary>

- **Python diagnostics unavailable:** install `requirements.txt` using the Python that launches Piuma. Ruff is required for diagnostics.
- **A package installs but cannot be imported:** check the interpreter selection. Packages and Run should point to the same Python environment.
- **The base Python installation is not writable:** create a workspace `.venv`, or use **Install for current user** when the selected interpreter supports it.
- **PyPI lookup fails:** the direct **Install** action is independent of the package-information lookup. Pip still uses its configured package index and network settings.
- **No internet connection:** use **Packages → From file** for a local distribution or requirements file. Dependencies that are not already available may still require an index or additional local files.
- **Qt cannot initialize its platform plugin:** check the native Qt dependencies for your operating system in the [Qt for Python setup documentation](https://doc.qt.io/qtforpython-6/gettingstarted.html).

Useful references: [Python virtual environments](https://docs.python.org/3/library/venv.html) · [pip setup](https://pip.pypa.io/en/stable/getting-started/).

</details>

## Keyboard shortcuts

| Shortcut | Action |
| :--- | :--- |
| `Ctrl+right-click` on a Python symbol | Open its project definition; built-ins are skipped |
| `Ctrl+Shift+F` | Search across the workspace |
| `Ctrl+F` | Find in the active file |
| `Ctrl+H` | Find and replace in the active file |
| `F3` / `Shift+F3` | Next / previous search match, wrapping at file boundaries |
| `Escape` in search | Close search and return to the editor |
| `Ctrl+N` | New file |
| `Ctrl+O` | Open file |
| `Ctrl+K`, then `Ctrl+O` | Open folder |
| `Ctrl+S` | Save the active document |
| `Ctrl+Shift+S` | Save As — choose a new path or extension |
| `Ctrl+W` | Close the active file |
| `Ctrl+,` | Open settings |
| `F5` or `Ctrl+F5` | Save and run the active Python file |
| `Shift+F5` | Stop the running program |
| `Ctrl+J` | Toggle the output panel |
| `F8` / `Shift+F8` | Next / previous diagnostic |
| `Tab` / `Shift+Tab` | Indent / unindent |
| `Alt+↑` / `Alt+↓` | Move the current line or selected lines |
| `Shift+Alt+↑` / `Shift+Alt+↓` | Duplicate lines |
| `Ctrl+/` | Toggle line comments |
| `Ctrl+:` | Alternate comment shortcut for AZERTY layouts |
| `Ctrl+Shift+K` | Delete the current line or selected lines |
| `Ctrl+Enter` / `Ctrl+Shift+Enter` | Insert a line below / above |
| `Home` | Toggle between the first non-whitespace character and the line start |
| `Ctrl+D` in the program input field | Close stdin |

<sub>These are the current Windows/Linux bindings. Full macOS shortcut coverage is on the roadmap.</sub>

## Saving and configuration

**Autosave is enabled by default**, with a one-second delay after the last edit. Change the delay or disable it in Settings. Autosave applies to named files; untitled documents require their first manual save.

Piuma watches document directories and polls file metadata every two seconds for external changes, deletion and unreadable files. A permanent status-bar button for the active tab and tab tooltips report the change. Use that button or **Reload from disk** in the tab menu to reload; dirty buffers require confirmation. Reload preserves cursor/scroll positions where possible and refreshes encoding, line endings and detected indentation. Failed or cancelled reloads preserve your buffer. See the [external-change notification](docs/screenshots/external-changes.png).

Piuma also checks for external file changes before overwriting a file. An autosave conflict leaves the document modified and reports the conflict instead of replacing the external changes.

**Save As** is available with `Ctrl+Shift+S` or from a file tab's context menu. It preserves the document encoding and updates its name, icon, highlighting, diagnostics and autosave target. A destination already open in another tab is rejected to protect that buffer.

Closing a modified document offers **Save / Discard / Cancel**. Cancelling the save dialog or encountering a write error keeps the tab open. When autosave is enabled, pending changes to named files are saved before this prompt is needed.

**Session restoration is enabled by default.** After a normal exit, Piuma reopens the workspace and saved file tabs in their previous order, including the active file, cursor selection and scroll positions. Missing or unreadable files are skipped with a status message. Disable **Settings → Workspace → Restore previous session** to stop storing and reopening the session.

Session restoration reopens saved files from disk. **Crash recovery** separately keeps modified named and untitled buffers in local recovery snapshots, even when session restoration or autosave is disabled. Capture runs when a document becomes modified and every 1.5 seconds afterwards, so the latest edits between captures may be lost in a sudden crash.

On the next launch, choose **Yes** to recover, **No** to discard the recovery copy, or **Cancel** to keep it for a later launch. Recovered documents remain modified; save each manually to resolve any disk conflict and resume its autosave. Recovery does not overwrite project files. Normal saves, explicit tab discards and successful application shutdown remove the corresponding recovery data.

Snapshots contain document text and the original disk baseline in the local application-data recovery directory (beside settings when using an INI backend). Each snapshot is limited to 64 MiB. Unreadable snapshots are retained and reported in the status bar; an unavailable recovery directory also produces a status message. Active instances keep separate locked snapshots. See the [startup recovery dialog](docs/screenshots/recovery.png).

Preferences are stored through Qt's `QSettings`. Interpreter selection and program arguments are remembered per workspace. The folder chosen as the working directory controls how relative paths are resolved when a script runs.

Mixed line endings are preserved on unchanged lines. Edited and inserted lines use the first line-ending style detected in the original file; new documents use the configured default. This policy also applies to autosave and Save As.

Indentation is detected when a file opens: consistently tab-indented files use tabs; space-indented files use a common width of 2, 4 or 8. Blank lines and comment-only lines beginning with `#` are ignored. Ambiguous files and new documents use your preferences. Detection is local to each tab; changing an indentation preference explicitly overrides that value in open tabs.

## Search the project

Press **Ctrl+Shift+F** or choose the magnifying-glass activity button to open **Search in the left sidebar**, with the editor staying visible on the right. Type a query: results update after a 300 ms pause, or immediately with Enter. The `Aa`, `ab` and `.*` input buttons control case, whole-word and regex matching; header buttons refresh or cancel the search. Results are grouped by file with match counts and highlighted snippets, including matches deep inside long lines. Click a result or press Enter to open and select its occurrence without closing the search. Choose Explorer to return to the file tree, or click the active Search icon to collapse the sidebar; the query and results are preserved. Resize the sidebar with its divider. See the [sidebar search capture](docs/screenshots/workspace-search.png).

Search includes unsaved named buffers without saving them. Git ignore rules are used when Git is available; explicitly open named buffers are included even when ignored or deleted on disk. Known environment/cache directories, Git metadata, symlinks, binary files and unreadable text are skipped. Opening a stale result reports a message instead of moving to an outdated location. A matching SVG opens its text source, replacing an existing read-only preview tab for that path.

Each scan is limited to 5,000 candidate files, 2 MiB per file, 32 MiB of text and 1,000 matches. The status shows skipped files, cancellation or a reached limit; narrow the query when needed. Files without a detectable supported encoding are skipped. Regex matching has a per-file deadline so costly expressions can be interrupted with a status message.

## Go to a project definition

**Ctrl+right-click** a Python function, class, variable or imported project symbol to open its definition at the source file and line. Built-ins, the standard library, external packages, syntax keywords and unresolved names leave the cursor unchanged. Multiple possible definitions open a choice dialog that can be cancelled.

Analysis uses the open workspace, including `src/` layouts and relative imports. Named open buffers contribute their unsaved text, and untitled Python code can navigate its own definitions. No source document is saved or executed by navigation. Analysis runs in the background; switching tabs, changing the source/workspace, closing the source tab or changing a target buffer prevents an outdated jump. See the [definition navigation capture](docs/screenshots/definitions.png).

Temporary snapshots exclude virtual environments, caches, Git metadata and symlinks. Analysis is bounded to 2,000 Python files, 2 MiB per file and 32 MiB total; reaching a limit reports a status message and leaves the cursor unchanged. Install `requirements.txt` with Piuma's interpreter if the status bar reports that Jedi is unavailable.

## Find and replace

Press **Ctrl+F** to search the active text document, or **Ctrl+H** to show replacement controls. A single-line selection seeds the query. Toggle **Match case**, **Whole word** and **Regex** as needed; **Next / Previous** or **F3 / Shift+F3** wrap around the file. **Escape** closes the panel. Search highlights coexist with diagnostics and do not modify the document.

Regex mode uses Python-style regular expressions with multiline anchors. Matching uses the compatible `regex` engine with a 250 ms deadline per file/operation; an expensive expression reports an error without applying a partial replacement. Replacement templates support numbered groups such as `\1` and named groups such as `\g<name>`; plain search treats replacement backslashes literally. **Replace** edits the selected match, or selects the next match if the selection is unrelated. **Replace all** validates every replacement first and groups the edits into one undo action. Invalid expressions or group references leave the buffer intact. Navigation shows up to 10,000 matches; narrow larger result sets before replacing.

Search follows the active text tab and hides for images, Settings and Packages. See the [find/replace interface](docs/screenshots/find-replace.png).

## Image previews

Open a PNG, JPEG, WebP or SVG from the explorer or **Open file** to view it in a read-only tab. The toolbar shows the image format and pixel dimensions. Transparent areas appear over a checkerboard; SVG images remain vector-based while zooming. Animated WebP files display their first frame.

Use **+ / −**, **100%**, **Fit**, or **Ctrl+mouse wheel** to zoom. **Ctrl++ / Ctrl+-** zoom, **Ctrl+0** fits the image and **Ctrl+1** returns to actual size. Drag to pan a zoomed image. **Reload** reads the latest disk version; an unreadable replacement leaves the previous preview intact. Image tabs reopen with the session, preserve tab order and never participate in text autosave, execution or crash-buffer recovery.

Preview limits are 64 MiB per raster source, 40 megapixels per decoded raster and 4 MiB per SVG source. Unsupported or corrupt files report an error without replacing existing tabs.

## Recent additions

- **Workspace search:** grouped results, cancellation, Git ignore handling and safe navigation to matches.

- **Project definitions:** Ctrl+right-click navigation with unsaved-buffer support and stale-result protection.

- **Find/replace:** active-file search, case/word/regex options, match highlights and replacements that can be undone.

- **Image previews:** PNG/JPEG/WebP/SVG tabs with zoom, dimensions, transparency, reload and session restoration.

- **Consistent dark rendering:** explicit backgrounds and a dark Qt palette keep sidebar widgets, notifications and dialogs dark in native and offscreen rendering.

- **External changes:** notifications and explicit reload controls, with confirmation before discarding local edits.

- **Crash recovery:** restore unsaved named and untitled buffers after an interrupted session, with manual conflict resolution before autosave resumes.

- **File indentation:** detect tabs and common space widths without changing global preferences.

- **Mixed line endings:** preserve unchanged lines instead of silently normalizing the entire file.

- **Safer closing:** Save, Discard or Cancel, with cancelled and failed saves leaving the document open.
- **Save As:** change paths or extensions without creating duplicate tabs or overwriting another open buffer.
- **Session restore:** reopen the workspace and saved tabs with their previous cursor and scroll positions.

## Project status

**1.0.0 Beta.** The current implementation is a Python-focused editor. Syntax highlighting covers additional languages through Pygments; execution and diagnostics currently target Python.

The output panel handles program input and output, but is not a full terminal emulator. Completion and debugging are still planned. Native platform testing and packaged releases also need work.

Versions advance when a complete roadmap tier is implemented and validated: P0 → **1.0.1**, all P1 sections → **1.0.2**, P2 → **1.0.3**. Native Windows and macOS validation still prevent marking P0 complete. See the [versioning policy](docs/versioning.md) and [changelog](CHANGELOG.md).

### Next up

- [x] Crash recovery for untitled and unsaved documents.
- [x] External-file change notifications and reload controls.
- [x] Image-preview tabs for PNG, JPEG, WebP and SVG, with zoom, fit-to-window, dimensions and a transparency checkerboard.
- [x] Find/replace in the active file.
- [x] Workspace search with grouped results and safe line navigation.
- [x] Go-to-definition via **Ctrl+right-click** for local/project symbols; Python built-ins are excluded.
- [ ] Code completion and document formatting.
- [ ] More package-environment tools and offline dependency workflows.
- [ ] Windows/macOS validation, release builds and CI.

The detailed, prioritized checklist is in **[TODO.md](TODO.md)**.

## Development

`core/workspace_search.py` provides bounded project search, Git ignore handling and open-buffer snapshots. `gui/views/workspace_search.py` owns asynchronous search jobs and grouped results.

`core/definitions.py` resolves project definitions using Jedi and immutable request/result dataclasses. `gui/ui/state/definitions.py` schedules background analysis and rejects stale results.

`core/search.py` provides typed search results and validates replacement plans before the UI changes a document.

Crash recovery uses immutable dataclasses and atomic, validated JSON snapshots in `core/recovery.py`; `gui/ui/state/recovery.py` handles periodic capture, instance locks and startup restoration.

```bash
python -m unittest discover -s tests -v
```

The suite currently contains **200 tests**, covering editing, diagnostics, fonts, saving, crash recovery, execution and packages. Recovery tests include a separate process that exits abruptly without normal Qt cleanup. Package tests create temporary virtual environments and install small local fixture wheels; they do not install fixtures into your project interpreter. Qt tests use the offscreen backend for headless execution, load the bundled fonts for font assertions, and accept native Windows path separators and process line endings.

```text
piuma/
├── main.py                 Application entry point
├── core/                   File I/O, diagnostics, execution and package operations
├── gui/
│   ├── windows/            Main window and application wiring
│   ├── views/              Editor, sidebar, welcome, settings and packages
│   └── ui/                 Components, highlighting, diagnostics, icons and settings
├── assets/                 SVG icons, branding, fonts and the QSS theme
├── docs/                   README artwork and application screenshots
└── tests/                  Qt integration and core behavior tests
```

Represent structured domain data with typed dataclasses (or validated models where needed), and annotate new function inputs and return values. Convert to dictionaries at existing UI/settings boundaries.

Regenerate every README screenshot with `python docs/capture_screenshots.py`. The script uses the application’s dark theme, temporary preferences and a temporary Python environment. It runs a real Python script and installs a small local demo wheel without downloading packages. Review all eleven images in `docs/screenshots/` after capture.

Keep reusable UI code under `gui/ui/`, visible application text in English and icons in SVG. Changes to editing, saving or process behavior should include tests for the affected workflow. Update screenshots when the interface changes.

---

<div align="center">
  <img src="assets/logos/piuma.svg" alt="" width="28" /><br />
  <sub>Piuma · 1.0.0 Beta</sub>
  <br>
  <sub><i>Because i hate using Spyder in school.</i></sub>
  <br /><br />
  <strong>Feel free to contribute — help us crush Spyder and get it out of classrooms for good.</strong>
</div>
