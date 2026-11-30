# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""A two-axis leaf the caller has pinned down to its clock is a curve, not a picture.

The field was « trace brightness pour canal 0 et energy_band=0 » on
`soft_x_rays` WEST 54924 (occurrence 0): a band-over-time leaf (one energy band
by 6356 samples of time) that the user asked for as one band. The tool's own
`get_signal` answered it as a curve of 6356 points, and `plot` answered it as a
curve once it was told `along="time"` -- but the same ask left out only the
word "time" (the user pinned the band, not the clock) and `plot` refused it as
"a picture: it carries more than one axis of its own", while `get_signal`
accepted it. A number and a refusal for one ask.

The rule this pins: a two-axis leaf the caller has pinned every non-time axis
of is a curve over the clock -- the pin has settled what is left, and that is
the abscissa. A pin that leaves another non-time axis open (a second band, a
spatial), or a pin on nothing, is still a picture and is refused -- the clock
is named, not guessed.
"""

import os

import pytest

from mcp_server.core import McpGuiCore

CASE_URI = os.environ.get(
    'IMASVIZ_TEST_54924_URI',
    'imas:hdf5?path=/afs/eufus.eu/g2itmdev/user/g2lfleur/public/imasdb/west/3/54924/0')
IDS_NAME = 'soft_x_rays'
BRIGHTNESS = 'soft_x_rays.channel[0].brightness.data'

pytestmark = [pytest.mark.case, pytest.mark.ui]


def _case_on_disk():
    path = CASE_URI.split('path=', 1)[-1]
    return os.path.exists(os.path.join(path, 'master.h5'))


@pytest.fixture(scope='module')
def core(qapp, tmp_path_factory):
    if not _case_on_disk():
        pytest.skip('WEST 54924 not reachable: %s' % CASE_URI)
    home = tmp_path_factory.mktemp('pinnedLeafHome')
    patch = pytest.MonkeyPatch()
    patch.setenv('HOME', str(home))
    session = McpGuiCore()
    session.open_case(CASE_URI, None)
    session.load_ids(CASE_URI, IDS_NAME, 0)
    try:
        yield session
    finally:
        for key in list(getattr(session.api, 'figureframes', None) or {}):
            try:
                session.close_window(key)
            except Exception:
                pass
        patch.undo()


def test_a_pinned_two_axis_leaf_runs_along_its_clock(core):
    """Pinning the band of a band-over-time leaf is the user's "one band" ask:
    the curve over time, with no `along` word to add."""
    answer = core.plot_one(CASE_URI, BRIGHTNESS, indices={'energy_band': 0})
    assert answer['kind'] == 'QVizCurvePlot', answer
    frame = core.api.figureframes[answer['figure']]
    traces = frame.pgPlotWidget.getPlotItem().listDataItems()
    assert len(traces) == 1, 'one band pinned is one curve'
    xs, ys = traces[0].getData()
    assert xs.size == ys.size > 0


def test_the_pin_and_the_word_are_one_reading(core):
    """`along="time"` and the pin of every other axis are the same curve: the
    two spellings of "one band over time" must not answer two things. Read by
    the numbers the read hands back, not the window, because the point is that
    the two addressings resolve to the same element."""
    byWord = core.get_signal(CASE_URI, BRIGHTNESS, along='time')
    byPin = core.get_signal(CASE_URI, BRIGHTNESS, indices={'energy_band': 0})
    assert len(byWord['x']) == len(byPin['x']) == 6356
    assert len(byWord['y']) == len(byPin['y']) == 6356
    import numpy as np
    assert np.array_equal(byWord['x'], byPin['x'])
    assert np.array_equal(byWord['y'], byPin['y'])


def test_a_pin_on_nothing_keeps_the_picture(core):
    """An ask that pins no axis asks for the picture, not a curve: the pin is
    what settles a band-over-time leaf to its clock, and without it the leaf
    is drawn as the picture the application answers -- the fix must not turn
    the picture into one curve per band. Measured: an image window, not a
    curve figure."""
    answer = core.plot_one(CASE_URI, BRIGHTNESS)
    assert answer['kind'] == 'QVizImagePlot', answer


def test_a_pin_that_leaves_a_second_band_open_is_refused(core):
    """A leaf of band x band x time, pinned on one band, still carries the
    other one -- it is a picture of that one, not a curve over the clock. The
    clock is named, not guessed.

    Pinned on a stub, because the case's own leaves are band x time only: the
    rule is about the axes, not the data, and a third axis is a shape the
    stubs carry without a case to pay for.
    """
    from imasviz.VizAgent import core as vizcore
    from imasviz.VizDataAccess.QVizAxesSpec import QVizAxis, QVizAxesSpec

    band1 = QVizAxis(origin=QVizAxis.LEAF, level=1, coordinate='band1',
                     units=None, is_time=False)
    band2 = QVizAxis(origin=QVizAxis.LEAF, level=2, coordinate='band2',
                     units=None, is_time=False)
    clock = QVizAxis(origin=QVizAxis.LEAF, level=3, coordinate='time',
                     units='s', is_time=True)
    spec = QVizAxesSpec([band1, band2, clock], idsName='stub',
                        dataPath='stub.bands.data')

    # Pinning one band leaves the other open: a picture over band2, refused.
    with pytest.raises(ValueError):
        vizcore.axesAddressing(spec, along=None, indices={'band1': 0})

    # Pinning both bands settles the leaf to the clock: a curve over time.
    abscissa, alongTime, slices = vizcore.axesAddressing(
        spec, along=None, indices={'band1': 0, 'band2': 0})
    assert abscissa == ('time',)
    assert alongTime is True
