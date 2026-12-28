import ctypes
import threading
from ctypes import wintypes
from functools import lru_cache

from app.language import tr
from .errors import ComputerError

BROWSER, CODED = "browser", "tarayici"
DEVICE, PROCESS_LOOPBACK, WITH_CHILDREN, BLOB, PATIENCE = "VAD\\Process_Loopback", 1, 0, 65, 5


class Target(ctypes.Structure):
    _fields_ = [("kind", ctypes.c_int), ("process", wintypes.DWORD), ("mode", ctypes.c_int)]


class Variant(ctypes.Structure):
    _fields_ = [("kind", ctypes.c_ushort), ("spare", ctypes.c_ushort * 3), ("size", ctypes.c_ulong), ("data", ctypes.c_void_p)]


@lru_cache(maxsize=1)
def interfaces():
    from comtypes import COMMETHOD, GUID, HRESULT, COMObject, IUnknown

    class Agile(IUnknown):
        _iid_ = GUID("{94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90}")
        _methods_ = ()

    class Operation(IUnknown):
        _iid_ = GUID("{72A22D78-CDE4-431D-B8CC-843A71199B6D}")
        _methods_ = (COMMETHOD([], HRESULT, "GetActivateResult", (["out"], ctypes.POINTER(HRESULT), "result"), (["out"], ctypes.POINTER(ctypes.POINTER(IUnknown)), "face")),)

    class Handler(IUnknown):
        _iid_ = GUID("{41D949AB-9862-444A-80F6-C261334DA5EB}")
        _methods_ = (COMMETHOD([], HRESULT, "ActivateCompleted", (["in"], ctypes.POINTER(Operation), "operation")),)

    class Waiter(COMObject):
        _com_interfaces_ = [Handler, Agile]

        def __init__(self):
            super().__init__()
            self.ready = threading.Event()

        def ActivateCompleted(self, *_):
            self.ready.set()
            return 0

    return Operation, Handler, Waiter


def app_client(process):
    from comtypes import GUID, HRESULT
    from pycaw.api.audioclient import IAudioClient
    kind, handler, waiter = interfaces()
    target = Target(PROCESS_LOOPBACK, process, WITH_CHILDREN)
    given = Variant(BLOB, (0, 0, 0), ctypes.sizeof(target), ctypes.cast(ctypes.pointer(target), ctypes.c_void_p))
    waiting, operation = waiter(), ctypes.POINTER(kind)()
    activate = ctypes.windll.mmdevapi.ActivateAudioInterfaceAsync
    activate.restype, activate.argtypes = HRESULT, [wintypes.LPCWSTR, ctypes.POINTER(GUID), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    answer = waiting.QueryInterface(handler)
    activate(DEVICE, ctypes.byref(IAudioClient._iid_), ctypes.byref(given), ctypes.cast(answer, ctypes.c_void_p), ctypes.byref(operation))
    if not waiting.ready.wait(PATIENCE):
        raise ComputerError("Application sound did not open.")
    result, face = operation.GetActivateResult()
    if result:
        raise ComputerError(f"Application sound did not open: {result}")
    return face.QueryInterface(IAudioClient)


def shown_app(process):
    return tr("Testin tarayıcısı") if process == BROWSER else str(process)


class Family:
    def __init__(self, process, owners=tuple):
        self.process, self.owners, self.parents = process, owners, {}

    def matching(self):
        import psutil
        if self.process == BROWSER:
            return {owner for owner in self.owners() if owner and psutil.pid_exists(owner)}
        if isinstance(self.process, int):
            return {self.process} if psutil.pid_exists(self.process) else set()
        wanted = str(self.process).casefold()
        return {entry.pid for entry in psutil.process_iter(["name"]) if (entry.info["name"] or "").casefold() == wanted}

    def parent(self, process):
        import psutil
        if process not in self.parents:
            try:
                self.parents[process] = psutil.Process(process).ppid()
            except psutil.Error:
                return None
        return self.parents[process]

    def heads(self):
        found = self.matching()
        self.parents = {process: parent for process, parent in self.parents.items() if process in found}
        return {process for process in found if self.parent(process) not in found}

    def members(self):
        import psutil
        found = self.matching()
        for head in tuple(found) if self.process == BROWSER else ():
            try:
                found.update(child.pid for child in psutil.Process(head).children(recursive=True))
            except psutil.Error:
                continue
        return found
