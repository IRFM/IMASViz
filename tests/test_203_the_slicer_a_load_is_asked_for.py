# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The word a load is asked for, and the slicer the module holds.

`slices` reaches `QVizLoadOccurrence` through one table,
`imasviz.VizAgent.core._SLICERS`: the word a call spells ("first", "all") on
one side, the attribute of `VizTimeSlices` that stands for it on the other.
The two are **not** the same vocabulary -- the module holds `ALL_SLICES`,
plural -- and a name that table gets wrong is not a wrong slice but an
`AttributeError` raised where the load belongs, because the `getattr` runs
before `QVizLoadOccurrence` is ever built.

Measured before this file existed: `manage_idss(action="load", slices="all")`
answered `module 'imasviz.VizDataAccess.VizTimeSlices' has no attribute
'ALL_SLICE'` on every face -- 14 lines of it across the transcripts of
`~/.imasviz`, the last of them on 2026-12-05 -- while `test_42` and `test_46`
passed, because both import `ALL_SLICES` from the module directly and neither
goes through the table. The gap was the seam, and the seam is what this file
asks.

Three things are pinned without a case, and one on the reference case:

* every word the **wire** offers for `slices` is a word the table answers --
  a word added to the schema and not to the table is a call refused inside
  Python, not refused by name;
* every word the table answers **resolves** on `VizTimeSlices`, and to a
  `QVizTimeSliceSelection` -- the rename guard;
* the two selections are **not the same object**, so "all" cannot pass for
  "first" behind a name that resolves;
* and on the case, a load asked for "all" keeps more than the one slice a
  plain load keeps. The exact count belongs to `test_46` (23 817 signals
  after the pruning of chantier 6.9); what this one asks is that the word
  reached the slicer.
"""

import pytest

from imasviz.VizAgent.core import ALL, FIRST, _SLICERS
from imasviz.VizAgent.tools import parametersOf
from imasviz.VizDataAccess import VizTimeSlices
from imasviz.VizDataAccess.VizTimeSlices.QVizTimeSliceSelection import \
    QVizTimeSliceSelection

from conftest import (CASE_DATA_DICTIONARY_VERSION, CASE_URI,
                      case_uri_or_skip)

IDS_NAME = 'equilibrium'
#: What a plain load of occurrence 0 keeps -- the pruned count of chantier 6.9
#: (the dictionary declares 3368; the tree keeps only the filled families). A
#: load asked for "all" has to keep more than this, or the word never reached
#: the slicer and the load fell back on the slice a plain load keeps.
ONE_SLICE_SIGNALS = 489


# ------------------------------------------------------- the seam, no case


def test_every_word_the_wire_offers_is_a_word_the_table_answers():
    """The enum of the schema and the keys of the table are the same words.

    `manage_idss` offers `slices` as an enum and `load_ids` is the gesture
    behind `action="load"`, so the words a caller may spell are read off the
    row the parameter checks are asked with. A word on the wire and not in
    the table is a call that passes every check on the way and then dies in
    Python on a `KeyError`; a word in the table and not on the wire is a
    gesture no face can ask for.
    """
    offered = parametersOf('load_ids')['properties']['slices']['enum']

    assert sorted(offered) == sorted(_SLICERS), (
        'the schema offers %s and the table answers %s'
        % (sorted(offered), sorted(_SLICERS)))


def test_every_slicer_the_table_names_resolves_on_the_module():
    """Every attribute the table names is one the module holds.

    This is the guard the bug slipped through: `ALL_SLICE` resolved on
    nothing, and nothing asked the question until a call spelled "all".
    """
    for word, attribute in sorted(_SLICERS.items()):
        selection = getattr(VizTimeSlices, attribute, None)
        assert selection is not None, (
            'the table sends the word "%s" to VizTimeSlices.%s, which the '
            'module does not hold: it answers %s'
            % (word, attribute,
               ', '.join(name for name in dir(VizTimeSlices)
                         if 'SLICE' in name.upper())))
        assert isinstance(selection, QVizTimeSliceSelection), (
            'VizTimeSlices.%s is a %s, not a time slice selection'
            % (attribute, type(selection).__name__))


def test_the_two_selections_are_not_the_same_one():
    """`all` is not `first` wearing another name.

    A table that sent both words to one selection would pass the guard above
    and answer the wrong tree: the whole point of the word is how much of the
    dynamic array the walk keeps.
    """
    first = getattr(VizTimeSlices, _SLICERS[FIRST])
    whole = getattr(VizTimeSlices, _SLICERS[ALL])

    assert first is not whole
    assert str(first) != str(whole), (
        'both words answer "%s"' % first)


# ---------------------------------------------------------- on the case


@pytest.fixture(scope='module')
def session(qapp, tmp_path_factory):
    """One session of the core, on its own, with `HOME` of its own.

    The suite does not isolate `$HOME`, and the helpers read it when they are
    called: the fixture of `test_100`, for the same reason. This file opens
    the case itself rather than sharing that module's session, because the
    load it asks for is the widest one the case holds.
    """
    if case_uri_or_skip() is None:
        pytest.skip('reference case not reachable: %s' % CASE_URI)
    from mcp_server.core import McpGuiCore

    home = tmp_path_factory.mktemp('slicerHome')
    patch = pytest.MonkeyPatch()
    patch.setenv('HOME', str(home))
    core = McpGuiCore()
    core.open_case(CASE_URI, CASE_DATA_DICTIONARY_VERSION)
    try:
        yield core
    finally:
        patch.undo()


@pytest.mark.case
@pytest.mark.ui
def test_a_load_asked_for_all_the_slices_keeps_more_than_one(session):
    """`slices="all"` loads, and the word reached the slicer.

    Before the table was corrected this call raised
    `AttributeError: module ... has no attribute 'ALL_SLICE'` -- the failure
    is raised before `QVizLoadOccurrence` is built, so no window, no tree and
    no log line came with it: the call simply died. What it answers now is a
    view holding every time slice of the occurrence, which is more than the
    489 signals a plain load keeps after the pruning of chantier 6.9.
    """
    answer = session.load_ids(CASE_URI, IDS_NAME, 0, slices=ALL)

    assert answer['already'] is False
    assert answer['signals'] > ONE_SLICE_SIGNALS, (
        'a load asked for "all" kept %d signals, which is what a plain load '
        'keeps: the word did not reach the slicer' % answer['signals'])


@pytest.mark.case
@pytest.mark.ui
def test_a_word_the_table_does_not_hold_is_refused_by_name(session):
    """A third word is refused in words, not as a `KeyError`.

    The check runs before the slicer is asked for, so the refusal names the
    two words the gesture answers -- which is what a caller can act on, and
    what an unhandled `KeyError: 'whole'` is not.
    """
    with pytest.raises(ValueError) as refused:
        session.load_ids(CASE_URI, IDS_NAME, 0, slices='whole')

    assert '"first" or "all"' in str(refused.value), refused.value