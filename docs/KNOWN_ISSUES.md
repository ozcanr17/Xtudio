# Known issues and boundaries

- Windows UI Automation coverage depends on the control provider and Windows integrity level. Native recording currently captures pointer interactions against the selected window. Web recording captures common DOM events. Arbitrary application input, cross-navigation clicks, context-specific gestures, and every tab transition are outside the verified recording coverage.
- HTML media audio measurement requires a capturable audio or video element in Chromium. Web Audio-only pages, protected streams, and cross-origin restrictions can require a Windows audio session measurement. With no Windows render endpoint, endpoint measurement reports that condition. Windows session attribution is scoped to the default render device.
- "Ask me" for alerts, permissions and downloads needs a visible browser. While a page alert is open the running step waits until its timeout. Headless runs dismiss, deny and save instead.
- Container objects have no close-dialog or read-all-values operation. Code cannot be laid out with extra line spacing because the Qt plain text editor does not support it.
- The user guide, the sample pages and project content are not translated. Names already saved in a catalog keep the language they were created in.
- Closed Shadow DOM and custom drawing require visual targets. A supplied viewport origin is required when mapping browser CSS coordinates to physical screen regions.
- Physical webcams and headless hardware devices were unavailable for dedicated validation. Motion matching was verified with a locally generated video containing movement, noise and JPEG compression.
- Screen text can only be read in languages installed in Windows, and very small or decorated text can be misread. OCR accuracy, Windows 10 clean-machine launch, independent multi-monitor/mixed-DPI hardware, and arbitrary third-party applications still require environment-specific validation.
- Working in the user's own Chrome needs Chrome 144 or newer with remote debugging allowed at `chrome://inspect/#remote-debugging`. Chrome asks for permission at every connection and shows its own automation notice. This was verified with a separate Chrome profile.
- Sites can recognise an automated browser and refuse sign-in or ask for extra verification. Xtudio does not hide the automation.
- A plan that runs while Xtudio is closed is registered on one computer. After moving the project or the Xtudio folder, save the plan again. The computer must be on and the user signed in. Registration was checked with a simulated `schtasks`, not with a real scheduled task.
- Suites run sequentially. Debugging supports breakpoints, pause, continue and step over. General Python line debugging and parallel suite scheduling remain outside this increment.
- The previous RPA Studio matcher was used as a design reference. The license metadata conflict prevented direct redistribution, and a comparative benchmark against that engine was not performed.
