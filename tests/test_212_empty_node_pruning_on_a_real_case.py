# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The empty-nodes policy of a load, on a real case: the default, the
skeleton, and the oracle's no opinion.

Chantier 6.9 made a load build only what the case holds data at. The walk
mirrors the data dictionary and meets every leaf it declares, filled or not,
and building them all is the wall a load spends mostly on, so the shadow tree
is now pruned against ``DBEntry.list_filled_paths`` before the view builds a
node. ``tests/test_46_time_slices_on_a_real_case.py`` pins the pruned counts
of the slice views; what is pinned here is the policy itself -- the three
answers ``QVizDataTreeViewBuilder.prepareEmptyNodes`` gives, each on the
reference case (WEST 54924 run 0), where one slice of the equilibrium IDS is
**3368** leaves by the dictionary's declaration:

* the default, ``Show_empty_nodes`` 0, **prunes**: every leaf the tree keeps
  sits in a family the filled-paths oracle names -- 489 leaves stand where
  the dictionary declares 3368;
* the skeleton, ``Show_empty_nodes`` 1, **builds every node** the dictionary
  declares but reads nothing in an empty family: the filled leaves come back
  with data, the empty ones plain, the count stays 3368;
* an oracle that **cannot be asked** -- the filled paths refuse, a source
  that is not the IMAS one -- takes no side: the tree is built as the
  dictionary alone declares it, exactly as before the policy existed, and
  every leaf is read as ever.

The third is the degradation the chantier asked for: a pruning that could eat
a leaf the case does hold would be worse than no pruning, so the policy asks
the oracle and builds the dictionary's tree whenever the oracle has no
answer.
"""

import pytest

from imasviz.VizDataSource.QVizDataSourceFactory import QVizDataSourceFactory
from imasviz.VizGUI.VizGUICommands.VizDataLoading.QVizLoadOccurrence \
    import QVizLoadOccurrence
from imasviz.VizGUI.VizTreeView.QVizDataTreeViewBuilder import \
    QVizDataTreeViewBuilder
from imasviz.VizUtils import QVizPreferences
from imasviz.Viz_API import Viz_API

from conftest import CASE_DATA_DICTIONARY_VERSION, CASE_URI, case_uri_or_skip

IDS_NAME = 'equilibrium'
OCCURRENCE = 0
# What the dictionary declares for one slice of the reference equilibrium: the
# count a load built before the pruning answered, and what the skeleton and a
# no-opinion oracle still answer.
FULL_TREE = 3368

pytestmark = [pytest.mark.case, pytest.mark.dd]


def loading(view):
    """The plain load -- the first time slice -- walked here, not in a thread."""
    QVizLoadOccurrence(dataTreeView=view, idsName=IDS_NAME,
                       occurrence=OCCURRENCE, asynch=False).execute()


def opening(api):
    """A shot view built the way ``QVizOpenShotView.Open`` builds one, of its
    own so each test below starts cold and the loads do not accumulate."""
    source = QVizDataSourceFactory().create(CASE_URI)
    source.dd_version = CASE_DATA_DICTIONARY_VERSION
    return api.CreateDataTree(source).dataTreeView


@pytest.fixture(scope='module')
def api(qapp):
    if case_uri_or_skip() is None:
        pytest.skip('reference case not reachable: %s' % CASE_URI)
    return Viz_API()


def test_the_default_prunes_the_families_the_case_holds_nothing_at(api):
    assert QVizPreferences.Show_empty_nodes == 0

    view = opening(api)
    loading(view)

    entry = view.dataSource.db_entry
    filled = set(entry.list_filled_paths(IDS_NAME, OCCURRENCE))
    kept = [QVizDataTreeViewBuilder._familyKey(node.getParametrizedDataPath())
            for node in view.signalsList]

    # The contract of the pruning, read off the built tree: what stands is
    # what the oracle names -- and it is a pruning, not an empty view.
    assert kept, 'the pruning ate the whole slice'
    assert all(key in filled for key in kept)
    assert len(kept) < FULL_TREE


def test_the_skeleton_builds_every_node_and_leaves_the_empty_families_unread(
        api, monkeypatch):
    monkeypatch.setattr(QVizPreferences, 'Show_empty_nodes', 1)

    view = opening(api)
    loading(view)

    assert len(view.signalsList) == FULL_TREE
    read = [node.hasAvailableData() for node in view.signalsList]
    assert any(read), 'the filled families were left unread'
    assert not all(read), 'the empty families were read all the same'


def test_an_oracle_that_answers_no_opinion_builds_the_dictionary_tree(
        api, monkeypatch):
    monkeypatch.setattr(QVizDataTreeViewBuilder, '_filledPaths',
                        lambda self, dataTreeView, idsName, occurrence: None)

    view = opening(api)
    loading(view)

    # No opinion, no pruning: the dictionary's whole declaration stands, as
    # before the policy existed.
    assert len(view.signalsList) == FULL_TREE