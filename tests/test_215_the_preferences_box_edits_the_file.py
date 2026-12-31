# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The *Preferences...* box edits ``$HOME/.imasviz/preferences`` from the app.

Three things the box owes the file, each pinned here:

* **the round trip** -- what the box writes is what ``build()`` reads back,
  because every value passes the reader ``build()`` answers with before a line
  lands (a colour through ``colour()``, the theme through ``theme()``, ...);
* **the neighbours stay** -- ``persist`` replaces the lines it is asked for and
  leaves every other one where it was, so a save from the box does not touch
  ``Ignore_GGD`` or a line the user wrote by hand;
* **all or nothing** -- a value the reader refuses is named on the box, beside
  the field it is about, and writes **no line at all**: a file half of which
  answered a different question than the one just asked would be a trap at the
  next start.

And what the box says about itself: the groups only the start-up reads -- the
theme, the tree rules -- carry *takes effect at the next start*, which is the
word the manual already gives those options.
"""

import pytest

from PySide6.QtWidgets import QLabel, QMenu, QWidget

from imasviz.VizDataSource import QVizZarrBackend
from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizFileMenu import \
    QVizFileMenu
from imasviz.VizGUI.VizWidgets.QVizPreferencesDialog import \
    NEXT_START, QVizPreferencesDialog
from imasviz.VizUtils.QVizGlobalValues import QVizPreferences

pytestmark = pytest.mark.ui

# The attributes the box moves -- snapshotted and restored around every test,
# because the suite runs in one process and ``QVizPreferences`` is class state.
KEYS = ('Theme', 'SelectionColor', 'ColorOfNodesContainingData',
        'Allow_data_to_be_plotted_with_different_units', 'Ignore_GGD',
        'Auto_save_session', 'Show_only_tensors_rank_ge_1',
        'Close_button_deletes', 'Downsample_curves', 'Mdi_view_mode',
        'Show_empty_nodes',
        'AgentLLMEndpoint', 'AgentLLMModel', 'AgentLLMApiKey',
        'AgentOrchestratorLLMModel', 'AgentPluginCodingEnabled',
        'AgentToolsMode', 'AgentEmbedEndpoint', 'AgentEmbedModel',
        'SharedJournalDir', 'AgentDocsDir', 'SharedPromptsDir',
        'Zarr_backend', 'Zarr_cache_dir', 'Zarr_cache_bytes', 'Zarr_ids')


@pytest.fixture
def home(tmp_path, monkeypatch):
    """An empty ``$HOME`` for the file, and the class state put back after."""
    folder = tmp_path / 'home'
    folder.mkdir()
    monkeypatch.setenv('HOME', str(folder))

    previous = {key: getattr(QVizPreferences, key) for key in KEYS}
    previousFlag = QVizPreferences.userPreferencesInitialized
    yield folder / '.imasviz' / 'preferences'

    for key, value in previous.items():
        setattr(QVizPreferences, key, value)
    QVizPreferences.userPreferencesInitialized = previousFlag


def write(file, text):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)


def lines(file):
    return [line.strip() for line in file.read_text().splitlines()
            if line.strip()]


def read(file):
    """The file through the reader the application answers with."""
    QVizPreferences.userPreferencesInitialized = False
    QVizPreferences().build()


# ---------------------------------------------------------------------------
# The box reflects, and writes back what the reader takes.

def test_the_box_shows_what_the_file_holds(qapp, home):
    write(home, 'Theme=dark\nNodes_selection_colour=#00ff00\n'
                'AgentLLMEndpoint=http://node:9/v1\n'
                'Close_button_deletes=1\nShow_empty_nodes=1\n'
                'Downsample_curves=0\n'
                'AgentToolsMode=verbose\nMdi_view_mode=tiled\n')
    read(home)

    box = QVizPreferencesDialog()

    assert box.themeCombo.currentText() == 'dark'
    assert box.selectionColour.input.text() == '#00ff00'
    assert box.endpoint.text() == 'http://node:9/v1'
    assert box.closeDeletes.isChecked()
    assert not box.downsample.isChecked()
    assert box.showEmpty.isChecked()
    assert box.toolsMode.currentText() == 'verbose'
    assert box.mdiMode.currentText() == 'tiled'


def test_saving_writes_the_file_and_the_reader_takes_it_back(qapp, home):
    read(home)                                   # an empty file: the defaults

    box = QVizPreferencesDialog()
    box.themeCombo.setCurrentText('dark')
    box.autoSave.setChecked(True)
    box.downsample.setChecked(False)
    box.endpoint.setText('http://node:9/v1')
    box.dataColour.input.setText('red')

    assert box.save() is True
    assert 'Theme=dark' in lines(home)
    assert 'Auto_save_session=1' in lines(home)
    assert 'Downsample_curves=0' in lines(home)
    assert 'AgentLLMEndpoint=http://node:9/v1' in lines(home)
    assert 'Colour_of_data_nodes_containing_data=red' in lines(home)
    # The attributes move at once -- the ones the start-up reads are the ones
    # the box said *next start* about.
    assert QVizPreferences.Theme == 'dark'
    assert QVizPreferences.Auto_save_session == 1
    assert QVizPreferences.ColorOfNodesContainingData.color().name() == \
        QVizPreferences.colour('red').color().name()

    read(home)                                   # and build() reads it back
    assert QVizPreferences.Theme == 'dark'
    assert QVizPreferences.Auto_save_session == 1
    assert QVizPreferences.ColorOfNodesContainingData.color().name() == \
        '#ff0000'
    assert QVizPreferences.AgentLLMEndpoint == 'http://node:9/v1'


def test_the_zarr_backend_tab_round_trips(qapp, home, monkeypatch):
    """The fast backend's four options, written as the user typed them.

    ``Zarr_cache_size`` is validated as bytes by ``cacheSize`` but the
    file keeps the spelling (``2GB``), which is what ``build()`` reads
    back; ``Zarr_ids`` is a comma-separated list of base names.
    """
    read(home)                                   # an empty file: the defaults

    # A save owes the backend its chance to re-ask: the install answer
    # is forgotten and the cached instances of the named IDS dropped.
    saved = []
    monkeypatch.setattr(QVizZarrBackend, 'onPreferencesSaved',
                        lambda: saved.append(True))

    box = QVizPreferencesDialog()
    assert not box.zarrBackend.isChecked()
    assert box.zarrCacheDir.text() == '~/.imasviz/cache'
    assert box.zarrCacheSize.text() == '2GB'
    assert box.zarrIds.text() == 'equilibrium,edge_profiles'

    box.zarrBackend.setChecked(True)
    box.zarrCacheDir.setText('/tmp/imasviz-cache')
    box.zarrCacheSize.setText('512MiB')
    box.zarrIds.setText('equilibrium, core_profiles')

    assert box.save() is True
    assert saved == [True], 'the save owes the backend its re-ask'
    assert 'Zarr_backend=1' in lines(home)
    assert 'Zarr_cache_dir=/tmp/imasviz-cache' in lines(home)
    assert 'Zarr_cache_size=512MiB' in lines(home)
    assert 'Zarr_ids=equilibrium, core_profiles' in lines(home)
    assert QVizPreferences.Zarr_backend == 1
    assert QVizPreferences.Zarr_cache_bytes == 512 * 1024 ** 2
    assert QVizPreferences.Zarr_ids == 'equilibrium, core_profiles'

    read(home)                                   # and build() reads it back
    assert QVizPreferences.Zarr_backend == 1
    assert QVizPreferences.Zarr_cache_dir == '/tmp/imasviz-cache'
    assert QVizPreferences.Zarr_cache_bytes == 512 * 1024 ** 2
    assert QVizPreferences.Zarr_ids == 'equilibrium,core_profiles'


def test_a_zarr_size_the_reader_refuses_writes_nothing(qapp, home):
    read(home)

    box = QVizPreferencesDialog()
    box.zarrBackend.setChecked(True)
    box.zarrCacheSize.setText('2parsecs')

    assert box.save() is False
    assert not home.exists(), 'the refusal wrote no line at all'
    assert '2parsecs' in box.stateLabel.text()


def test_the_lines_the_box_does_not_ask_for_stay_where_they_were(qapp, home):
    write(home, 'Ignore_GGD=0\nTheme=light\n')
    read(home)

    box = QVizPreferencesDialog()
    box.themeCombo.setCurrentText('dark')
    assert box.save() is True

    assert 'Ignore_GGD=0' in lines(home)         # untouched
    assert 'Theme=dark' in lines(home)           # the one that was asked


def test_the_coding_agent_is_experimental_and_off_by_default(qapp, home):
    read(home)                                   # an empty file: the defaults

    box = QVizPreferencesDialog()
    assert box.codingAgent.isChecked() is False
    assert 'Experimental' in box.codingAgent.text()

    box.codingAgent.setChecked(True)
    assert box.save() is True
    assert 'AgentPluginCodingEnabled=1' in lines(home)
    assert QVizPreferences.AgentPluginCodingEnabled == 1

    read(home)                                   # and build() reads it back
    assert QVizPreferences.AgentPluginCodingEnabled == 1


def test_a_plugin_coding_value_other_than_0_or_1_keeps_the_default(qapp, home):
    write(home, 'AgentPluginCodingEnabled=2\n')
    read(home)

    assert QVizPreferences.AgentPluginCodingEnabled == 0


# ---------------------------------------------------------------------------
# All or nothing.

def test_a_refused_colour_is_named_on_the_box_and_writes_nothing(qapp, home):
    read(home)
    before = QVizPreferences.Theme

    box = QVizPreferencesDialog()
    box.themeCombo.setCurrentText('dark')        # a value that would write fine
    box.dataColour.input.setText('nonsense-colour')

    assert box.save() is False
    assert 'Not written' in box.stateLabel.text()
    assert 'nonsense-colour' in box.stateLabel.text()
    assert not home.exists(), 'the refusal wrote no line at all'
    assert QVizPreferences.Theme == before, 'nothing moved either'
    assert box.saved is None


# ---------------------------------------------------------------------------
# What the box says about itself, and where the line lives.

def test_the_groups_the_start_up_reads_say_next_start(qapp):
    box = QVizPreferencesDialog()
    notes = [label.text() for label in box.findChildren(QLabel)]

    # The theme (Appearance) and the tree rules (Data tree): two of them.
    assert sum(NEXT_START in note for note in notes) == 2


def test_the_file_menu_offers_the_box_and_it_opens_one(qapp, home,
                                                       monkeypatch):
    from imasviz.VizGUI.VizWidgets import QVizPreferencesDialog as module

    built = []
    monkeypatch.setattr(module.QVizPreferencesDialog, 'exec',
                        lambda self: built.append(self))

    # The menu holds its window through a weakref, and the box is parented on
    # it -- so the stand-in is a widget, never shown, which is the shape
    # ``support/ownership`` says is not a hazard. Held here, not inline: a
    # temporary is gone by the first ``refresh``, and a menu whose window is
    # gone draws nothing.
    standIn = QWidget()
    menu = QMenu()
    fileMenu = QVizFileMenu(menu, standIn).show()
    labels = [action.text() for action in menu.actions()]

    # The coding agent is experimental and off by default: no line at all.
    assert labels == [QVizFileMenu.NEW_PLUGIN, QVizFileMenu.MANAGE,
                      QVizFileMenu.PREFERENCES, QVizFileMenu.AGENT,
                      QVizFileMenu.QUIT]

    line = [action for action in menu.actions()
            if action.text() == QVizFileMenu.PREFERENCES][0]
    line.trigger()

    assert len(built) == 1
    assert built[0].windowTitle() == 'Preferences'