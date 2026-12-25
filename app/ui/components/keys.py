from PySide6.QtCore import QTranslator
from PySide6.QtGui import QKeySequence


class KeyNames(QTranslator):
    def translate(self, context, source, disambiguation=None, count=-1):
        return source if context == "QShortcut" else None

    def isEmpty(self):
        return False


def key_text(keys):
    return QKeySequence(keys).toString(QKeySequence.SequenceFormat.PortableText)
