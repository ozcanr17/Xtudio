# Architecture

The Qt shell edits project files through `app.projects.project`. The same model and format drive the CLI and GUI. Tests store steps as JSON or use a separate Python entry point. Each project owns its paths, stable resource IDs, and run outputs.

`automation.actions` defines the step catalog. `automation.runner` resolves variables, executes actions and emits events and reports. The desktop UI starts separate processes for execution and interactive inspection. The Inspector backend owns Playwright and UI Automation lifecycles and exchanges local JSON messages through standard input and output. Browser, vision and Windows dependencies load on first use.

`automation.operations` maps object types to the operations shown in every editor. `automation.names` assigns stable code names, `automation.script` converts steps to code and back, and `automation.objects` exposes the same names to Python tests. `app.browser.browser_session` turns Studio settings into one session description. The Inspector, draft playback and the test runner all pass it to `automation.web.Web`; the runner receives it through `RPA_STUDIO_WEB_SESSION`.

`app.language.tr` translates visible text. Turkish is the source and `app/english.json` holds the English forms. `main.py` passes the chosen language to every child process through `RPA_STUDIO_LANGUAGE`; the CLI reads the same variable. Code names come from the Turkish labels, so they never depend on the language.

The GUI shares the Run/Debug selection and preview with the CLI. Engines use fresh locator resolution and require uniqueness for actions. Images and stored regions use physical screen coordinates unless the editor identifies another coordinate space.

`automation.browser_host` starts the kept browser as a detached Chrome or Edge and stores its address, so the next run process can attach to the same window. With the "own" connection it reads the address of the browser the user already opened and never closes it.

`app.projects.schedules` stores plans in the project's `.studio/schedules.json`. `python -m app.scheduled <project> <plan>` runs one plan; the in-app timer and Windows Task Scheduler (`app.projects.windows_tasks`) both call it.

## Decisions

- The target is Windows x64 with CPython and Qt Widgets through PySide6 Essentials. GUI dependencies are optional for CLI-only runs.
- Playwright drives an installed Chrome or Edge. Launching Xtudio never downloads browsers or packages.
- OpenCV headless and MSS handle visual matching and capture. UI Automation goes through pywinauto.
- UI tests run sequentially. Retrying an action that may have side effects requires explicit opt-in.
- Project Python is trusted user code and has the permissions of the current account.

## Third-party material

Fonts in `app/assets/fonts` ship with their license files. Interface icons are [Uicons by Flaticon](https://www.flaticon.com/uicons); the Flaticon license asks for this credit and is kept in `app/assets/icons/UICONS-LICENSE.txt`. RPA Studio, Object Studio and OculiX were studied as references for matching, catalog identity and API shape; none of their source code is included.
