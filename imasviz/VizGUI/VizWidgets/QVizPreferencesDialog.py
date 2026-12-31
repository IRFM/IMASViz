# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The *Preferences...* box: ``$HOME/.imasviz/preferences`` edited from the app.

Before this box the file was the only way in -- a text editor and the manual's
option table -- while three interfaces already wrote parts of it through
``QVizPreferences.persist`` (the *Plugins...* manager, the start window's shot
list, the agent's ``/llm`` lines). The box gathers the options that had no
interface of their own, and the ones that did are named here as living elsewhere
rather than duplicated: ``Disabled_bricks`` in *File → Plugins...*, the
``Uri_list_*`` lines in the start window's own boxes.

The contract with the file is the one ``build()`` already keeps, and the box
keeps it at the door instead of in the log panel: every value is validated by
the **same reader** ``build()`` answers with (``colour``, ``theme``,
``layoutMode``, ``toolsMode``, ``yesNo``-shaped 0/1), so a word the box lets
through is a word the reader takes back. A refusal is said on the box, next to
the field it is about, and **nothing is written** -- the write is all or
nothing, because a half-written file would answer a different question at the
next start than the one the user just asked.

What the box does **not** do is apply what only the start-up reads. The theme
is dressed once, at construction of the application (a theme touches the ground
every colour is read against -- see the manual, *Theme option*), and the tree
options settle the walk that builds a view. Those groups say so on the box:
*takes effect at the next start*. The rest -- the window switches, the agent
lines -- are read at the moment of the use and move with the write.
"""

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout,
                               QFrame, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QTabWidget,
                               QVBoxLayout, QWidget)

from imasviz.VizUtils.QVizGlobalValues import QVizPreferences

#: The note the groups that only the start-up reads carry, verbatim.
NEXT_START = 'Takes effect at the next start.'

#: The note under the two colour fields: a colour dresses the trees built
#: after the save, the trees already on screen keeping what built them.
COLOURS_NOTE = ('The colours dress the trees built after saving; the trees '
                'already on screen keep what built them.')


def _colourText(brush):
    """The field spelling of a brush: its hex, or empty before ``build()``."""
    if brush is None:
        return ''
    colour = brush.color()
    return colour.name() if colour.isValid() else ''


class _ColourField(QWidget):
    """One colour option: a swatch, the field, and the reader of the file.

    The field takes the three spellings the manual documents -- ``#ff0000``, a
    Qt colour name, or the number 1 to 6 -- because ``QVizPreferences.colour``
    is what reads the file and it is the same call that answers here. The
    swatch follows the field while what is typed is a colour, and stops on the
    last valid one otherwise: the refusal is the Save's, said once, and the
    swatch never guesses.
    """

    def __init__(self, label, text, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        caption = QLabel(label)
        layout.addWidget(caption)

        row = QHBoxLayout()
        layout.addLayout(row)

        self.swatch = QFrame()
        self.swatch.setFixedSize(18, 18)
        self.swatch.setFrameShape(QFrame.Box)
        row.addWidget(self.swatch)

        self.input = QLineEdit(text)
        self.input.setPlaceholderText('#ff0000, red, or 1 to 6')
        self.input.textChanged.connect(self._follow)
        row.addWidget(self.input, 1)

        self._setSwatch(text)

    def text(self):
        return self.input.text().strip()

    def _follow(self, text):
        self._setSwatch(text)

    def _setSwatch(self, text):
        try:
            brush = QVizPreferences.colour(text) if text.strip() else None
        except ValueError:
            return                      # the field keeps the last valid swatch
        if brush is None:
            self.swatch.setStyleSheet('')
            return
        self.swatch.setStyleSheet('background-color: %s;' % brush.color().name())

    def read(self):
        """The parsed brush and its field spelling, or a named refusal.

        Returns ``(brush, text)`` -- the brush for the attribute the box moves,
        the text for the line ``persist`` writes, the two being the same value
        in the two shapes the file and the run each want. An empty field is
        ``(None, None)``: the option is left where it was, not blanked.
        """
        text = self.text()
        if not text:
            return None, None
        return QVizPreferences.colour(text), text


class QVizPreferencesDialog(QDialog):
    """The preferences of this user's IMASViz, in one box.

    Built from what ``QVizPreferences`` holds **now** -- the attributes the
    start-up read, whatever moved them since (the shot list boxes, the
    *Plugins...* manager, ``/llm``) -- and written back with
    ``QVizPreferences.persist``, which replaces the lines it is asked for and
    leaves every other one where it was. ``saved`` holds the options the last
    successful Save wrote, ``None`` until one does.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Preferences')
        self.resize(600, 560)
        self.saved = None
        self._buildUI()

    # -- construction ---------------------------------------------------------

    def _buildUI(self):
        layout = QVBoxLayout(self)

        tabs = QTabWidget()
        tabs.addTab(self._appearanceTab(), 'Appearance')
        tabs.addTab(self._windowsTab(), 'Windows')
        tabs.addTab(self._treeTab(), 'Data tree')
        tabs.addTab(self._dataAccessTab(), 'Data access')
        tabs.addTab(self._agentTab(), 'Agent')
        layout.addWidget(tabs)

        # What this box deliberately does not carry, and where it lives.
        layout.addWidget(QLabel(
            'Plugin activity is edited in <i>File &rarr; Plugins&hellip;</i>; '
            'the shot list of the start window sorts, filters and shows its '
            'cases from its own boxes.'))

        # What stopped the last attempt, if anything -- on the box, next to
        # the fields, and never in a modal popped from the Save slot.
        self.stateLabel = QLabel('')
        self.stateLabel.setWordWrap(True)
        layout.addWidget(self.stateLabel)

        buttons = QHBoxLayout()
        buttons.addStretch()
        cancelButton = QPushButton('Cancel')
        cancelButton.clicked.connect(self.reject)
        saveButton = QPushButton('Save')
        saveButton.setDefault(True)
        saveButton.clicked.connect(self.save)
        buttons.addWidget(cancelButton)
        buttons.addWidget(saveButton)
        layout.addLayout(buttons)

    def _note(self, text):
        note = QLabel(text)
        note.setWordWrap(True)
        note.setStyleSheet('color: gray;')
        return note

    def _appearanceTab(self):
        from imasviz.VizGUI.VizGuiCustomization.QVizStyle import NAMES

        tab = QWidget()
        layout = QVBoxLayout(tab)

        form = QFormLayout()
        self.themeCombo = QComboBox()
        self.themeCombo.addItems(NAMES)
        self.themeCombo.setCurrentText(QVizPreferences.Theme)
        form.addRow('Theme:', self.themeCombo)
        layout.addLayout(form)
        layout.addWidget(self._note(NEXT_START))

        dataGroup = QGroupBox('Tree colours')
        dataLayout = QVBoxLayout(dataGroup)
        self.dataColour = _ColourField(
            'Colour of nodes containing data',
            _colourText(QVizPreferences.ColorOfNodesContainingData))
        self.selectionColour = _ColourField(
            'Colour of selected nodes',
            _colourText(QVizPreferences.SelectionColor))
        dataLayout.addWidget(self.dataColour)
        dataLayout.addWidget(self.selectionColour)
        dataLayout.addWidget(self._note(COLOURS_NOTE))
        layout.addWidget(dataGroup)

        layout.addStretch()
        return tab

    def _windowsTab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)

        form = QFormLayout()
        self.closeDeletes = QCheckBox(
            'The close box of a window closes it for good (delete) '
            'instead of hiding it')
        self.closeDeletes.setChecked(bool(QVizPreferences.Close_button_deletes))
        form.addRow(self.closeDeletes)

        self.mdiMode = QComboBox()
        self.mdiMode.addItems(QVizPreferences.LAYOUT_MODES)
        self.mdiMode.setCurrentText(QVizPreferences.Mdi_view_mode)
        form.addRow('MDI layout:', self.mdiMode)

        self.autoSave = QCheckBox(
            'Write the session on screen when the application closes, '
            'and offer it back at the next start')
        self.autoSave.setChecked(bool(QVizPreferences.Auto_save_session))
        form.addRow(self.autoSave)

        self.downsample = QCheckBox(
            'Reduce a drawn curve to one sample per pixel of the '
            'viewport (LTTB downsampling)')
        self.downsample.setChecked(bool(QVizPreferences.Downsample_curves))
        form.addRow(self.downsample)
        layout.addLayout(form)

        layout.addWidget(self._note(
            'These take effect at once, on the next read, or for the next '
            'window layout.'))
        layout.addStretch()
        return tab

    def _treeTab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)

        form = QFormLayout()
        self.showEmpty = QCheckBox(
            'Build the nodes the case holds no data at (the whole skeleton '
            'the dictionary describes)')
        self.showEmpty.setChecked(bool(QVizPreferences.Show_empty_nodes))
        form.addRow(self.showEmpty)

        self.onlyTensors = QCheckBox(
            'Show only the tensors of rank 1 and over, hiding the plain '
            'scalars')
        self.onlyTensors.setChecked(
            bool(QVizPreferences.Show_only_tensors_rank_ge_1))
        form.addRow(self.onlyTensors)

        self.ignoreGGD = QCheckBox(
            'Skip the GGD structures of the IDSs that carry them '
            '(much faster loads)')
        self.ignoreGGD.setChecked(bool(QVizPreferences.Ignore_GGD))
        form.addRow(self.ignoreGGD)

        self.allowUnits = QCheckBox(
            'Allow data with different units to be plotted on the same plot')
        self.allowUnits.setChecked(
            bool(QVizPreferences.Allow_data_to_be_plotted_with_different_units))
        form.addRow(self.allowUnits)
        layout.addLayout(form)

        layout.addWidget(self._note(NEXT_START))
        layout.addStretch()
        return tab

    def _dataAccessTab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)

        group = QGroupBox('Fast data access (Zarr cache)')
        groupLayout = QVBoxLayout(group)

        self.zarrBackend = QCheckBox(
            'Read the IDS below from a serialised Zarr store '
            '(imas_fast_data_access) instead of imas-core')
        self.zarrBackend.setChecked(bool(QVizPreferences.Zarr_backend))
        groupLayout.addWidget(self.zarrBackend)

        form = QFormLayout()
        self.zarrCacheDir = QLineEdit(QVizPreferences.Zarr_cache_dir)
        self.zarrCacheDir.setPlaceholderText('~/.imasviz/cache')
        form.addRow('Cache folder:', self.zarrCacheDir)

        self.zarrCacheSize = QLineEdit()
        size = QVizPreferences.Zarr_cache_bytes
        if size % (1024 ** 3) == 0:
            self.zarrCacheSize.setText('%dGB' % (size // (1024 ** 3)))
        elif size % (1024 ** 2) == 0:
            self.zarrCacheSize.setText('%dMiB' % (size // (1024 ** 2)))
        else:
            self.zarrCacheSize.setText(str(size))
        self.zarrCacheSize.setPlaceholderText('2GB, 512MiB, or a number of bytes')
        form.addRow('Cache size:', self.zarrCacheSize)

        self.zarrIds = QLineEdit(QVizPreferences.Zarr_ids)
        self.zarrIds.setPlaceholderText('equilibrium,edge_profiles')
        form.addRow('IDS carried by the backend:', self.zarrIds)
        groupLayout.addLayout(form)

        groupLayout.addWidget(self._note(
            'The IDS are serialised on demand, the first time they are '
            'asked for, and the cache evicts its least recently used cases '
            'past the size above. A backend that cannot be used falls back '
            'to imas-core and says so in the log.'))
        layout.addWidget(group)
        layout.addWidget(self._note(
            'These take effect for cases opened after saving.'))
        layout.addStretch()
        return tab

    def _agentTab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)

        form = QFormLayout()
        self.endpoint = QLineEdit(QVizPreferences.AgentLLMEndpoint)
        self.endpoint.setPlaceholderText('http://127.0.0.1:11434/v1')
        form.addRow('Chat endpoint:', self.endpoint)

        self.model = QLineEdit(QVizPreferences.AgentLLMModel)
        self.model.setPlaceholderText('empty: the endpoint\'s first model')
        form.addRow('Model:', self.model)

        self.orchestratorModel = QLineEdit(
            QVizPreferences.AgentOrchestratorLLMModel)
        self.orchestratorModel.setPlaceholderText(
            'empty: same model as the coder')
        form.addRow('Orchestrator model:', self.orchestratorModel)

        self.codingAgent = QCheckBox(
            'Experimental: show "Create plugin with agent..." '
            'in the File menu')
        self.codingAgent.setChecked(
            bool(QVizPreferences.AgentPluginCodingEnabled))
        form.addRow(self.codingAgent)

        keyRow = QHBoxLayout()
        self.apiKey = QLineEdit(QVizPreferences.AgentLLMApiKey)
        self.apiKey.setEchoMode(QLineEdit.Password)
        self.apiKey.setPlaceholderText('empty: no auth header')
        keyRow.addWidget(self.apiKey, 1)
        self.showKey = QCheckBox('Show')
        self.showKey.toggled.connect(
            lambda on: self.apiKey.setEchoMode(
                QLineEdit.Normal if on else QLineEdit.Password))
        keyRow.addWidget(self.showKey)
        form.addRow('API key:', keyRow)

        self.toolsMode = QComboBox()
        self.toolsMode.addItems(QVizPreferences.AGENT_TOOLS_MODES)
        self.toolsMode.setCurrentText(QVizPreferences.AgentToolsMode)
        form.addRow('Tools in the transcript:', self.toolsMode)

        self.embedEndpoint = QLineEdit(QVizPreferences.AgentEmbedEndpoint)
        self.embedEndpoint.setPlaceholderText('empty: the search ranks by words')
        form.addRow('Embeddings endpoint:', self.embedEndpoint)

        self.embedModel = QLineEdit(QVizPreferences.AgentEmbedModel)
        form.addRow('Embeddings model:', self.embedModel)

        self.docsDir = QLineEdit(QVizPreferences.AgentDocsDir)
        self.docsDir.setPlaceholderText('folder of the agent\'s documents corpus')
        form.addRow('Documents corpus:', self.docsDir)

        self.journalDir = QLineEdit(QVizPreferences.SharedJournalDir)
        self.journalDir.setPlaceholderText('folder of the shared journal')
        form.addRow('Shared journal:', self.journalDir)

        self.promptsDir = QLineEdit(QVizPreferences.SharedPromptsDir)
        self.promptsDir.setPlaceholderText('folder of the shared prompt catalogue')
        form.addRow('Shared prompts:', self.promptsDir)
        layout.addLayout(form)

        layout.addWidget(self._note(
            'These take effect at once, or for the next agent run.'))
        layout.addStretch()
        return tab

    # -- the write -------------------------------------------------------------

    def _collect(self):
        """Every field, validated by the reader ``build()`` answers with.

        Returns ``(written, applied, bad)``: ``written`` the key -> text lines
        for ``persist``, ``applied`` the attribute -> value the run moves to,
        ``bad`` the ``(field, refusal)`` pairs -- empty when the whole box can
        be written. An empty colour field is not a line: the option is left
        where it was.
        """
        written = {}
        applied = {}
        bad = []

        def take(key, attribute, reader, field):
            """Validate one field and record it under its file key."""
            try:
                value = reader(field)
            except ValueError as refusal:
                bad.append((field, str(refusal)))
                return
            written[key] = value if isinstance(value, str) else str(value)
            applied[attribute] = value

        take('Theme', 'Theme', QVizPreferences.theme,
             self.themeCombo.currentText())
        take('Mdi_view_mode', 'Mdi_view_mode', QVizPreferences.layoutMode,
             self.mdiMode.currentText())
        take('AgentToolsMode', 'AgentToolsMode', QVizPreferences.toolsMode,
             self.toolsMode.currentText())

        for key, attribute, field in (
                ('Allow_data_to_be_plotted_with_different_units',
                 'Allow_data_to_be_plotted_with_different_units',
                 int(self.allowUnits.isChecked())),
                ('Ignore_GGD', 'Ignore_GGD', int(self.ignoreGGD.isChecked())),
                ('Auto_save_session', 'Auto_save_session',
                 int(self.autoSave.isChecked())),
                ('Show_only_tensors_rank_ge_1', 'Show_only_tensors_rank_ge_1',
                 int(self.onlyTensors.isChecked())),
                ('Close_button_deletes', 'Close_button_deletes',
                 int(self.closeDeletes.isChecked())),
                ('Downsample_curves', 'Downsample_curves',
                 int(self.downsample.isChecked())),
                ('Show_empty_nodes', 'Show_empty_nodes',
                 int(self.showEmpty.isChecked())),
                ('AgentPluginCodingEnabled', 'AgentPluginCodingEnabled',
                 int(self.codingAgent.isChecked())),
                ('Zarr_backend', 'Zarr_backend',
                 int(self.zarrBackend.isChecked()))):
            written[key] = str(field)
            applied[attribute] = field

        # The Zarr cache size and the IDS list are validated by the
        # readers build() answers with, but the file keeps the
        # spelling the user typed: the reader turns '2GB' into bytes
        # for the run, and the text stays the line build() reads
        # back. An empty cache folder is the default, not a blank.
        try:
            QVizPreferences.cacheSize(self.zarrCacheSize.text())
        except ValueError as refusal:
            bad.append((self.zarrCacheSize, str(refusal)))
        else:
            written['Zarr_cache_size'] = self.zarrCacheSize.text().strip()
            applied['Zarr_cache_bytes'] = QVizPreferences.cacheSize(
                self.zarrCacheSize.text())
        try:
            QVizPreferences.idsList(self.zarrIds.text())
        except ValueError as refusal:
            bad.append((self.zarrIds, str(refusal)))
        else:
            written['Zarr_ids'] = self.zarrIds.text().strip()
            applied['Zarr_ids'] = self.zarrIds.text().strip()
        written['Zarr_cache_dir'] = self.zarrCacheDir.text().strip()
        applied['Zarr_cache_dir'] = self.zarrCacheDir.text().strip()

        for key, attribute, field in (
                ('Colour_of_data_nodes_containing_data',
                 'ColorOfNodesContainingData', self.dataColour),
                ('Nodes_selection_colour', 'SelectionColor',
                 self.selectionColour)):
            try:
                brush, text = field.read()
            except ValueError as refusal:
                bad.append((field.input, str(refusal)))
                continue
            if brush is not None:
                written[key] = text
                applied[attribute] = brush

        for key, field in (
                ('AgentLLMEndpoint', self.endpoint),
                ('AgentLLMModel', self.model),
                ('AgentOrchestratorLLMModel', self.orchestratorModel),
                ('AgentLLMApiKey', self.apiKey),
                ('AgentEmbedEndpoint', self.embedEndpoint),
                ('AgentEmbedModel', self.embedModel),
                ('SharedJournalDir', self.journalDir),
                ('AgentDocsDir', self.docsDir),
                ('SharedPromptsDir', self.promptsDir)):
            text = field.text().strip()
            written[key] = text
            applied[key] = text

        return written, applied, bad

    def save(self):
        """Validate the whole box, then write it -- all or nothing.

        A refusal is said on the box beside the fields (the words to fix are
        the ones still sitting there), names the option, and writes **no
        line**: a file half of which answered a different question than the
        one just asked would be a trap at the next start. On success the
        attributes move at once -- the ones the start-up reads are the ones
        the box said *next start* about -- and the box closes.
        """
        written, applied, bad = self._collect()
        if bad:
            field, refusal = bad[0]
            self.stateLabel.setText('<b>Not written:</b> %s' % refusal)
            target = getattr(field, 'input', field)
            if isinstance(target, QLineEdit):
                target.setFocus()
                target.selectAll()
            return False

        QVizPreferences.persist(**written)
        for attribute, value in applied.items():
            setattr(QVizPreferences, attribute, value)
        # The backend's install answer is forgotten and the cached
        # instances of the IDS it now names are dropped, so the next
        # load asks again -- through the store, or through a package
        # installed while the application was running.
        from imasviz.VizDataSource.QVizZarrBackend import onPreferencesSaved
        onPreferencesSaved()
        self.saved = written
        self.accept()
        return True