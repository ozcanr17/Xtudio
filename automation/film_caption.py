import ctypes
import struct
from ctypes import wintypes

FONT, GROUND, INK = "Segoe UI Semibold", (33, 25, 22, 255), 0xF2EDEA
CENTERED, SMOOTH = 0x1 | 0x4 | 0x20 | 0x800 | 0x8000, 4


def band_of(width):
    return max(32, width // 36) // 2 * 2


def drawn(text, width, height):
    import numpy as np
    strip = np.empty((height, width, 4), np.uint8)
    strip[:] = GROUND
    if not text:
        return strip
    gdi, user = ctypes.WinDLL("gdi32"), ctypes.WinDLL("user32")
    for call in (gdi.CreateCompatibleDC, gdi.CreateDIBSection, gdi.CreateFontW, gdi.SelectObject):
        call.restype = wintypes.HANDLE
    place, area = ctypes.c_void_p(), wintypes.RECT(height, 0, width - height, height)
    header = struct.pack("<IiiHHIIiiII", 40, width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
    page = wintypes.HANDLE(gdi.CreateCompatibleDC(None))
    sheet = wintypes.HANDLE(gdi.CreateDIBSection(page, header, 0, ctypes.byref(place), None, 0))
    font = wintypes.HANDLE(gdi.CreateFontW(-round(height * .5), 0, 0, 0, 600, 0, 0, 0, 1, 0, 0, SMOOTH, 0, FONT))
    former = [wintypes.HANDLE(gdi.SelectObject(page, item)) for item in (sheet, font)]
    try:
        inner = np.ctypeslib.as_array(ctypes.cast(place, ctypes.POINTER(ctypes.c_ubyte)), (height, width, 4))
        inner[:] = GROUND
        gdi.SetBkMode(page, 1)
        gdi.SetTextColor(page, INK)
        user.DrawTextW(page, text, -1, ctypes.byref(area), CENTERED)
        gdi.GdiFlush()
        strip[:] = inner
    finally:
        for item in former:
            gdi.SelectObject(page, item)
        for item in (font, sheet):
            gdi.DeleteObject(item)
        gdi.DeleteDC(page)
    return strip
