import ctypes
import sys
import uuid

NAME = "60d0e559-52f8-4fa2-bbce-acdb34a8ec01"
SOURCE = "c60ac5fe-252a-478f-a0ef-bc8fa5f7cad3"
VIDEO = "8ac3587a-4ae7-42d8-99e0-0a6013eef90f"
VERSION, RELEASE, READ_TEXT, WRITE_ID = 0x20070, 2, 13, 24
CONSENT = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\webcam"


def identity(text):
    return (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


def call(pointer, slot, *values):
    table = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    kinds = [type(value) if isinstance(value, ctypes._SimpleCData) else ctypes.c_void_p for value in values]
    return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *kinds)(table[slot])(pointer, *values)


def camera_name(device, memory):
    text, size = ctypes.c_void_p(), ctypes.c_uint32()
    if call(device, READ_TEXT, identity(NAME), ctypes.byref(text), ctypes.byref(size)) < 0 or not text.value:
        return ""
    try:
        return ctypes.wstring_at(text.value, size.value)
    finally:
        memory.CoTaskMemFree(text)


def cameras():
    if sys.platform != "win32":
        return []
    try:
        base, media, memory = ctypes.WinDLL("mfplat"), ctypes.WinDLL("mf"), ctypes.WinDLL("ole32")
    except OSError:
        return []
    memory.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    if base.MFStartup(VERSION, 0) < 0:
        return []
    wanted, found, count = ctypes.c_void_p(), ctypes.POINTER(ctypes.c_void_p)(), ctypes.c_uint32()
    names = []
    try:
        if base.MFCreateAttributes(ctypes.byref(wanted), 1) < 0:
            return []
        if call(wanted, WRITE_ID, identity(SOURCE), identity(VIDEO)) >= 0 and media.MFEnumDeviceSources(wanted, ctypes.byref(found), ctypes.byref(count)) >= 0:
            for index in range(count.value):
                device = ctypes.c_void_p(found[index])
                names.append(camera_name(device, memory))
                call(device, RELEASE)
            memory.CoTaskMemFree(ctypes.cast(found, ctypes.c_void_p))
    finally:
        if wanted.value:
            call(wanted, RELEASE)
        base.MFShutdown()
    return names


def allowed():
    if sys.platform != "win32":
        return True
    import winreg
    for root, key in ((winreg.HKEY_LOCAL_MACHINE, CONSENT), (winreg.HKEY_CURRENT_USER, CONSENT), (winreg.HKEY_CURRENT_USER, CONSENT + r"\NonPackaged")):
        try:
            with winreg.OpenKey(root, key) as entry:
                if winreg.QueryValueEx(entry, "Value")[0] == "Deny":
                    return False
        except OSError:
            continue
    return True
