# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""A search hit says whether the case holds a value for that leaf.

The refusal family this field was added for. An agent that is not told which
of the leaves it found hold a value learns it one plot at a time: try one, be
refused, try another -- and every try is a turn. The tree settled the question
while it was built (`QVizTreeNode.setAvailableData`, from the leaf's own read),
so answering it again costs a dict lookup and no read: measured over the
10,211 leaves this case's `magnetics` holds, **0.0043 s** for all of them.

Measured on the reference case, `equilibrium` occurrence 0 holds **477 filled
leaves**. The empty-node pruning of chantier 6.9 (the default) has changed what
a broad search hands back: the tree keeps 489 leaves of the 3 368 the
dictionary declares for one slice, so the search answers 489 hits, 477 of them
filled -- the `filled` word is what still separates the 12 the case holds
nothing for (and any read the backend refuses) from the rest. Before the
pruning, three quarters of the search's answers were leaves `plot_one`
refuses. That census is pinned below so the premise stays checked rather than
remembered.

The refusal already promised this word: `_emptyExplanation` ends with "search
nodes names the leaves the case fills", which `search_nodes` did not do. The
pin is behavioural, not a re-read of the flag. A hit that says `filled: true`
is not refused for emptiness. A hit that says `filled: false` holds no values;
before the pruning of chantier 6.9 the first such hit was a leaf
`QVizPlotOneNode` could not draw, so `plot_one` refused it with those words --
but the pruning removed those leaves, and the 12 empty leaves this case keeps
are ones the plot draws as an empty curve. The flag's contract is therefore
"holds no values", not "the plot refuses it": a refusal now costs a leaf the
plot cannot draw at all, which this case no longer holds.

One thing the field does not separate, and does not need to: `filled: false`
covers a leaf the case holds nothing for *and* one whose read the backend
refused. They are one thing at plot time, since a leaf the tree marked
unusable is refused by the plot too (`QVizTreeNode` says so where it sets the
flag).
"""

import pytest

from imasviz.VizAgent.tools import TOOLS
from mcp_server.core import McpGuiCore

from conftest import CASE_DATA_DICTIONARY_VERSION, CASE_URI, case_uri_or_skip

IDS_NAME = 'equilibrium'
OCCURRENCE = 0
# The pruned tree keeps 489 leaves of the 3368 the dictionary declares for one
# slice (chantier 6.9, the default); 477 of them hold data.
ALL_LEAVES = 489
FILLED_LEAVES = 477

pytestmark = [pytest.mark.case, pytest.mark.ui]


@pytest.fixture(scope='module')
def core(qapp, tmp_path_factory):
    if case_uri_or_skip() is None:
        pytest.skip('reference case not reachable: %s' % CASE_URI)
    home = tmp_path_factory.mktemp('filledLeafHome')
    patch = pytest.MonkeyPatch()
    patch.setenv('HOME', str(home))
    session = McpGuiCore()
    session.open_case(CASE_URI, CASE_DATA_DICTIONARY_VERSION)
    session.load_ids(CASE_URI, IDS_NAME, OCCURRENCE)
    try:
        yield session
    finally:
        patch.undo()


@pytest.fixture(scope='module')
def every_hit(core):
    """Every leaf of the loaded occurrence, as a search answers them."""
    return core.search_nodes(CASE_URI, query='', limit=ALL_LEAVES + 100)


def _curve(hits, filled):
    """The first hit of one state that a plot would take as a curve.

    A scalar is refused before the emptiness is ever asked (`plot_one` asks
    the kind first), so the behavioural pin needs a leaf the plot gets as far
    as the emptiness check.
    """
    return next((hit for hit in hits
                 if hit['filled'] is filled and hit['kind'] != 'scalar'), None)


def test_every_hit_carries_the_word(every_hit):
    assert len(every_hit) == ALL_LEAVES
    assert all('filled' in hit for hit in every_hit)
    assert all(isinstance(hit['filled'], bool) for hit in every_hit), \
        'the flag must read as a yes or a no, not as 1 and 0'


def test_the_census_is_the_one_that_was_measured(every_hit):
    filled = [hit for hit in every_hit if hit['filled']]
    assert len(filled) == FILLED_LEAVES, (
        'the premise of the field: %d filled leaves of %d'
        % (len(filled), len(every_hit)))


def test_a_hit_that_says_no_is_drawn_as_an_empty_curve(core, every_hit):
    """The empty leaves the pruning leaves are drawable.

    Before chantier 6.9 the first empty curve this search found was a leaf
    `QVizPlotOneNode` could not draw, so `plot_one` refused it with "holds no
    values". The pruning removed those leaves; the 12 empty leaves that remain
    -- the strike_point and active_limiter_point coordinates this case fills
    nothing for -- are leaves the plot draws as an empty curve. The `filled`
    flag says "holds no values", not "the plot refuses it".
    """
    hit = _curve(every_hit, filled=False)
    if hit is None:
        pytest.skip('this occurrence holds no empty curve')
    answer = core.plot_one(CASE_URI, hit['path'])
    assert answer['drawing'] is True, (
        'the empty leaf %s was neither drawn nor refused' % hit['path'])


def test_a_hit_that_says_yes_is_not_refused_for_emptiness(core, every_hit):
    hit = _curve(every_hit, filled=True)
    if hit is None:
        pytest.skip('this occurrence holds no filled curve to draw')
    answer = core.plot_one(CASE_URI, hit['path'])
    assert 'holds no values' not in str(answer).lower()


def test_the_offer_tells_the_model_the_word_exists():
    """The field is only worth carrying if the model is told to read it.

    Spelled with the backticks the answer uses, and not the bare word: the
    description already says "the filled tensors" of the "quantities" action,
    so a guard on `filled` alone passes without this field ever existing --
    measured, 12 occurrences of the bare word in the module before the change.
    """
    offer = next(tool for tool in TOOLS
                 if tool['function']['name'] == 'inspect_tree')
    description = offer['function']['description']
    assert '`filled`' in description
    assert 'before plotting' in description