# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""Asking for a plugin, and watching it being written.

Two boxes, one task. The prompt box is modal -- it is the whole ask,
and what it writes is validated before anything starts. The tracking
window is not: the orchestrator and the coder work in a background
thread, and the human keeps the session while they do. It shows what
each of them said, and it pauses for the human twice -- once when the
orchestrator asks a question the prompt does not decide, once to
approve or edit the specification before the coder starts. At the end
it says one of two things: the plugin is loaded, with the editor and
the manager one click away, or the refusal that stopped it, with the
reason in words.

The job itself lives in `plugin_coding` and emits its lines and its
pauses as Qt signals, so the worker thread never touches a widget:
the window updates on the GUI thread, the way the agent panel's
transcript does.
"""

import threading

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QTextEdit,
                               QVBoxLayout, QWidget)

from imasviz.Viz_API import QVizClosableWindow
from imasviz.VizPlugins.plugin_coding import PluginCodingJob


class QVizPluginPromptDialog(QDialog):
    """One prompt for a plugin to be written."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Create a plugin with the agent')
        self.resize(560, 420)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            'Describe the plugin in one or two sentences: what it does '
            'and the IDS it answers. The orchestrator and the coder '
            'work in the background and write it into your own plugins '
            'folder; this window stays open while they do.'))
        self.promptEdit = QTextEdit()
        self.promptEdit.setPlaceholderText(
            'For example: draw the flux loop fluxes of magnetics as a '
            'single figure, one trace per loop.')
        layout.addWidget(self.promptEdit, 1)
        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton('Cancel')
        cancel.clicked.connect(self.reject)
        create = QPushButton('Write this plugin')
        create.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(create)
        layout.addLayout(buttons)

    def promptText(self):
        return self.promptEdit.toPlainText().strip()


class QVizPluginCodingWindow(QVizClosableWindow, QWidget):
    """The background task, on screen: running, loaded, or refused."""

    def __init__(self, parent=None, apiOf=None, watcher=None,
                 dispatcher=None, llm=None, orchestrator_llm=None):
        QVizClosableWindow.__init__(self)
        super(QVizClosableWindow, self).__init__(parent)
        self._apiOf = apiOf
        self._watcher = watcher
        self._dispatcher = dispatcher
        self._llm = llm
        self._orchestrator_llm = orchestrator_llm
        self._job = None
        self._thread = None
        self._result = None
        # A plain QWidget parented on the main window is a child window: it
        # is painted at (0, 0) inside the client area, over the left dock
        # panel, with no frame the window manager can move. The Window flag
        # makes it a top-level window of its own, parent kept, so `show()`
        # and `raise_()` in `openPluginCoding` mean what they say.
        self.setWindowFlags(Qt.Window | Qt.WindowMinMaxButtonsHint
                            | Qt.WindowCloseButtonHint)
        self.setWindowTitle('Writing a plugin')
        self.resize(640, 480)
        layout = QVBoxLayout(self)

        self.stateLabel = QLabel('Idle.')
        self.stateLabel.setWordWrap(True)
        layout.addWidget(self.stateLabel)

        self.transcript = QTextEdit()
        self.transcript.setReadOnly(True)
        layout.addWidget(self.transcript, 1)

        # The two pauses for the human, hidden until the job asks.
        self.answerSection = QWidget()
        answerLayout = QVBoxLayout(self.answerSection)
        self.answerLabel = QLabel()
        self.answerLabel.setWordWrap(True)
        answerLayout.addWidget(self.answerLabel)
        self.answerEdit = QTextEdit()
        self.answerEdit.setMaximumHeight(90)
        answerLayout.addWidget(self.answerEdit)
        self.answerButton = QPushButton('Answer the orchestrator')
        self.answerButton.clicked.connect(self._submitAnswer)
        answerLayout.addWidget(self.answerButton)
        layout.addWidget(self.answerSection)
        self.answerSection.hide()

        self.specSection = QWidget()
        specLayout = QVBoxLayout(self.specSection)
        specLayout.addWidget(QLabel(
            'The specification the coder will follow. Edit it if '
            'needed, then approve it.'))
        form = QFormLayout()
        self.specName = QLineEdit()
        form.addRow('Plugin (class):', self.specName)
        self.specIds = QLineEdit()
        form.addRow('IDS:', self.specIds)
        self.specMenuTitle = QLineEdit()
        form.addRow('Menu title:', self.specMenuTitle)
        self.specDescription = QTextEdit()
        self.specDescription.setMaximumHeight(60)
        form.addRow('Description:', self.specDescription)
        self.specBehaviour = QTextEdit()
        self.specBehaviour.setMaximumHeight(60)
        form.addRow('Behaviour:', self.specBehaviour)
        self.specScope = QLineEdit()
        self.specScope.setPlaceholderText('ids, node, case or app')
        form.addRow('Scope:', self.specScope)
        self.specActions = QTextEdit()
        self.specActions.setMaximumHeight(90)
        self.specActions.setPlaceholderText(
            'One line per action: key | label | behaviour')
        form.addRow('Actions:', self.specActions)
        specLayout.addLayout(form)
        self.approveButton = QPushButton('Approve the specification')
        self.approveButton.clicked.connect(self._submitSpec)
        specLayout.addWidget(self.approveButton)
        layout.addWidget(self.specSection)
        self.specSection.hide()

        buttons = QHBoxLayout()
        self.stopButton = QPushButton('Stop')
        self.stopButton.clicked.connect(self._onStop)
        self.stopButton.setEnabled(False)
        self.editorButton = QPushButton('Open the editor')
        self.editorButton.clicked.connect(self._openEditor)
        self.editorButton.setEnabled(False)
        self.managerButton = QPushButton('Open the plugins window')
        self.managerButton.clicked.connect(self._openManager)
        self.managerButton.setEnabled(False)
        buttons.addStretch()
        buttons.addWidget(self.stopButton)
        buttons.addWidget(self.editorButton)
        buttons.addWidget(self.managerButton)
        layout.addLayout(buttons)

    # -- starting -------------------------------------------------------------

    def start(self, prompt):
        """Start one task in the background. False when one is running."""
        if self._thread is not None and self._thread.is_alive():
            self._append('REFUSAL: a plugin is already being written; '
                         'wait for it or stop it first.')
            return False
        if not prompt:
            self._append('REFUSAL: no prompt was given.')
            return False
        self._result = None
        self.transcript.clear()
        self._hideSections()
        self.stateLabel.setText('Writing in the background...')
        self.stopButton.setEnabled(True)
        self.editorButton.setEnabled(False)
        self.managerButton.setEnabled(False)
        self._append('Prompt: %s' % prompt)
        coder = self._llm or _defaultLLM()
        orchestrator = self._orchestrator_llm
        if orchestrator is None:
            # One injected client serves both roles (tests); only a
            # window built with none takes the orchestrator's own
            # model line from the preferences.
            orchestrator = (self._llm if self._llm is not None
                            else _defaultOrchestratorLLM())
        job = PluginCodingJob(coder, orchestrator_llm=orchestrator,
                              dispatcher=self._dispatcher,
                              watcherOf=lambda: self._watcher,
                              apiOf=self._apiOf)
        self._job = job
        job.line.connect(self._append)
        job.finished.connect(self._onFinished)
        job.clarify.connect(self._onClarify)
        job.specReview.connect(self._onSpecReview)
        self._thread = threading.Thread(target=self._runJob,
                                        args=(job, prompt), daemon=True)
        self._thread.start()
        return True

    def _runJob(self, job, prompt):
        # run() answers a refusal twice: through `finished`, which is what
        # this window reads, and by raising. The raise is for a caller on
        # its own thread; here the signal already said it, so it is
        # swallowed rather than left as an unhandled thread exception.
        try:
            job.run(prompt)
        except Exception:
            pass

    def _onStop(self):
        if self._job is not None:
            self._job.stop()

    # -- the two pauses for the human ------------------------------------------

    def _hideSections(self):
        self.answerSection.hide()
        self.specSection.hide()

    def _onClarify(self, question):
        self._hideSections()
        self.answerLabel.setText(question)
        self.answerEdit.clear()
        self.answerSection.show()
        self.stateLabel.setText('Waiting for your answer...')
        self.answerEdit.setFocus()

    def _submitAnswer(self):
        if self._job is None:
            return
        text = self.answerEdit.toPlainText().strip()
        if not text:
            return
        self._hideSections()
        self.stateLabel.setText('Writing in the background...')
        self._job.submitAnswer(text)

    def _onSpecReview(self, spec):
        self._hideSections()
        self.specName.setText(spec.get('className', ''))
        self.specIds.setText(spec.get('ids', ''))
        self.specMenuTitle.setText(spec.get('menuTitle', ''))
        self.specDescription.setPlainText(spec.get('description', ''))
        self.specBehaviour.setPlainText(spec.get('behaviour', ''))
        self.specScope.setText(spec.get('scope', 'ids'))
        self.specActions.setPlainText('\n'.join(
            '%s | %s | %s' % (action['key'], action['label'],
                              action.get('behaviour', ''))
            for action in spec.get('actions') or []))
        self.specSection.show()
        self.stateLabel.setText(
            '<b>Review the specification</b> before the coder starts.')
        self.specName.setFocus()

    def _submitSpec(self):
        if self._job is None:
            return
        self._hideSections()
        self.stateLabel.setText('Writing in the background...')
        actions = []
        for line in self.specActions.toPlainText().splitlines():
            parts = [part.strip() for part in line.split('|')]
            if len(parts) != 3 or not parts[0]:
                continue
            try:
                key = int(parts[0])
            except ValueError:
                continue
            actions.append({'key': key, 'label': parts[1],
                            'behaviour': parts[2]})
        self._job.submitSpec({
            'className': self.specName.text(),
            'ids': self.specIds.text(),
            'menuTitle': self.specMenuTitle.text(),
            'description': self.specDescription.toPlainText(),
            'behaviour': self.specBehaviour.toPlainText(),
            'scope': self.specScope.text(),
            'actions': actions,
        })

    # -- what the job says ------------------------------------------------------

    def _append(self, text):
        self.transcript.append(text)

    def _onFinished(self, result):
        self._thread = None
        self._job = None
        self._hideSections()
        self.stopButton.setEnabled(False)
        if result and result.get('ok'):
            self._result = result
            source = result['source']
            self.stateLabel.setText(
                '<b>%s</b> is loaded in <code>%s</code>. It is offered '
                'on the <b>%s</b> IDS from now on; test it from the '
                'Plugins menu, then change it in the editor if it needs '
                'work.' % (source.name, source.folder,
                           result['spec']['ids']))
            self.editorButton.setEnabled(True)
            self.managerButton.setEnabled(True)
        else:
            self.stateLabel.setText(
                '<b>Not written:</b> %s'
                % ((result or {}).get('error') or 'the job ended'))

    # -- the human's next step ---------------------------------------------------

    def _openEditor(self):
        if self._result is None:
            return None
        from imasviz.VizPlugins.QVizPluginCatalog import openEditor
        return openEditor(self._result['source'], parent=self)

    def _openManager(self):
        from imasviz.VizPlugins.QVizPluginManager import QVizPluginManager
        manager = QVizPluginManager(
            self, apiOf=self._apiOf, watcher=self._watcher)
        manager.show()
        return manager


def _defaultLLM():
    """The session's LLM: the preferences, like the in-app agent."""
    from imasviz.VizAgent.llm_client import LLMClient
    return LLMClient()


def _defaultOrchestratorLLM():
    """The orchestrator's LLM: the shared endpoint, its own model line.

    An empty ``AgentOrchestratorLLMModel`` falls back through
    ``LLMClient`` to the coder's model, so the line only costs
    something when a different model is wanted.
    """
    from imasviz.VizAgent.llm_client import LLMClient
    from imasviz.VizUtils import QVizPreferences
    return LLMClient(
        model=QVizPreferences.AgentOrchestratorLLMModel or None)
