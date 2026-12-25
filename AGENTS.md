# RPA Studio X

Keep the desktop UI separate from project storage and the automation runtime.
Use readable UTF-8 JSON, relative resource paths and stable IDs. Preserve compatibility with existing project documents.
Development dependencies may be prepared online. Launchers and test execution never install dependencies.
Treat sibling projects as read-only reference material. Record reuse decisions and test evidence under docs/.
Run `python -m unittest discover -s tests -v` after changes. Run the dependency-backed and interactive checks when their prerequisites are available.
Use the user-journey and verification checklists in `agent-kit/.agents/skills/` for changes to inspector workflows and releases. Store project-specific evidence and handoff notes in `docs/`.
