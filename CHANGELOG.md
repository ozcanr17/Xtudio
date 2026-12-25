# Changelog

## 0.4.3

- Recording captures clicks immediately after a document changes and keeps linked headings associated with their actionable links. An implicit submit from Enter is recorded once.
- Browser settings can suppress Chrome and Edge prompts in temporary Studio profiles and reject optional cookies in supported website banners without adding recording steps.
- Headed test runs use the right-monitor preference.

## 0.4.2

- Opening a browser leaves the catalog idle. Compact scanning keeps visible controls and groups scanned pages under their site, with a detailed scanning option in Settings.
- The project stores the accumulated catalog and can reopen an object's recorded page when an action needs it.
- Recording keeps the actions captured before a browser closes and can replay the resulting draft in a fresh browser session.
- One settings window groups browser, scan, appearance and project preferences. Test editors offer a catalog action panel and Python completion for action names, object names and parameters.

## 0.4.1

- Web scanning focuses on actionable and readable controls and uses HTML identifiers for unnamed targets and variable names.
- Live scanning tracks updated and removed elements while preserving catalog references.
- Web operations scroll to the verified target and show a thin yellow outline before acting. Positional selectors require matching element details.

## 0.4.0

- Web-first capture workspace with browser settings and type-specific object controls.
- Page and dialog object hierarchy, ASCII Python aliases, and drag-to-reorder with an insertion line.
- Editable recording drafts with recorded waits, isolated replay, and optional Python export.
- Thin yellow outlines when showing objects or applying web actions.

## 0.3.0

- Object Studio-inspired frameless shell with integrated window controls.
- Objects open at startup, with live capture and click-to-pick available without a project.
- Filterable object list and table, separate summary, properties, selector and action views.
- Tests, export, execution history and help remain available inside the same window.

## 0.2.0

- Turkish guided project, test and target-inspection flows.
- Task-specific step forms and automatic browser setup for the first captured web step.
- Noto Sans typography, saved appearance settings, and resizable Object Studio-inspired panels.

## 0.1.0

- Windows Qt IDE, portable workspace and structured or Python tests.
- Live web and Windows inspectors, object persistence, step authoring and reports.
- Screen capture, multiscale and temporal matching, audio measurements, color assertions and native fixtures.
- CLI suites, breakpoint controls, diagnostics and portable packaging.
