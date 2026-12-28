from .app_sound import BROWSER


class FilmSound:
    def __init__(self, owners):
        from .hearing import Ear
        self.ear, self.place, self.gaps, self.lost = Ear(BROWSER, owners), 0, [], False

    def begin(self):
        self.place = self.ear.index()

    def rest(self):
        if not self.gaps or self.gaps[-1][1] is not None:
            self.gaps.append([self.ear.index(), None])

    def resume(self):
        if self.gaps and self.gaps[-1][1] is None:
            self.gaps[-1][1] = self.ear.index()

    def feed(self, writer):
        try:
            self.pour(writer)
        except Exception:
            self.lost = True

    def pour(self, writer):
        while not self.lost:
            end = min(self.ear.count, self.gaps[0][0]) if self.gaps else self.ear.count
            if end > self.place:
                writer.hear(self.ear.read(self.place, end))
                self.place = end
            if not self.gaps or self.place < self.gaps[0][0] or self.gaps[0][1] is None:
                return
            self.place = self.gaps.pop(0)[1]

    def close(self):
        self.ear.close()


def opened(owners):
    try:
        return FilmSound(owners)
    except Exception:
        return None
