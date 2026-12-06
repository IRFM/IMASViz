# Copyright holders : Commissariat à l'Energie Atomique et aux Energies
# Alternatives (CEA), France; and Laboratory for Engineering Design - LECAD,
# University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C
# open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted
# upon downloading the software and/or exercising any of the rights granted
# under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""One pass carries the data marks up, and it leaves the walk's marks behind.

Phase 2 of the node-machinery chantier (§6.10). `QVizTreeNode.updateStyle`
used to walk its ancestors every time a node turned out to hold data, and
re-entered the same walk at each ancestor it marked -- measured, 782,388
calls for 23,817 leaves on the reference case, re-marking the same ancestors
at every level. That walk only ever raised marks (`setAvailableData(True)`
plus `setStyleWhenContainingData`) and never cleared one, so
`QVizDataTreeViewBuilder.propagateAvailableData` -- one bottom-up pass at the
end of the build -- computes the state it left: children before parents, a
node holding data raises its parent's, stopping at the IDS root, which the old
walk never marked either.

Two levels of pin. On a hand-built tree, the rule itself: the styling marks
its node and nothing above, the pass carries the mark up to -- but not onto --
the IDS root, a node holding nothing carries nothing, and an array of
structures carries what its own unconditional styling marks (the behaviour
the old walk showed too). On the reference case, the equivalence: a build
under the pass and a fresh build under the walk patched back into
`updateStyle` -- propagation disabled -- leave the same nodes marked.
"""

import pytest

from imasviz.VizDataSource.QVizDataSourceFactory import QVizDataSourceFactory
from imasviz.VizGUI.VizGUICommands.VizDataLoading.QVizLoadOccurrence \
    import QVizLoadOccurrence
from imasviz.VizGUI.VizTreeView.QVizDataTreeViewBuilder import \
    QVizDataTreeViewBuilder
from imasviz.VizGUI.VizTreeView.QVizTreeNode import QVizTreeNode
from imasviz.VizUtils import QVizPreferences
from imasviz.Viz_API import Viz_API

from conftest import CASE_DATA_DICTIONARY_VERSION, CASE_URI, case_uri_or_skip

IDS_NAME = 'equilibrium'
OCCURRENCE = 0

pytestmark = [pytest.mark.ui]


# --------------------------------------------------------------------------
# The rule, on a hand-built tree
# --------------------------------------------------------------------------

@pytest.fixture
def preferences(qapp):
    """The colours the styling hands Qt: without them the brush is None."""
    QVizPreferences().build()


def dataNode(parent, name, dataType, path):
    return QVizTreeNode(parent, [name], {
        'IDSName': IDS_NAME, 'name': name, 'data_type': dataType,
        'occurrence': OCCURRENCE, 'isSignal': 0, 'isStatic': 0,
        'isSelected': 0, 'Path': path, 'aos_parents_count': '0'})


def aTree():
    """root (the IDS root) -> occ -> struct -> aos -> leaf, as the build hangs
    one slice of the dictionary: the IDS root carries `isIDSRoot`, the
    occurrence node under it does not -- which is what tells the pass where to
    stop."""
    root = dataNode(None, IDS_NAME, 'structure', IDS_NAME)
    root.infoDict['isIDSRoot'] = 1
    occ = dataNode(root, 'occurrence 0 [first]', 'structure', IDS_NAME)
    struct = dataNode(occ, 'time_slice', 'structure',
                      IDS_NAME + '.time_slice')
    aos = dataNode(struct, 'time_slice(1/2)', 'struct_array',
                   IDS_NAME + '.time_slice(1)')
    leaf = dataNode(aos, 'f', 'FLT_1D', IDS_NAME + '.time_slice(1).f')
    return root, occ, struct, aos, leaf


def test_the_styling_marks_its_node_only_and_the_pass_carries_it_up(preferences):
    """The separation the chantier is made of, then the carrying.

    The old `updateStyle` walked its ancestors from inside the styling; a
    styled node left its whole chain marked before the pass existed. Now the
    styling marks its node and nothing above, and one pass at the end of the
    build does the carrying -- up to, but not onto, the IDS root.
    """
    root, occ, struct, aos, leaf = aTree()
    aos.updateStyle()

    assert aos.hasAvailableData() == 1, \
        'an array of structures is marked by its own branch, whatever holds below'
    assert occ.infoDict.get('availableData') is None, \
        'the styling must not mark the ancestors any more'
    assert struct.infoDict.get('availableData') is None

    leaf.setAvailableData(1)
    QVizDataTreeViewBuilder().propagateAvailableData(occ)

    assert struct.hasAvailableData(), 'the mark did not reach the structure'
    assert occ.hasAvailableData(), 'the mark did not reach the occurrence node'
    assert root.infoDict.get('availableData') is None, \
        'the IDS root is marked -- the old walk never marked it either'


def test_a_node_holding_no_data_carries_nothing_up(preferences):
    """The other half: a chain with nothing filled in it stays unmarked.

    Without this the carrying test above would pass on a pass that marks
    everything below the root.
    """
    root, occ, struct, aos, leaf = aTree()
    leaf.setAvailableData(0)

    QVizDataTreeViewBuilder().propagateAvailableData(occ)

    assert occ.infoDict.get('availableData') is None
    assert struct.infoDict.get('availableData') is None
    assert root.infoDict.get('availableData') is None


def test_an_array_of_structures_carries_what_its_own_styling_marks(preferences):
    """The unconditional mark of an array of structures, carried.

    A `struct_array` node is marked by its own branch whatever holds below
    it -- the behaviour the old walk showed too, an element marked during the
    build walked up from there. The pass must carry the same mark, or a filled
    family's ancestors would lose their colour under the new code alone.
    """
    root, occ, struct, aos, leaf = aTree()
    leaf.setAvailableData(0)
    aos.updateStyle()

    QVizDataTreeViewBuilder().propagateAvailableData(occ)

    assert struct.hasAvailableData()
    assert occ.hasAvailableData()
    assert root.infoDict.get('availableData') is None


# --------------------------------------------------------------------------
# The equivalence, on the reference case
# --------------------------------------------------------------------------

@pytest.fixture(scope='module')
def api(qapp):
    if case_uri_or_skip() is None:
        pytest.skip('reference case not reachable: %s' % CASE_URI)
    return Viz_API()


def opening(api):
    """A shot view built the way ``QVizOpenShotView.Open`` builds one."""
    source = QVizDataSourceFactory().create(CASE_URI)
    source.dd_version = CASE_DATA_DICTIONARY_VERSION
    return api.CreateDataTree(source).dataTreeView


def loading(view):
    """The plain load -- the first time slice -- walked here, not in a thread."""
    QVizLoadOccurrence(dataTreeView=view, idsName=IDS_NAME,
                       occurrence=OCCURRENCE, asynch=False).execute()


def _subtree(node):
    """Every node of the subtree `node` heads, `node` with them."""
    found, pending = [], [node]
    while pending:
        current = pending.pop()
        found.append(current)
        pending.extend(current.child(i) for i in range(current.childCount()))
    return found


def _markedPaths(view):
    """The paths of the nodes the build left marked, under the occurrence."""
    occ = view.ids_roots_occurrence['%s/%d' % (IDS_NAME, OCCURRENCE)]
    return {node.getPath() for node in _subtree(occ)
            if node.hasAvailableData() and node.getPath() is not None}


@pytest.mark.case
def test_the_pass_leaves_the_same_marks_as_the_walk_it_replaced(api, monkeypatch):
    """Two builds of the same slice, two marking regimes, one mark set.

    Build A runs the production code -- the pass. Build B runs the same build
    with the pass disabled and the old per-node walk patched back into
    `updateStyle`, walk and recursive re-entry both: the state the code left
    before this chantier. The marks the two leave must be the same nodes --
    the semantic state every consumer reads (`core_plots`, the right-click
    menu, the search's `filled` flag) -- and neither may mark the IDS root,
    whose own `hasAvailableData` asks the case instead.
    """
    view = opening(api)
    loading(view)
    markedByThePass = _markedPaths(view)
    assert markedByThePass, 'the build marked nothing -- the pin is vacuous'
    assert view.IDSRoots[IDS_NAME].infoDict.get('availableData') is None
    occ = view.ids_roots_occurrence['%s/%d' % (IDS_NAME, OCCURRENCE)]
    assert occ.hasAvailableData(), \
        'the occurrence node sits between the leaves and the root: it is marked'

    # Build B: the walk this replaces, patched back in. The propagation is
    # disabled so the build answers the old regime alone, and the patched
    # styling re-enters itself at each ancestor exactly as the old one did.
    monkeypatch.setattr(QVizDataTreeViewBuilder, 'propagateAvailableData',
                        lambda self, node: None)
    styled = QVizTreeNode.updateStyle

    def styledWithTheOldWalk(self):
        styled(self)
        if self.hasAvailableData():
            parent = self.parent()
            while parent is not None and not parent.isIDSRoot():
                parent.setAvailableData(True)
                parent.setStyleWhenContainingData()
                parent.updateStyle()
                parent = parent.parent()

    monkeypatch.setattr(QVizTreeNode, 'updateStyle', styledWithTheOldWalk)
    viewB = opening(api)
    loading(viewB)

    assert _markedPaths(viewB) == markedByThePass, \
        ('the pass and the walk it replaced disagree on the marks: '
         'pass-only %s, walk-only %s' % (
             sorted(markedByThePass - _markedPaths(viewB))[:5],
             sorted(_markedPaths(viewB) - markedByThePass)[:5]))
    assert viewB.IDSRoots[IDS_NAME].infoDict.get('availableData') is None