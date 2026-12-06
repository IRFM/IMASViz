# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""A panel says which element of which array it holds.

The ask: « dans les plots de type table plot, les legendes n'indiquent pas les
valeurs d'indice des AOS dans les chemins IMAS. Par exemple, on lit
`magnetics.flux_loop[i].flux.data` mais 'i' n'est pas remplacee par sa valeur ».
Measured on the reference case (WEST 54924 run 0, DD 3.35.0), the panel of that
path answered:

    title  = 'magnetics.flux_loop[i].flux.data'
    legend = ['magnetics.flux_loop[3].flux.data']

The curve *inside* the plot had carried the index since `be6a38fd`; the words
over the panel -- the only ones a panel gives to say what it holds, and what a
page of 50 panels is actually read by -- kept the loop letter of the parametrized
path. `[i]` says the curve came from some element of `flux_loop` and not which,
which is exactly the question a Table Plot View of two elements of one array
asks.

The same reading gave the second half: a panel's band of controls moves the
element its read takes, and nothing moved the words with it. Dragged from slice 0
to slice 42, a panel of `equilibrium.time_slice[0].profiles_1d.pressure` drew
slice 42 under a legend still saying `(t = 32.1337 s)` -- the instant of slice 0.

One rule for the title, the legend and the re-read, and it is the one
`elementLabel` already carries for a curve figure: spell the arrays the panel
pins, leave the array its curve runs along -- substituting the swept one would
label a whole time base with one index, and the fourth test is there to keep
that substitution from being "fixed" back in.
"""

import pytest

from mcp_server.core import McpGuiCore

from conftest import (CASE_DATA_DICTIONARY_VERSION, CASE_URI,
                      case_uri_or_skip)

FLUX_3 = 'magnetics.flux_loop[3].flux.data'
FLUX_9 = 'magnetics.flux_loop[9].flux.data'
PRESSURE = 'equilibrium.time_slice[0].profiles_1d.pressure'

pytestmark = [pytest.mark.case, pytest.mark.ui]


@pytest.fixture(scope='module')
def core(qapp, tmp_path_factory):
    """One self-contained session: the case open, magnetics and equilibrium loaded."""
    if case_uri_or_skip() is None:
        pytest.skip('reference case not reachable: %s' % CASE_URI)
    home = tmp_path_factory.mktemp('panelSaysItsElementHome')
    patch = pytest.MonkeyPatch()
    patch.setenv('HOME', str(home))
    session = McpGuiCore()
    session.open_case(CASE_URI, CASE_DATA_DICTIONARY_VERSION)
    session.load_ids(CASE_URI, 'magnetics', 0)
    session.load_ids(CASE_URI, 'equilibrium', 0)
    try:
        yield session
    finally:
        for key in list(getattr(session.api, 'figureframes', []) or {}):
            try:
                session.close_window(key)
            except Exception:
                pass
        patch.undo()


def _table(core, *paths):
    """A Table Plot View of exactly these paths, the selection replaced each time.

    `McpGuiCore.plot_table` selects additively, so a second call in one session
    draws the panels of the first as well; the ask here is about one page of
    panels, so the selection is replaced before it is asked for.
    """
    core.select_signals(CASE_URI, list(paths), additive=False)
    answer = core.plot_table(CASE_URI, list(paths))
    return core.api.figureframes[answer['figure']]


def _only(frame):
    """The single panel of a page asked for one quantity.

    Matched by count, not by path: the tree's parametrized path spells an array
    with its loop letter (`flux_loop[i]`, `time_slice[itime]`), so it is not the
    spelling an ask carries, and the panels of a page come out in ask order.
    """
    assert frame.panelCount() == 1, repr(frame)
    return frame.panels()[0]


def _title(panel):
    return panel.plotItem().titleLabel.text


def _legends(panel):
    legend = panel.plotItem().legend
    if legend is None or not legend.items:
        return []
    return [text.text for _sample, text in legend.items]


def test_the_title_spells_the_index_of_the_array_the_panel_pins(core):
    """The ask itself: the words over the panel name the element, not the loop letter."""
    panel = _only(_table(core, FLUX_3))
    assert _title(panel) == 'magnetics.flux_loop[3].flux.data', _title(panel)
    # One reading, so the panel cannot say one thing over the plot and another
    # inside it.
    assert _legends(panel) == [_title(panel)], _legends(panel)


def test_two_elements_of_one_array_are_two_titles(core):
    """The point of the ask: a page holding two elements of one array has to say which.

    Two panels of one array carry the same array name, and a panel pins its
    array on a control whose row says the number only when it is looked at --
    the title is what the page is read by.
    """
    frame = _table(core, FLUX_3, FLUX_9)
    titles = sorted(_title(panel) for panel in frame.panels())
    assert titles == ['magnetics.flux_loop[3].flux.data',
                      'magnetics.flux_loop[9].flux.data'], titles


def test_the_words_follow_the_panel_own_control(core):
    """The band under a panel moves the element its read takes; the words move with it.

    Measured before: dragging `time_slice` from 0 to 42 moved the curve and left
    the title at `[0]` and the legend at `(t = 32.1337 s)`, the instant of the
    slice the panel no longer held. The row of the band is not enough either --
    it says the slice number, never when it was taken.
    """
    panel = _only(_table(core, PRESSURE))
    assert _title(panel) == 'equilibrium.time_slice[0].profiles_1d.pressure'
    before = _legends(panel)
    assert before == [
        'equilibrium.time_slice[0].profiles_1d.pressure (t = 32.1337 s)'], before

    key = list(panel.sliceControls.keys())[0]
    panel.sliceControls.setIndex(key, 42)

    assert _title(panel) == 'equilibrium.time_slice[42].profiles_1d.pressure', \
        _title(panel)
    after = _legends(panel)
    assert after != before, after
    assert after[0].startswith('equilibrium.time_slice[42].profiles_1d.pressure'), after
    assert after[0].endswith(' s)'), after
    # A different slice of this case is a different instant: 32,1337 s belongs to
    # slice 0, and no words on the panel may still be saying it.
    assert '32.1337' not in after[0], after


def test_an_array_the_curve_runs_along_keeps_its_letter(core):
    """The other half of the rule: the swept array is not spelled with one index.

    Asked along time, the panel's curve *is* the dynamic array -- 49 points, one
    per slice -- and its band holds the coordinate instead. Naming one element
    there would be a statement about 49 of them, so the placeholder stays, in
    the title as in the legend.
    """
    core.select_signals(CASE_URI, [PRESSURE], additive=False)
    answer = core.plot_table(CASE_URI, [PRESSURE], plot_axis='TIME')
    panel = _only(core.api.figureframes[answer['figure']])
    assert _title(panel) == \
        'equilibrium.time_slice[itime].profiles_1d.pressure', _title(panel)
    assert _legends(panel) == [_title(panel)], _legends(panel)
    # What the panel pins is the coordinate, not the array: the band says so.
    assert all(key[0] != 'AOS' for key in panel.sliceControls.keys()), \
        panel.sliceControls.keys()
