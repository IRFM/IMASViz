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
"""The bare plot asks the occurrence the schema promises, not the one loaded first.

`plot` declares ONE `occurrence` for its six modes, `default: 0`, and the
shared note says "0 left out". `plot_slice` and `plot_slices` honoured it.
`plot_one` did not: its default was `None` until 2026-12-05, and None is
not a number -- `_nodeForPath` skips its occurrence filter on None and
answers the first node of the tree carrying the spelling, so the bare call
drew whichever occurrence was LOADED FIRST.

Measured on the reference case, where `equilibrium` sits at occurrences
[0, 1, 2, 3] and `equilibrium.time_slice[0].profiles_1d.f` is held at 0
and 2:

    loaded 0 then 2   ->  the bare call answered occurrence 0
    loaded 2 then 0   ->  the bare call answered occurrence 2

while the schema promised 0 both times. The divergence is invisible on a
case that holds one occurrence per IDS, which is why it survived from
`280fcb8e` (2026-11-29, the commit that made None load-bearing) to a test
that had been red the whole time -- `test_177`, which compares the
table's `default` against the gesture's signature.

So this file loads occurrence 2 BEFORE occurrence 0, which is the order
that exposed it, and asks three things of that order: that the six modes
of the one entry agree on the default, that a leaf only another occurrence
holds is refused BY NAME rather than drawn from elsewhere, and that the
ordinary draw of occurrence 0 still works.
"""

import inspect

import pytest

from imasviz.VizAgent.core import McpGuiCore
from imasviz.VizAgent.tools import actionsOf, resolveCall
from imasviz.VizUtils import QVizPreferences

from conftest import CASE_DATA_DICTIONARY_VERSION, CASE_URI, case_uri_or_skip

IDS_NAME = 'equilibrium'
# Held at occurrence 0 AND 2, so it cannot tell the two apart on its own.
SHARED_LEAF = 'equilibrium.time_slice[0].profiles_1d.f'
# A constraints page is never drawn in a test -- it is the one group longer
# than a page and drawing it costs 45 s. Nothing here draws it either, but
# the leaf below is looked for outside it all the same.
NEVER = '.constraints.'

pytestmark = [pytest.mark.case, pytest.mark.ui]


@pytest.fixture(scope='module')
def core(qapp, tmp_path_factory):
    """The case with occurrence 2 loaded FIRST.

    That order is the point of this file: under the old `None` default the
    first node of the tree carrying a spelling was occurrence 2's, so the
    bare call reached it.

    The skeleton tree, ``Show_empty_nodes`` 1 (chantier 6.9). The leaf only
    occurrence 2 holds is one the case declares but holds no data at, so the
    pruned default -- a load builds the families the case is filled at --
    drops it and this file is left nothing to ask about; the question below
    is the occurrence filter of the bare plot, which pruning does not touch,
    and the skeleton builds every declared leaf so the precondition stands
    as it did before the policy. The read the skeleton skips is one the
    refusal never reaches.
    """
    if case_uri_or_skip() is None:
        pytest.skip('reference case not reachable: %s' % CASE_URI)
    home = tmp_path_factory.mktemp('bareOccurrenceHome')
    patch = pytest.MonkeyPatch()
    patch.setenv('HOME', str(home))
    previous = QVizPreferences.Show_empty_nodes
    QVizPreferences.Show_empty_nodes = 1
    session = McpGuiCore()
    session.open_case(CASE_URI, CASE_DATA_DICTIONARY_VERSION)
    session.load_ids(CASE_URI, IDS_NAME, 2)
    session.load_ids(CASE_URI, IDS_NAME, 0)
    try:
        yield session
    finally:
        QVizPreferences.Show_empty_nodes = previous
        patch.undo()


def _aliasesOf(core, view, occurrence):
    """Every spelling the tree answers for one occurrence."""
    found = set()
    for node in view.signalsList:
        if node.getOccurrence() != occurrence:
            continue
        found.update(core._aliasesOf(node))
    return found


def _aLeafOfTheOtherOccurrenceOnly(core):
    """A leaf occurrence 2 holds and occurrence 0 does not.

    Looked for rather than spelled: the set depends on what the two
    occurrences of this case hold, and a hardcoded path would be a claim
    about that set rather than a question asked of it.
    """
    view = core._viewForUri(CASE_URI)
    held_by_zero = _aliasesOf(core, view, 0)
    for alias in sorted(_aliasesOf(core, view, 2) - held_by_zero):
        if NEVER not in alias:
            return alias
    pytest.skip('no leaf of occurrence 2 outside %s' % NEVER)


def test_the_six_modes_of_the_one_entry_agree_on_the_default(core):
    """One entry, one default.

    The table spells `occurrence` once for the whole `plot` group, so a
    member that answers something else is a mode the schema cannot
    describe -- which is what `plot_one` was, at None against the table's
    0. Asked of the members the actions resolve to, not of a list written
    here: the list is what went stale in `test_133`.
    """
    declared = {}
    for action in actionsOf('plot'):
        member = resolveCall('plot', {'mode': action})[0]
        method = getattr(McpGuiCore, member, None)
        if method is None:
            continue
        parameter = inspect.signature(method).parameters.get('occurrence')
        if parameter is None:
            continue
        declared[member] = parameter.default
    assert declared, 'no member of the drawing takes an occurrence'
    disagreeing = ['%s answers %r' % (member, default)
                   for member, default in declared.items()
                   if default != 0]
    assert not disagreeing, \
        ('the plot entry declares one occurrence for its modes and these '
         'answer another: %s' % '; '.join(disagreeing))


def test_a_leaf_only_another_occurrence_holds_is_refused_by_name(core):
    """The bare call does not reach into the occurrence it was not asked for.

    Before the fix this leaf was DRAWN -- it sits in occurrence 2's tree,
    which is the first one loaded here, and None skipped the filter that
    would have kept it out. The refusal is the named one, and it lists the
    occurrences the case does hold so the next call is not a guess.
    """
    leaf = _aLeafOfTheOtherOccurrenceOnly(core)
    with pytest.raises(ValueError) as caught:
        core.plot_one(CASE_URI, leaf)
    text = str(caught.value)
    assert leaf in text, 'the refusal must name the leaf it refused: %s' % text
    assert 'occurrence 0' in text, \
        'the refusal must say which occurrence was asked: %s' % text
    assert '0, 1, 2, 3' in text, \
        'the refusal must list what the case holds, not send a retry: %s' % text


def test_the_ordinary_draw_of_the_asked_occurrence_still_works(core):
    """The other half: pinning the default did not break the plain path.

    A filled curve leaf of occurrence 0, asked with the word left out,
    still draws. Without this the two tests above would pass on a
    `plot_one` that refuses everything.
    """
    # The whole tree, as test_204 asks it: a narrowed query comes back in
    # tree order, and with occurrence 2 loaded first its leaves are the
    # first ones -- a limit of 200 finds no occurrence-0 curve at all,
    # which reads as "nothing to draw" rather than as a bad question.
    hits = core.search_nodes(CASE_URI, query='', ids_name=IDS_NAME,
                             limit=20000)
    filled = [hit for hit in hits
              if hit.get('filled') and hit.get('kind') == 'curve'
              and hit.get('occurrence') == 0 and NEVER not in hit['path']]
    if not filled:
        pytest.skip('no filled curve of occurrence 0 to draw')
    leaf = filled[0]['path']
    answer = core.plot_one(CASE_URI, leaf)
    assert answer.get('drawing'), \
        'the bare call must still draw occurrence 0: %s' % answer