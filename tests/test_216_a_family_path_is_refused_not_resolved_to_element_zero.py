# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""A parametrized path is the name of a family, and is refused -- not resolved.

The field shape this pins (west 54924, `hard_x_rays`, a prompt asking for
"la radiance du canal 0 et du canal 1") : the tree spells a leaf of an
array of structures three ways -- a display path
(`hard_x_rays/channel(0)/radiance/data`), a data name
(`hard_x_rays.channel[0].radiance.data`) and a parametrized data path
(`hard_x_rays.channel[i].radiance.data`). `search_nodes` hands the agent
all three, and the parametrized one is the name of the **whole family** --
every one of the 38 channels shares it.

Before the fix, a path resolved by `select_signals` / `_nodeForPath` took
the **first** node any of its spellings matched, so `channel[i]` silently
answered channel 0 -- whatever element the caller meant. The field run sent
`channel[i]` for its quantities and drew "channel 0" three times, with no
refusal to say the path named a family. Now a path that no node holds
concretely but that one or more hold parametrically is refused by name,
naming the family and the concrete spellings the case holds; a concrete
path still resolves to the one node it names.

The resolution these pin -- `_resolvePathNode`, and `_nodeForPath` the three
reading gestures (`get_signal`, `describe_node`, the plots) resolve through
-- reads nothing but the three spellings off the nodes, so the family is
built here as stubs: the same 38 channels, hermetically. Loading the real
`hard_x_rays` into the reference case would leave it in the per-case cache
the whole process shares, and `hard_x_rays` is the IDS whose whole re-read
the backend refuses (`code/output_flag` names a `time` base the case does
not hold), so a later export of that case would fail on it -- a test that
poisons the file after it.
"""

import pytest

from imasviz.VizAgent.core import McpGuiCore

FAMILY_PATH = 'hard_x_rays.channel[i].radiance.data'
CONCRETE_PATH = 'hard_x_rays.channel[5].radiance.data'
NO_MATCH = 'hard_x_rays.channel[0].no_such_leaf'


class StubNode:
    """A tree leaf as the resolver sees it: the three spellings, nothing else."""

    def __init__(self, display, data, param, occurrence=0):
        self._display, self._data, self._param = display, data, param
        self._occ = occurrence

    def getPath(self):
        return self._display

    def getDataName(self):
        return self._data

    def getParametrizedDataPath(self):
        return self._param

    def getOccurrence(self):
        return self._occ


class StubView:
    """A shot view as the resolver sees it: a list of leaves and a URI."""

    def __init__(self, nodes, uri='imas:hdf5?path=/stub/case'):
        self.signalsList = nodes
        self.uri = uri


def channelFamily(count=38):
    """The `hard_x_rays` family the field run walked: `count` channels, each
    holding a radiance leaf spelled the three ways the tree spells them."""
    return [StubNode(
        'hard_x_rays/channel(%d)/radiance/data' % i,
        'hard_x_rays.channel[%d].radiance.data' % i,
        FAMILY_PATH) for i in range(count)]


@pytest.fixture(scope='module')
def core(qapp):
    """The core's path resolution, with no case in it: the resolver reads the
    spellings off whatever nodes it is handed, so the stubs are enough and
    the real case is left untouched."""
    return McpGuiCore()


# ------------------------------------------------------- the shared resolver

def test_the_family_path_names_the_whole_family(core):
    """`channel[i]` matches no node concretely but all 38 parametrically: the
    resolver answers the family's concrete spellings, not a node -- the
    refusal's raw material, and the shape the old first-match returned
    channel 0 for."""
    view = StubView(channelFamily())
    node, family = core._resolvePathNode(view, FAMILY_PATH)
    assert node is None
    assert family is not None
    assert len(family) == 38
    assert 'hard_x_rays.channel[0].radiance.data' in family
    assert 'hard_x_rays.channel[37].radiance.data' in family


def test_a_concrete_path_resolves_to_the_one_node_it_names(core):
    """`channel[5]` is one node: the resolver answers it, and not its
    neighbours -- the fix must not break the spelling the prompt actually
    asks for."""
    view = StubView(channelFamily())
    node, family = core._resolvePathNode(view, CONCRETE_PATH)
    assert family is None
    assert node is not None
    assert node.getDataName() == CONCRETE_PATH


def test_a_display_path_resolves_too(core):
    """The display spelling (`channel(5)`) is concrete as well: it resolves
    to the same node."""
    view = StubView(channelFamily())
    node, family = core._resolvePathNode(
        view, 'hard_x_rays/channel(5)/radiance/data')
    assert family is None
    assert node.getDataName() == CONCRETE_PATH


def test_a_path_no_node_holds_matches_nothing(core):
    """A leaf the tree does not hold is `(None, None)`, not a family: the
    family answer is for a spelling that names real nodes parametrically."""
    view = StubView(channelFamily())
    node, family = core._resolvePathNode(view, NO_MATCH)
    assert node is None
    assert family is None


def test_the_occurrence_filter_applies_to_the_family_scan(core):
    """The resolver honours the occurrence it is given: a family path asked
    for an occurrence the nodes are not in matches nothing."""
    view = StubView(channelFamily())
    node, family = core._resolvePathNode(view, FAMILY_PATH, occurrence=0)
    assert node is None
    assert family is not None and len(family) == 38
    node, family = core._resolvePathNode(view, FAMILY_PATH, occurrence=7)
    assert node is None
    assert family is None


# ------------------------------------- the reading gestures' resolution point

def test_node_for_path_refuses_the_family_by_name(core):
    """`get_signal` and `describe_node` resolve through `_nodeForPath`: the
    family path is refused by name there too -- the family, how many nodes
    it holds, and the concrete spelling to use -- rather than read as
    channel 0."""
    view = StubView(channelFamily())
    with pytest.raises(ValueError) as refused:
        core._nodeForPath(view, FAMILY_PATH)
    message = str(refused.value)
    assert FAMILY_PATH in message
    assert '38' in message, 'the refusal names how many nodes the family holds'
    assert 'hard_x_rays.channel[0].radiance.data' in message, \
        'the refusal names the concrete spelling to use instead'
    assert 'family' in message


def test_node_for_path_takes_the_concrete_one(core):
    view = StubView(channelFamily())
    node = core._nodeForPath(view, CONCRETE_PATH)
    assert node.getDataName() == CONCRETE_PATH


def test_node_for_path_keeps_its_not_found_refusal(core):
    """The family refusal is not a blanket: a path no node holds in any
    spelling is still refused as "not a leaf of the case", not as a family."""
    view = StubView(channelFamily())
    with pytest.raises(ValueError) as refused:
        core._nodeForPath(view, NO_MATCH)
    assert 'not a leaf of the case' in str(refused.value)