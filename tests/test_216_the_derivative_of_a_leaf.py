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

"""The slope of one leaf, from the pure read to the offered action.

`test_201` pins the coupling math on synthetic signals and `test_202` its
wiring; this is the same pair for the derivative:

* **pure** (`VizAnalysis.derivatives`) -- the slope of a ramp is its slope,
  of a parabola the line its tangent follows, of a sine the cosine beside
  it; a series too short, paired wrongly or not on an increasing clock is
  refused by the reason it is; the answer carries the facts and **no
  arrays** -- the series itself is on the figure, the way the windowed
  coupling keeps its contract;
* **surface** -- `derivative` is an action of `analyze_signal`, its row
  takes `uri` and `path` and offers `along`, `indices` and `figure_key`,
  and `resolveCall` hands the action to the gesture of that name;
* **on the case** -- the facts of a filled magnetics leaf, and the slope
  curve drawn on a curve figure under the name the ask carries.
"""

import numpy as np
import pytest

from imasviz.VizAnalysis.derivatives import derivative, slope
from imasviz.VizAgent.tools import (TOOLS, ACTION_PARAMETERS, actionsOf,
                                    resolveCall)

pytestmark = pytest.mark.ui

FLUX = 'magnetics.flux_loop[3].flux.data'
IDS_NAME = 'magnetics'


# --------------------------------------------------------------- the pure read

def test_the_slope_of_a_ramp_is_its_slope():
    x = np.linspace(0.0, 2.0, 21)
    y = 3.0 * x + 1.0
    block = derivative(x, y)
    assert block['min'] == pytest.approx(3.0)
    assert block['max'] == pytest.approx(3.0)
    assert block['mean'] == pytest.approx(3.0)
    assert block['rms'] == pytest.approx(3.0)
    assert block['samples'] == 21
    assert block['span'] == pytest.approx((0.0, 2.0))


def test_the_slope_of_a_parabola_runs_along_its_tangent():
    x = np.linspace(-2.0, 2.0, 401)
    y = x ** 2
    block = derivative(x, y)
    # The slope of x^2 is 2x: steepest down at the left end, steepest up at
    # the right, and through zero in the middle.
    assert block['at_min'] == pytest.approx(-2.0, abs=0.05)
    assert block['min'] == pytest.approx(-4.0, abs=0.1)
    assert block['at_max'] == pytest.approx(2.0, abs=0.05)
    assert block['max'] == pytest.approx(4.0, abs=0.1)
    assert block['mean'] == pytest.approx(0.0, abs=0.05)


def test_the_slope_of_a_sine_is_the_cosine_beside_it():
    x = np.linspace(0.0, np.pi, 361)
    y = np.sin(x)
    xs, dy = slope(x, y)
    # Central differences are second order: at 1 degree of sampling the
    # cosine they answer is the cosine to better than a thousandth.
    assert np.max(np.abs(dy - np.cos(xs))) < 1e-3


def test_a_series_too_short_is_refused_by_its_reason():
    with pytest.raises(ValueError, match='least 3'):
        derivative([0.0, 1.0], [0.0, 1.0])


def test_two_arrays_of_different_lengths_are_refused():
    with pytest.raises(ValueError, match='must match'):
        derivative([0.0, 1.0, 2.0], [0.0, 1.0])


def test_a_clock_that_does_not_increase_is_refused():
    with pytest.raises(ValueError, match='strictly increasing'):
        derivative([0.0, 2.0, 1.0], [0.0, 1.0, 2.0])


def test_a_nan_pair_keeps_its_neighbour_out():
    x = np.linspace(0.0, 1.0, 11)
    y = 2.0 * x
    y[5] = float('nan')
    block = derivative(x, y)
    # Ten points left, the slope of the ramp they still spell.
    assert block['samples'] == 10
    assert block['min'] == pytest.approx(2.0, abs=0.2)
    assert block['max'] == pytest.approx(2.0, abs=0.2)


def test_the_answer_carries_the_facts_and_no_arrays():
    x = np.linspace(0.0, 1.0, 11)
    block = derivative(x, 5.0 * x)
    for key in ('method', 'samples', 'span', 'min', 'at_min', 'max',
                'at_max', 'mean', 'rms'):
        assert key in block, key
    assert 'x' not in block and 'y' not in block and 'dy' not in block, \
        'the series itself belongs on the figure, not in the answer'


# ------------------------------------------------------------- the offered ask

def test_derivative_is_an_action_of_the_signal_group():
    assert 'derivative' in actionsOf('analyze_signal')
    tool = next(t for t in TOOLS
                if t['function']['name'] == 'analyze_signal')
    assert 'derivative' in \
        tool['function']['parameters']['properties']['action']['enum']


def test_the_row_takes_the_leaf_and_offers_the_addressing():
    row, required = ACTION_PARAMETERS['derivative']
    assert required == ('uri', 'path')
    assert set(row) == {'uri', 'path', 'along', 'indices', 'figure_key'}


def test_the_call_resolves_to_the_gesture_of_that_name():
    member, args = resolveCall(
        'analyze_signal',
        {'action': 'derivative', 'uri': 'imas:hdf5?path=/case',
         'path': FLUX, 'figure_key': 'SlicesPlot1'})
    assert member == 'derivative'
    assert args == {'uri': 'imas:hdf5?path=/case', 'path': FLUX,
                    'figure_key': 'SlicesPlot1'}


# ------------------------------------------------------------------ on the case

@pytest.fixture(scope='module')
def core(qapp, tmp_path_factory):
    """One self-contained session: the case open and magnetics loaded, the
    way `test_202` keeps its session."""
    from conftest import CASE_DATA_DICTIONARY_VERSION, CASE_URI, case_uri_or_skip
    from mcp_server.core import McpGuiCore
    if case_uri_or_skip() is None:
        pytest.skip('reference case not reachable: %s' % CASE_URI)
    home = tmp_path_factory.mktemp('derivativeHome')
    patch = pytest.MonkeyPatch()
    patch.setenv('HOME', str(home))
    session = McpGuiCore()
    session.open_case(CASE_URI, CASE_DATA_DICTIONARY_VERSION)
    session.load_ids(CASE_URI, IDS_NAME, 0)
    try:
        yield session
    finally:
        for key in list(getattr(session.api, 'figureframes', []) or {}):
            try:
                session.close_window(key)
            except Exception:
                pass
        patch.undo()


def test_the_facts_of_a_filled_leaf(core):
    from conftest import CASE_URI
    out = core.derivative(CASE_URI, FLUX)
    assert out['path'] == FLUX
    assert out['samples'] > 3
    assert out['span'][0] < out['span'][1]
    assert out['min'] <= out['mean'] <= out['max']
    assert np.isfinite([out['min'], out['max'], out['mean'],
                        out['rms']]).all()
    # The contract holds on the case too: the series is not in the answer.
    assert 'x' not in out and 'dy' not in out and 'y' not in out


def test_the_slope_is_drawn_on_the_figure_it_is_asked_for(core):
    from conftest import CASE_URI
    first = core.plot_one(CASE_URI, FLUX)
    key = first['figure']
    before = len(core.api.figureframes[key].styleCurves())
    out = core.derivative(CASE_URI, FLUX, figure_key=key)
    assert out['figure'] == key
    frame = core.api.figureframes[key]
    names = [item.name() for item in frame.styleCurves()]
    assert len(names) == before + 1
    assert 'd/dx of %s' % FLUX in names