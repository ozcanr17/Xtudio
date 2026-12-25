# Xtudio

- Keep the desktop UI (`app/ui`) separate from project storage (`app/projects`), browser services (`app/browser`) and the runtime (`automation`).
- Use readable UTF-8 JSON, relative resource paths and stable IDs. Existing project documents and `from automation import *` must keep working.
- Visible text is Turkish inside `tr()`, with its English form in `app/english.json`. Follow `docs/DESIGN.md` for new screens.
- Launchers and test execution never install dependencies. Development dependencies come from `scripts/setup_dev.bat`.
- Run `py -3.13 -m unittest discover -s tests` after changes. `RPA_STUDIO_TEST_HEADLESS=1` hides the browser. `tests/test_windows.py` uses the mouse and the real desktop.
