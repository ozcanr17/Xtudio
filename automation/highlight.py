import os
import time

COLORS = {"yellow": "#FFC928", "orange": "#FF8A1F", "red": "#F23B3B", "green": "#22B35E", "blue": "#2F7BFF", "pink": "#F03FA0"}
DEFAULT_COLOR, DEFAULT_SECONDS = "yellow", 1.0
COLOR_VARIABLE, SECONDS_VARIABLE = "RPA_STUDIO_HIGHLIGHT_COLOR", "RPA_STUDIO_HIGHLIGHT_SECONDS"
FRAME, MARGIN = 3, 2
CLASS = "XtudioHighlight"


def color():
    return COLORS.get(os.environ.get(COLOR_VARIABLE, ""), COLORS[DEFAULT_COLOR])


def seconds():
    try:
        value = float(os.environ.get(SECONDS_VARIABLE, DEFAULT_SECONDS))
    except ValueError:
        return DEFAULT_SECONDS
    return min(10, max(.2, value))


def configure(name, duration):
    os.environ[COLOR_VARIABLE], os.environ[SECONDS_VARIABLE] = str(name), str(duration)


def shade(strength, base=None):
    base = base or color()
    channels = [int(base[index:index + 2], 16) for index in (1, 3, 5)]
    light = .55 * (1 - strength)
    dark = 1 - .3 * strength
    return tuple(round((channel + (255 - channel) * light) * dark) for channel in channels)


def strengths(scores):
    if len(scores) < 2:
        return [.5] * len(scores)
    low, high = min(scores), max(scores)
    if high - low < .001:
        return [.5] * len(scores)
    return [(score - low) / (high - low) for score in scores]


def border(bounds):
    left, top = bounds.x - MARGIN - FRAME, bounds.y - MARGIN - FRAME
    width, height = bounds.width + 2 * (MARGIN + FRAME), bounds.height + 2 * (MARGIN + FRAME)
    return ((left, top, width, FRAME), (left, top + height - FRAME, width, FRAME),
            (left, top + FRAME, FRAME, height - 2 * FRAME), (left + width - FRAME, top + FRAME, FRAME, height - 2 * FRAME))


def pieces(areas, fill):
    for bounds, strength in areas:
        tone = shade(strength)
        if fill:
            yield (bounds.x - MARGIN, bounds.y - MARGIN, bounds.width + 2 * MARGIN, bounds.height + 2 * MARGIN), tone, round(70 + 75 * strength)
        for part in border(bounds):
            yield part, tone, 255


def show(areas, *, fill=False, duration=None):
    import win32api
    import win32con
    import win32gui
    style = win32con.WS_EX_LAYERED | win32con.WS_EX_TRANSPARENT | win32con.WS_EX_TOPMOST | win32con.WS_EX_TOOLWINDOW | win32con.WS_EX_NOACTIVATE
    instance, windows, brushes, names = win32api.GetModuleHandle(None), [], [], []
    try:
        for index, ((x, y, width, height), tone, alpha) in enumerate(pieces(areas, fill)):
            definition = win32gui.WNDCLASS()
            definition.hInstance, definition.lpszClassName = instance, f"{CLASS}{time.monotonic_ns()}_{index}"
            definition.lpfnWndProc = win32gui.DefWindowProc
            brushes.append(win32gui.CreateSolidBrush(win32api.RGB(*tone)))
            definition.hbrBackground = brushes[-1]
            win32gui.RegisterClass(definition)
            names.append(definition.lpszClassName)
            window = win32gui.CreateWindowEx(style, definition.lpszClassName, None, win32con.WS_POPUP, x, y, width, height, 0, 0, instance, None)
            windows.append(window)
            win32gui.SetLayeredWindowAttributes(window, 0, alpha, win32con.LWA_ALPHA)
            win32gui.ShowWindow(window, win32con.SW_SHOWNOACTIVATE)
            win32gui.UpdateWindow(window)
        deadline = time.monotonic() + (seconds() if duration is None else duration)
        while time.monotonic() < deadline:
            win32gui.PumpWaitingMessages()
            time.sleep(.015)
    finally:
        for window in windows:
            win32gui.DestroyWindow(window)
        for name in names:
            win32gui.UnregisterClass(name, instance)
        for brush in brushes:
            try:
                win32gui.DeleteObject(brush)
            except win32gui.error:
                pass


def show_matches(hits, duration=None):
    show([(hit.region, strength) for hit, strength in zip(hits, strengths([hit.confidence for hit in hits]))], fill=True, duration=duration)
