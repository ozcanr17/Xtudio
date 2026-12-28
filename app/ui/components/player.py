import tempfile
import time
from pathlib import Path

from automation.hearing import RATE, write_sound


class Player:
    def __init__(self):
        self.folder, self.began, self.length, self.level, self.held = None, None, 0, 1, None

    def play(self, samples, lift=True, start=0):
        import winsound
        self.stop()
        self.folder = self.folder or tempfile.TemporaryDirectory(prefix="rpa-sound-", ignore_cleanup_errors=True)
        path = Path(self.folder.name) / "ses.wav"
        write_sound(path, samples, lift, self.level, int(start * RATE))
        winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        self.began, self.length, self.held = time.perf_counter() - start, len(samples) / RATE, (samples, lift)

    def tune(self, level):
        self.level, place = level, self.place()
        if place is not None:
            self.play(*self.held, start=place)

    def stop(self):
        if self.began is not None:
            import winsound
            winsound.PlaySound(None, 0)
            self.began = None

    def place(self):
        return None if self.began is None or time.perf_counter() - self.began >= self.length else time.perf_counter() - self.began
