# Reuse analysis

- RPA Studio local snapshot: Desktop/workspace. GitHub source: ozcanr17/rpa-studio, observed at ca55b1d9. Reviewed its compat/sikuli.py, feature_matcher.py, platform, runner and packaging layout. It combines template and feature matching, DPI scales, screen capture, and pause support. Its package declares Proprietary, while the README has an MIT badge without a license file. The matching algorithm patterns informed the new engine; the distribution does not incorporate this source.
- Object Studio local checkout: Desktop/object_studio, observed at 6838cbc. GPL-3.0. Reviewed catalog identity, metadata, scope and Windows inspection. RPA Studio X implements the shared concepts independently and imports data through its own project format.
- OculiX local source: Desktop/oculix. Pattern/Region/Match guide the API shape. The distribution has no Java runtime or dependency on a legacy workspace.
- The attached SVG is the reference for tool placement, panel proportions, and the compact dark theme. Demo content is created at runtime from the selected project.
- For 0.2.0 the user's Object Studio screenshot and local Object Studio appearance settings informed the Turkish task flow, mint-accented dark theme, 1280 × 720 initial geometry, and Noto Sans typography. The original Noto Sans font files are bundled with their SIL Open Font License under `app/assets/fonts`.
