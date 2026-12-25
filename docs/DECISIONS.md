# Decisions

- Target Windows x64 with CPython, Qt Widgets through PySide6 Essentials and a separate execution worker. GUI dependencies are optional for CLI-only runs.
- Use Playwright's embedded driver and reuse installed Chrome or Edge. The Studio launch path never downloads browsers.
- Use OpenCV headless and MSS for visual matching/capture, and UI Automation via pywinauto where target providers expose controls.
- Default automation projects to sequential UI execution. Use explicit opt-in for retries of actions that may have side effects.
- Run project Python as trusted user code only. GUI and CLI have the same OS permissions as the current account.
