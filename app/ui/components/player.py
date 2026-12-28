import tempfile
import time
from pathlib import Path

from automation.hearing import RATE, write_sound


class Player:
    def __init__(self):
        self.folder, self.began, self.length = None, None, 0

    def play(self, samples, lift=True):
        import winsound
        self.stop()
        self.folder = self.folder or tempfile.TemporaryDirectory(prefix="rpa-sound-", ignore_cleanup_errors=True)
        path = Path(self.folder.name) / "ses.wav"
        write_sound(path, samples, lift)
        winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        self.began, self.length = time.perf_counter(), len(samples) / RATE

    def stop(self):
        if self.began is not None:
            import winsound
            winsound.PlaySound(None, 0)
            self.began = None

    def place(self):
        return None if self.began is None or time.perf_counter() - self.began >= self.length else time.perf_counter() - self.began
