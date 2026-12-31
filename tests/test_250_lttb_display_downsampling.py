# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""LTTB downsampling of the one-dimensional answers `GetSignal` hands back.

Two layers are pinned here, the way the code is built: the pure
algorithm (`VizAnalysis/lttb.py`, no Qt, no IMAS) on synthetic
signals, and the cap the tensor access applies on top of it -- one
sample per pixel of the frame's viewport, an explicit `max_points`
when a caller asks for it, and no cap at all for a value read
(`max_points=0`). A two-dimensional answer (a picture) is never
reduced, and a sample that is not finite leaves the answer whole.

The reference-case numbers are the ones frozen in
`test_18_case_readings.py`: `tf.b_field_tor_vacuum_r.data` holds
17 344 samples, the first and the last of them named there.
"""

import os
import types

import numpy as np
import pytest

from imasviz.VizAnalysis.lttb import downsample_lttb, lttb_indices
from imasviz.VizDataAccess.QVizTensorDataAccess import (
    FALLBACK_DISPLAY_WIDTH, MAX_DISPLAY_POINTS, MIN_DISPLAY_POINTS,
    QVizTensorDataAccess)
from imasviz.VizUtils import QVizPreferences

from support.caseTrees import leafByText, nodeAsTheBuilderBuildsIt
from support.fakes import FakeTreeView

TF_SAMPLES = 17344
TF_TIME_FIRST = 1.83577299118042
TF_TIME_LAST = 74.6867446899414
TF_FIELD_FIRST = -9.109991073608398
TF_FIELD_LAST = -9.109155654907227


# ------------------------------------------------------------- the algorithm

def test_lttb_keeps_exactly_threshold_samples_with_first_and_last():
    x = np.arange(1000, dtype=float)
    y = np.sin(x / 20.0)
    indices = lttb_indices(x, y, 50)
    assert len(indices) == 50
    assert indices[0] == 0 and indices[-1] == 999
    assert np.all(np.diff(indices) > 0)  # strictly increasing, no repeats
    assert indices.min() >= 0 and indices.max() <= 999
    rx, ry = downsample_lttb(x, y, 50)
    assert len(rx) == len(ry) == 50
    np.testing.assert_allclose(rx, x[indices])
    np.testing.assert_allclose(ry, y[indices])


def test_lttb_keeps_a_spike_a_stride_would_drop():
    # One sample stands 100 above a flat line, between two samples the
    # stride of a uniform decimation to 10 points never visits.
    x = np.arange(100, dtype=float)
    y = np.zeros(100)
    y[37] = 100.0
    indices = lttb_indices(x, y, 10)
    assert 37 in indices
    assert 0 in indices and 99 in indices


def test_lttb_answers_the_input_when_there_is_nothing_to_drop():
    x = np.arange(10, dtype=float)
    y = np.arange(10, dtype=float) ** 2
    rx, ry = downsample_lttb(x, y, 10)
    np.testing.assert_allclose(rx, x)
    np.testing.assert_allclose(ry, y)
    rx, ry = downsample_lttb(x, y, 25)
    np.testing.assert_allclose(rx, x)
    np.testing.assert_allclose(ry, y)
    assert list(lttb_indices(x, y, 10)) == list(range(10))


def test_lttb_answers_the_input_when_a_sample_is_not_finite():
    x = np.arange(100, dtype=float)
    y = np.zeros(100)
    y[40] = np.nan
    rx, ry = downsample_lttb(x, y, 10)
    assert len(rx) == 100 and np.isnan(ry[40])
    y[40] = np.inf
    rx, ry = downsample_lttb(x, y, 10)
    assert len(rx) == 100 and np.isinf(ry[40])


def test_lttb_refuses_a_threshold_below_three_and_mismatched_lengths():
    with pytest.raises(ValueError, match='three samples'):
        downsample_lttb([0.0, 1.0, 2.0, 3.0], [0.0, 1.0, 2.0, 3.0], 2)
    with pytest.raises(ValueError, match='same length'):
        downsample_lttb([0.0, 1.0], [0.0], 3)


def test_lttb_on_a_flat_signal_keeps_first_and_last_and_the_count():
    x = np.arange(500, dtype=float)
    y = np.full(500, 3.0)
    indices = lttb_indices(x, y, 7)
    assert len(indices) == 7 and indices[0] == 0 and indices[-1] == 499


# ------------------------------------------------- the cap on the tensor read

def _frameOfWidth(width):
    """A stand-in for a curve figure: only its viewport width is asked."""
    return types.SimpleNamespace(
        pgPlotWidget=types.SimpleNamespace(
            viewport=lambda: types.SimpleNamespace(width=lambda: width)))


def test_display_threshold_follows_the_viewport_one_sample_per_pixel(
        monkeypatch):
    # The viewport cap is what the switch turns on; off (the default)
    # there is no cap at all, which test_downsampling_off... pins.
    monkeypatch.setattr(QVizPreferences, 'Downsample_curves', 1)
    access = QVizTensorDataAccess(None)
    assert access._displayThreshold(_frameOfWidth(300), None) == 300
    assert access._displayThreshold(_frameOfWidth(3), None) == MIN_DISPLAY_POINTS
    assert access._displayThreshold(_frameOfWidth(999999), None) == MAX_DISPLAY_POINTS
    assert access._displayThreshold(None, None) == FALLBACK_DISPLAY_WIDTH


def test_display_threshold_an_explicit_max_points_wins_and_zero_is_no_cap():
    access = QVizTensorDataAccess(None)
    assert access._displayThreshold(_frameOfWidth(300), 100) == 100
    assert access._displayThreshold(_frameOfWidth(300), 2) == MIN_DISPLAY_POINTS
    assert access._displayThreshold(_frameOfWidth(300), 0) is None
    assert access._displayThreshold(None, 0) is None


def test_downsampling_off_answers_no_cap_for_a_drawing_read(monkeypatch):
    # Downsample_curves=0 is a drawing budget only: no viewport cap, but
    # an explicit max_points still wins over the preference.
    monkeypatch.setattr(QVizPreferences, 'Downsample_curves', 0)
    access = QVizTensorDataAccess(None)
    assert access._displayThreshold(_frameOfWidth(300), None) is None
    assert access._displayThreshold(None, None) is None
    assert access._displayThreshold(_frameOfWidth(300), 100) == 100
    assert access._displayThreshold(_frameOfWidth(300), 0) is None
    monkeypatch.setattr(QVizPreferences, 'Downsample_curves', 1)
    assert access._displayThreshold(_frameOfWidth(300), None) == 300


def test_downsample_curve_keeps_the_answer_whole_when_downsampling_is_off(
        monkeypatch):
    monkeypatch.setattr(QVizPreferences, 'Downsample_curves', 0)
    access = QVizTensorDataAccess(None)
    x, y = access._downsampleCurve(np.arange(1000, dtype=float),
                                   np.sin(np.arange(1000) / 20.0),
                                   _frameOfWidth(25), None)
    assert x.shape == y.shape == (1, 1000)


def test_downsample_curves_is_read_from_the_preferences_file(
        tmp_path, monkeypatch):
    folder = tmp_path / '.imasviz'
    folder.mkdir()
    preferences = folder / 'preferences'
    monkeypatch.setattr(os, 'environ', {**os.environ, 'HOME': str(tmp_path)})
    # Off is the default: a file that does not name the option leaves
    # the attribute where it stands, which is the default on a fresh
    # process. Start from it by hand.
    QVizPreferences.Downsample_curves = 0
    monkeypatch.setattr(QVizPreferences, 'userPreferencesInitialized', False)
    preferences.write_text('#Downsample_curves=1\n')
    QVizPreferences().build()
    assert QVizPreferences.Downsample_curves == 0
    # A line that names it moves it, off the default.
    monkeypatch.setattr(QVizPreferences, 'userPreferencesInitialized', False)
    preferences.write_text('Downsample_curves=1\n')
    QVizPreferences().build()
    assert QVizPreferences.Downsample_curves == 1
    # Put the class state back by hand: a monkeypatched reset would
    # restore the 1 the first build left, not the default.
    QVizPreferences.Downsample_curves = 0


def test_downsample_curve_reduces_and_keeps_a_non_finite_answer_whole(
        monkeypatch):
    # The reduction is what the switch turns on; off (the default)
    # the answer is the history whole.
    monkeypatch.setattr(QVizPreferences, 'Downsample_curves', 1)
    access = QVizTensorDataAccess(None)
    x, y = access._downsampleCurve(np.arange(1000, dtype=float),
                                   np.sin(np.arange(1000) / 20.0),
                                   _frameOfWidth(25), None)
    assert x.shape == y.shape == (1, 25)
    assert x[0, 0] == 0.0 and x[0, -1] == 999.0
    x, y = access._downsampleCurve(np.arange(100, dtype=float),
                                   np.array([np.nan] + [0.0] * 99),
                                   _frameOfWidth(10), None)
    assert x.shape == (1, 100)  # a hole: no reduction, the answer as read
    x, y = access._downsampleCurve(np.arange(10, dtype=float),
                                   np.arange(10, dtype=float),
                                   _frameOfWidth(300), None)
    assert x.shape == (1, 10)  # under the cap: untouched


@pytest.fixture(scope='module')
def case(qapp, request):
    from support.caseTrees import loadCaseTrees
    return loadCaseTrees(qapp, ('tf', 'equilibrium'), request=request)


@pytest.fixture
def treeView(qapp, case):
    from imasviz.VizDataSource.QVizIMASDataSource import QVizIMASDataSource
    view = FakeTreeView(uri=case['uri'])
    view.dataSource = QVizIMASDataSource('native', case['uri'])
    return view


def _tfNode(case, treeView):
    element = leafByText(case['trees']['tf'], 'tf.b_field_tor_vacuum_r.data')
    return nodeAsTheBuilderBuildsIt(element, 'tf', case['runtime']['tf'],
                                    treeView)


@pytest.mark.case
def test_the_reference_history_is_capped_to_the_fallback_viewport(
        case, treeView, monkeypatch):
    # The cap is what the switch turns on; off (the default) the
    # history comes back whole.
    monkeypatch.setattr(QVizPreferences, 'Downsample_curves', 1)
    signal = QVizTensorDataAccess(treeView.dataSource).GetSignal(
        treeNode=_tfNode(case, treeView), plotWidget=None)
    x, y = signal
    assert x.shape == y.shape == (1, FALLBACK_DISPLAY_WIDTH)
    np.testing.assert_allclose(x[0][0], TF_TIME_FIRST)
    np.testing.assert_allclose(x[0][-1], TF_TIME_LAST)
    np.testing.assert_allclose(y[0][0], TF_FIELD_FIRST)
    np.testing.assert_allclose(y[0][-1], TF_FIELD_LAST)


@pytest.mark.case
def test_max_points_zero_answers_the_history_whole_and_a_cap_answers_it_short(
        case, treeView):
    access = QVizTensorDataAccess(treeView.dataSource)
    node = _tfNode(case, treeView)
    x, y = access.GetSignal(treeNode=node, plotWidget=None, max_points=0)
    assert x.shape == y.shape == (1, TF_SAMPLES)
    x, y = access.GetSignal(treeNode=node, plotWidget=None, max_points=100)
    assert x.shape == y.shape == (1, 100)
    np.testing.assert_allclose(x[0][0], TF_TIME_FIRST)
    np.testing.assert_allclose(x[0][-1], TF_TIME_LAST)


@pytest.mark.case
def test_a_two_dimension_answer_is_never_reduced(case, treeView):
    from imasviz.VizEntities.QVizDataArrayHandle import QVizDataArrayHandle
    element = leafByText(case['trees']['equilibrium'],
                         'equilibrium.time_slice[i].coordinate_system.r')
    node = nodeAsTheBuilderBuildsIt(element, 'equilibrium',
                                    case['runtime']['equilibrium'], treeView)
    handle = QVizTensorDataAccess(treeView.dataSource).GetSignal(
        treeNode=node, plotWidget=None, as_function_of_time=False,
        time_index=0, max_points=10)
    assert isinstance(handle, QVizDataArrayHandle)
    assert handle.getArrayDimension() == 2
