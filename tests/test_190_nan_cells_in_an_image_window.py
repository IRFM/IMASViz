# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""A NaN cell is a missing value, not a zero -- the picture and its scale both.

`reflectometer_profile` on west/3/65782/0 fills the channel-level `n_e`:
100 rows by 20032 samples, three of them NaN. pyqtgraph draws a NaN cell
transparently (`_imageNanLocations`), so the picture is honest -- but the
colour scale took `np.min`/`np.max` over the raw array, and a NaN wins those,
so the span came out `(nan, nan)` and the bar raised
`"Not setting range to [nan, nan]"` inside the draw. The whole leaf refused
on three missing cells.

The scale settles over the finite values -- the cells that are not missing --
and a figure whose pictures hold no finite value at all is refused by name,
the same refusal the empty picture gives. Pinned here on the window the way
`test_73` drives it, with the stubs `test_26` uses.

A coordinate carries the same kind of value, and it decides where the picture
is laid: `nan` was already answered by the ranks (its min and max refuse to
compare), an `inf` was not -- it won the comparison, went into `setRect`, and
left a non-finite box behind. The last section pins that the ranks answer a
coordinate carrying either, and that the axis which *is* trustworthy keeps its
units.
"""

import numpy as np
import pytest

from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizImagePlot import QVizImagePlot

from support.fakes import FakeAxesNode

THETA = [0., .25, .5, .75, 1.]
RHO = [0., 1., 2., 3.]
TIMES = [0., 1., 2., 3., 4.]
SLICES = 3
TREE_TIME = 1
TREE_SLICE = 2


def _psi(nan=None):
    """equilibrium-like stub, every cell carrying where it sits in the array.

    `nan` is a (radial, theta) cell where the picture of **every** time slice
    holds a missing value; `None` leaves every cell finite.
    """
    def psi(timeIndex, sliceIndex):
        values = [[1000. * timeIndex + 100. * sliceIndex + 10. * radial + vertical
                   for vertical in range(len(THETA))]
                  for radial in range(len(RHO))]
        if nan is not None:
            values[nan[0]][nan[1]] = np.nan
        return np.asarray(values)

    ids = type(str('StubIds'), (), {})()
    ids.ids_properties = type(str('Props'), (), {})()
    ids.ids_properties.homogeneous_time = 1
    ids.time = list(TIMES)
    ids.rho_tor = list(RHO)
    ids.theta_poloidal = list(THETA)
    ids.time_slice = []
    for timeIndex in range(len(TIMES)):
        timeSlice = type(str('TimeSlice'), (), {})()
        timeSlice.time = None
        timeSlice.profiles_2d = []
        for sliceIndex in range(SLICES):
            element = type(str('Profiles2d'), (), {})()
            element.time = None
            if nan is None:
                element.psi = psi(timeIndex, sliceIndex)
            elif nan == 'all':
                element.psi = np.full((len(RHO), len(THETA)), np.nan)
            else:
                element.psi = psi(timeIndex, sliceIndex)
            timeSlice.profiles_2d.append(element)
        ids.time_slice.append(timeSlice)
    return FakeAxesNode(ids, 'foo', 'foo.time_slice[itime].profiles_2d[j]',
                        'FLT_2D', name='psi', units='Pa', itimeIndex=0,
                        coordinates=('rho_tor', 'theta_poloidal'),
                        coordinateUnits={1: 'm', 2: 'rad'},
                        indices={'i': str(TREE_TIME), 'j': str(TREE_SLICE)},
                        lengths={'i': str(len(TIMES)), 'j': str(SLICES)})


@pytest.fixture
def figure(qtbot):
    """Three pictures reading time slices 1..3 at slice 2, one NaN cell each."""
    widget = QVizImagePlot(title='Image1')
    qtbot.addWidget(widget)
    widget.plot(_psi(nan=(1, 2)))
    return widget


@pytest.mark.ui
def test_the_scale_settles_over_the_finite_values_and_keeps_the_missing_cell(figure):
    """The three missing cells are not drawn as zero and are not in the span.

    The window the fixture settles on reads time slices 1, 2 and 3 at the
    slice-2 element of each time slice -- 4 rows by 5 columns of values
    spanning 1200.0 (slice 1, first cell) to 3434.0 (slice 3, last cell),
    with the cell at (1, 2) missing in all three.
    """
    assert figure.colourLevels() == (1200.0, 3234.0)

    drawn = [np.asarray(image.image) for image in figure.images()]
    assert len(drawn) == 3
    for values in drawn:
        assert int(np.isnan(values).sum()) == 1
        assert int(np.isfinite(values).sum()) == len(THETA) * len(RHO) - 1


@pytest.mark.ui
def test_a_window_holding_no_finite_value_is_refused_by_name(qtbot):
    """No finite value, no scale, no pictures -- the refusal, not a crash."""
    widget = QVizImagePlot(title='Image1')
    qtbot.addWidget(widget)

    with pytest.raises(ValueError, match='no finite values in the image'):
        widget.plot(_psi(nan='all'))

    assert widget.imageCount() == 0


@pytest.mark.ui
@pytest.mark.parametrize('bad', [np.inf, -np.inf, np.nan])
def test_a_coordinate_that_is_not_a_place_keeps_the_picture_on_its_ranks(qtbot,
                                                                         bad):
    """One radial value the case fills with a non-number costs its metres.

    The extent is the min and the max of each drawn coordinate, and the slice
    lines take their interval from the same numbers, so a coordinate carrying an
    infinity spanned the picture to infinity and left the item's own bounding
    box a non-number -- which the scene then walks on every hover. A `nan`
    already lost the comparison and fell back on the ranks; an `inf` won it.
    The other coordinate is not suspected: the picture keeps its radians, which
    is what a per-axis answer means.
    """
    node = _psi()
    node.getIDSRef().rho_tor = [0., bad, 2., 3.]
    widget = QVizImagePlot(title='Image1')
    qtbot.addWidget(widget)

    widget.plot(node)

    image = widget.images()[0]
    rect = image.mapRectToParent(image.boundingRect())
    assert list(rect.getRect()) == pytest.approx([0., 0.,
                                                  float(len(RHO) - 1),
                                                  THETA[-1] - THETA[0]])
