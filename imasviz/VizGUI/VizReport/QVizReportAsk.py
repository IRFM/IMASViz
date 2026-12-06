# Copyright holders : Commissariat à l'Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""What the application asks before it writes a report: a name, and the words.

Every report gesture of the application takes those two from a caller who is
not in front of a screen -- the agent, the page, the line -- and answers a
default for the first and nothing for the second. A hand making the same
gesture has both to give, and the second is the half that makes a report a
report: the page can list what was read, only the reader can say what it
shows.

Nothing else is asked. Which window, which case, which quantities -- the
gesture already knows them, from the window the click happened on. Asking the
user to name a figure key they never typed would be the GUI version of a
prompt, which is the thing this path exists to avoid.

The dialog is asked from a *menu*, and that is the one place a modal window is
legitimate here: ``QVizPluginCatalog.run`` takes a dialog down when the call
came from an agent, because a nested event loop on the GUI thread stops every
other surface of the session (the ``The GUI thread did not answer in 300 s``
refusal). A human at a menu is the one who answers it. So this class is never
built on an agentic path -- those paths carry their answers in their
arguments.
"""

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QLabel, QLineEdit,
                               QPlainTextEdit, QVBoxLayout)


class QVizReportAsk(QDialog):
    """The name of the page and the words to print under its title."""

    TITLE = 'Report'
    OK = 'Write it'
    NAME_HINT = 'a name for the page (optional -- the date names it otherwise)'
    COMMENT_HINT = ('your own words about these readings, printed under the '
                    'title and labelled as what was said, not measured')

    def __init__(self, what, parent=None):
        """
        Arguments:
            what (str) : what is about to be reported, in the words the user
                just read on the menu line -- the window and its key, or the
                case. Said here because the question "which one am I writing?"
                has to be answered before the answer, not in a page that came
                out of a click nobody can undo.

            parent (QWidget) : the window the gesture was made on, so the box
                sits on it and follows it.
        """
        super().__init__(parent)
        self.setWindowTitle(self.TITLE)

        self.what = QLabel(what, self)
        self.what.setWordWrap(True)

        self.nameEdit = QLineEdit(self)
        self.nameEdit.setPlaceholderText(self.NAME_HINT)

        self.commentEdit = QPlainTextEdit(self)
        self.commentEdit.setPlaceholderText(self.COMMENT_HINT)
        self.commentEdit.setMaximumHeight(180)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel,
                                   parent=self)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(self.OK)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self.what)
        layout.addWidget(self.nameEdit)
        layout.addWidget(self.commentEdit)
        layout.addWidget(buttons)
        self.resize(580, 340)

    def answers(self):
        """``(name, comment)`` as the hand left them, ``''`` for what was not given.

        The name is stripped because the writer strips it again and a page
        named ``' '`` is a page whose name is invisible; an empty name is the
        automatic one, and an empty comment is no block at all -- both are
        answers, not blanks to fill in.
        """
        return (self.nameEdit.text().strip(),
                self.commentEdit.toPlainText().strip())

    @classmethod
    def ask(cls, what, parent=None):
        """Ask, and answer the two words -- or ``None`` when the hand stopped.

        ``None`` is the cancel, and it is different from two empty strings: a
        cancel writes nothing, an empty answer writes a page with no name and
        no words. The caller has to tell those two apart, because only one of
        them puts a file on disk.
        """
        box = cls(what, parent)
        if box.exec() != QDialog.DialogCode.Accepted:
            return None
        return box.answers()
