import re

from app.language import tr
from .errors import AutomationError

NAMED = {"Enter": "ENTER", "Tab": "TAB", "Escape": "ESC", "Space": "SPACE", "Backspace": "BACKSPACE", "Delete": "DELETE", "Insert": "INSERT",
         "Home": "HOME", "End": "END", "PageUp": "PGUP", "PageDown": "PGDN", "ArrowUp": "UP", "ArrowDown": "DOWN", "ArrowLeft": "LEFT",
         "ArrowRight": "RIGHT", "PrintScreen": "PRTSC", "Pause": "PAUSE", "CapsLock": "CAPSLOCK", **{f"F{number}": f"F{number}" for number in range(1, 25)}}
MODIFIERS = {"Control": "VK_CONTROL", "Shift": "VK_SHIFT", "Alt": "VK_MENU", "Meta": "VK_LWIN"}
SHOWN = {"Control": "Ctrl", "Meta": "Win", "Escape": "Esc", "PageUp": "Page Up", "PageDown": "Page Down", "ArrowUp": "\u2191",
         "ArrowDown": "\u2193", "ArrowLeft": "\u2190", "ArrowRight": "\u2192", "PrintScreen": "Print Screen", "CapsLock": "Caps Lock"}
SPECIAL = set("+^%~(){}[]")
COMBINATION = re.compile(rf"((?:(?:{'|'.join(MODIFIERS)})\+)*)(.+)", re.DOTALL)


JOINED = re.compile(rf"(?:{'|'.join(MODIFIERS)})\+")


def split_keys(keys):
    found = COMBINATION.fullmatch(str(keys))
    if not found or found[2] not in NAMED and found[2] not in MODIFIERS and len(found[2]) != 1:
        return None
    return [part for part in found[1].split("+") if part], found[2]


def windows_keys(keys):
    found = split_keys(keys)
    if found is None:
        if JOINED.match(str(keys)):
            raise unknown_keys(keys)
        return str(keys)
    held, last = found
    if last in MODIFIERS:
        press = f"{{{MODIFIERS[last]}}}"
    elif last in NAMED:
        press = f"{{{NAMED[last]}}}"
    else:
        last = last.lower() if held else last
        press = last if last not in SPECIAL else f"{{{last} down}}{{{last} up}}" if held else f"{{{last}}}"
    return "".join(f"{{{MODIFIERS[key]} down}}" for key in held) + press + "".join(f"{{{MODIFIERS[key]} up}}" for key in reversed(held))


def unknown_keys(keys):
    return AutomationError(tr("“{}” diye bir tuş yok. Tuşu listeden seç veya klavyede bas.", keys))


def lone_letter(keys):
    text = str(keys)
    return len(text) == 1 and ord(text) > 126


def page_keys(keys):
    found = split_keys(keys)
    if found is None or not found[0] or "Shift" in found[0] or len(found[1]) != 1:
        return str(keys)
    return "+".join((*found[0], found[1].lower()))


def shown_keys(keys):
    found = split_keys(keys)
    return " + ".join(SHOWN.get(part, part) for part in (*found[0], found[1])) if found else str(keys)
