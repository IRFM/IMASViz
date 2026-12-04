# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The profile window, drawn off a stub read: its two panels and its refusals.

The window is a drawing, not a read, so it is tested against a handed surface
and a handed ``[time, flux]`` field rather than a case -- the read it is drawn
from is pinned on the reference case in a separate file. What this pins:

* both panels are laid down from one read -- the levels of the overlay and the
  picture of the field -- on one settled range, with a colour scale the window
  keeps;
* the refusals are named, the way every window here refuses -- a field of no
  finite value is not a picture of nothing, and a second quantity on a window
  that already holds one is not a redraw;
* a window cleared is empty again, the way a redraw would start from.
"""

import numpy as np
import pytest

from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizEquilibriumProfileFigure import (
    QVizEquilibriumProfileFigure)
from support import ownership

pytestmark = [pytest.mark.ui]


def _grid(n=9, m=7):
    """A small triangulated surface the overlay can cut levels on, and a field."""
    xr = np.linspace(2.0, 2.8, n)
    yr = np.linspace(-0.5, 0.5, m)
    Rg, Zg = np.meshgrid(xr, yr, indexing='ij')
    R = Rg.ravel(); Z = Zg.ravel()
    triangles = []
    for i in range(n - 1):
        for j in range(m - 1):
            a = i * m + j
            triangles.append([a, a + m, a + 1])
            triangles.append([a + 1, a + m, a + m + 1])
    psi = Rg.ravel() + 0.05 * Zg.ravel()
    return R, Z, np.array(triangles, dtype=int), psi


def _surface_and_field():
    R, Z, triangles, psi = _grid()
    n_levels = 30
    rho = np.linspace(0.0, 1.0, 101)
    times = np.linspace(32.0, 48.5, 49)
    surface = {
        'index': 48, 'R': R, 'Z': Z, 'triangles': triangles, 'psi': psi,
        'levels': np.linspace(psi.min(), psi.max(), n_levels),
        'boundary': None, 'axis': (2.4, 0.0), 'x_point': None,
        'b0': 5.0, 'r0': 2.4, 'wall': None,
        'quantity': 'j_tor', 'label': 'J_tor', 'units': 'MA/m^2',
        'time': 48.5, 'rho': rho, 'x_label': 'rho_tor_norm',
        'profile': np.linspace(0.0, 8.4, 101),
        'level_values': np.linspace(0.0, 8.4, n_levels),
    }
    field = {
        'quantity': 'j_tor', 'label': 'J_tor', 'units': 'MA/m^2',
        'times': times, 'rho': rho, 'x_label': 'rho_tor_norm',
        'field': np.abs(np.sin(np.outer(times, rho * 3.0))) * 8.0,
        'empty_rows': 0,
    }
    return surface, field


@pytest.fixture
def drawn(qapp):
    surface, field = _surface_and_field()
    frame = QVizEquilibriumProfileFigure(title='EquiProfile:1')
    frame.figureKey = 'EquiProfile:1'
    frame.draw(surface, field)
    ownership.keep(frame)
    return frame


def test_the_window_draws_both_panels_on_one_scale(drawn):
    assert drawn.isDrawing()
    assert drawn.surfaceFrames() == 1
    # The overlay holds its cut levels, and the field holds its picture.
    assert drawn.surfacePlot is not None
    assert len(drawn.surfacePlot.listDataItems()) > 0
    assert drawn.heatPanel() is not None
    # One range over the whole field, finite, and a map the window keeps.
    low, high = drawn.colourLevels()
    assert low < high and np.isfinite([low, high]).all()
    assert high == pytest.approx(8.0)
    assert drawn.colourScale.colourMap()
    assert drawn.colorBar is not None
    # The window answers a count, so an empty-check can take it back.
    assert drawn.curveCount() > 0


def test_an_empty_field_is_refused_named(qapp):
    surface, field = _surface_and_field()
    frame = QVizEquilibriumProfileFigure(title='EquiProfile:2')
    frame.figureKey = 'EquiProfile:2'
    empty = dict(field, field=np.full(field['field'].shape, np.nan))
    with pytest.raises(ValueError) as raised:
        frame.draw(surface, empty)
    assert 'no finite value' in str(raised.value)
    assert frame.isDrawing() is False
    assert frame.curveCount() == 0


def test_a_second_quantity_on_the_same_window_is_refused_named(drawn):
    surface, field = _surface_and_field()
    with pytest.raises(ValueError) as raised:
        drawn.draw(surface, field)
    assert 'already holds a profile' in str(raised.value)


def test_clear_drawings_leaves_no_panel_behind(drawn):
    drawn.clearDrawings()
    assert drawn.isDrawing() is False
    assert drawn.surfaceFrames() == 0
    assert drawn.surfacePlot is None
    assert drawn.heatPanel() is None
    assert drawn.colourLevels() is None
    assert drawn.curveCount() == 0
    # A cleared window draws again from a fresh read.
    surface, field = _surface_and_field()
    drawn.draw(surface, field)
    assert drawn.isDrawing()
