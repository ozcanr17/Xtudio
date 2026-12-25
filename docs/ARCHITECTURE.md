# Architecture

The Qt shell edits project files through `app.project`. The same model and format drive the CLI and GUI. Tests store steps as JSON or use a separate Python entry point. Each project owns its paths, stable resource IDs, and run outputs.

`automation.actions` defines the step catalog. `automation.runner` resolves variables, executes actions and emits events and reports. The desktop UI starts separate processes for execution and interactive inspection. The Inspector backend owns Playwright and UI Automation lifecycles and exchanges local JSON messages through standard input and output. Browser, vision and Windows dependencies load on first use.

`automation.operations` maps object types to the operations shown in every editor. `automation.names` assigns stable code names, `automation.script` converts steps to code and back, and `automation.objects` exposes the same names to Python tests. `app.browser_session` turns Studio settings into one session description. The Inspector, draft playback and the test runner all pass it to `automation.web.Web`; the runner receives it through `RPA_STUDIO_WEB_SESSION`.

`app.language.tr` translates visible text. Turkish is the source and `app/english.json` holds the English forms. `main.py` passes the chosen language to every child process through `RPA_STUDIO_LANGUAGE`; the CLI reads the same variable. Code names come from the Turkish labels, so they never depend on the language.

The GUI shares the Run/Debug selection and preview with the CLI. Engines use fresh locator resolution and require uniqueness for actions. Images and stored regions use physical screen coordinates unless the editor identifies another coordinate space.
