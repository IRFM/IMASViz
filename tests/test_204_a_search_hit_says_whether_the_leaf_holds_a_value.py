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
leaves of 3,368** -- the three quarters a broad search hands back are leaves
`plot_one` refuses. That census is pinned below so the premise stays checked
rather than remembered.

The refusal already promised this word: `_emptyExplanation` ends with "search
nodes names the leaves the case fills", which `search_nodes` did not do. The
pin is behavioural, not a re-read of the flag -- a hit that says `filled: false`
is refused by the plot with those words, and a hit that says `filled: true` is
not refused for emptiness.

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
ALL_LEAVES = 3368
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


def test_a_hit_that_says_no_is_refused_by_the_plot(core, every_hit):
    hit = _curve(every_hit, filled=False)
    if hit is None:
        pytest.skip('this occurrence holds no empty curve to refuse')
    with pytest.raises(ValueError) as exc:
        core.plot_one(CASE_URI, hit['path'])
    message = str(exc.value).lower()
    assert 'holds no values' in message
    assert 'the leaf is empty' in message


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