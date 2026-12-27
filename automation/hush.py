import sys
import threading

from app.bootstrap import prepare

prepare()

import psutil

PACE, LIMIT = .5, 600
WINDOW, IMAGE_BUTTON = "Chrome_WidgetWin_1", "ImageButton"
NOTICES = ("InfoBar", "BubbleFrameView")
PASSED = {"InfoBarContainerView"}
PAGES = {"MultiContentsView", "ContentsWebView", "Chrome_RenderWidgetHostHWND", "TabStrip", "EdgeTabStripRegionView", "ToolbarView", "EdgeToolbarView"}
DOCUMENT = 50030

def owner_of(port):
    return next((item.pid for item in psutil.net_connections("tcp") if item.laddr and item.laddr.port == port and item.status == psutil.CONN_LISTEN), None)

def windows_of(process):
    import win32gui
    import win32process

    found = []

    def look(handle, _):
        if win32gui.IsWindowVisible(handle) and win32gui.GetClassName(handle) == WINDOW and win32process.GetWindowThreadProcessId(handle)[1] == process:
            found.append(handle)
        return True

    win32gui.EnumWindows(look, None)
    return found

class Hush:
    def __init__(self):
        from pywinauto.uia_defines import IUIA
        self.tools = IUIA()
        self.walker = self.tools.iuia.RawViewWalker

    def children(self, element):
        child = self.walker.GetFirstChildElement(element)
        while child:
            yield child
            child = self.walker.GetNextSiblingElement(child)

    def walk(self, element, enter):
        waiting, seen = [element], 0
        while waiting and seen < LIMIT:
            current, seen = waiting.pop(), seen + 1
            yield current
            if enter(current):
                waiting.extend(self.children(current))

    @staticmethod
    def notice(element):
        name = element.CurrentClassName or ""
        return name not in PASSED and any(part in name for part in NOTICES)

    def entered(self, element):
        return not self.notice(element) and element.CurrentClassName not in PAGES and element.CurrentControlType != DOCUMENT

    def close(self, notice):
        from pywinauto.uia_defines import get_elem_interface

        for element in self.walk(notice, lambda item: item.CurrentControlType != DOCUMENT):
            if element.CurrentClassName == IMAGE_BUTTON:
                get_elem_interface(element, "Invoke").Invoke()
                return True
        return False

    def sweep(self, process):
        closed = 0
        for handle in windows_of(process):
            try:
                notices = [element for element in self.walk(self.tools.iuia.ElementFromHandle(handle), self.entered) if self.notice(element)]
                closed += sum(map(self.close, notices))
            except Exception:
                continue
        return closed

def main(port):
    over = threading.Event()
    threading.Thread(target=lambda: (sys.stdin.read(), over.set()), daemon=True).start()
    process, hush = owner_of(port), Hush()
    while process and psutil.pid_exists(process) and not over.wait(PACE):
        hush.sweep(process)

if __name__ == "__main__":
    main(int(sys.argv[1]))
