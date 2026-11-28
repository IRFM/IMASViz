# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""A two-dimensional leaf is drawn at one instant as a profile.

The field, on WEST 65782 run 0, was « Trace n_e en fonction du rayon à
t=30 s » on `reflectometer_profile/channel(0)/n_e/data` -- one IDS holding
the channel-level n_e as 100 radial elements by 20032 samples. The leaf is
not a 1D profile leaf: the picture is what the application draws it as --
and the picture is right once the missing cells are left out of its scale
(test_190). What the ask needed was the one slice of it, a 1D profile with
an abscissa the case really holds.

The values come from the HLI's own `get_slice` at the instant asked at; the
abscissa is the one leaf axis the time was taken at -- the element rank,
because the case holds no physical coordinate for it (the dictionary names
no node for that axis) — the same axis the picture draws. Pinned here on
the case, because the facts are the case's own: the clamp of an ask
outside the pulse, the missing coordinate, and the instants the Access
Layer refuses.
"""

import os

import numpy as np
import pytest

from mcp_server.core import McpGuiCore

CASE_URI = os.environ.get(
    'IMASVIZ_TEST_65782_URI',
    'imas:hdf5?path=/afs/eufus.eu/g2itmdev/user/g2lfleur/public/imasdb/west/3/65782/0')
IDS_NAME = 'reflectometer_profile'
LEAF = 'reflectometer_profile/channel(0)/n_e/data'

# The first instant the case answers at: the slice is readable there
# and nowhere else -- the Access Layer refuses every instant after it (the same
# refusal at 35, 60, 100, 400 and 893 s, with linear, closest and previous
# interpolation alike). The field ask is t=30 s, below the pulse's start
# (32.29316115307617 s), so it is answered by clamping to that instant.
FIRST_INSTANT = 32.29316115307617

pytestmark = [pytest.mark.case, pytest.mark.ui]


def _case_on_disk():
    path = CASE_URI.split('path=', 1)[-1]
    return os.path.exists(os.path.join(path, 'master.h5'))


@pytest.fixture(scope='module')
def core(qapp, tmp_path_factory):
    if not _case_on_disk():
        pytest.skip('WEST 65782 not reachable: %s' % CASE_URI)
    home = tmp_path_factory.mktemp('nESliceHome')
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


def test_the_slice_answers_the_profile_with_the_element_rank_as_its_abscissa(core):
    """The leaf is 2D (radial by time); the slice is one profile.

    Asked at the case's own first instant, the slice comes back with 100
    finite points and the abscissa is the radial axis -- element ranks,
    because the case holds no physical coordinate for it.
    """
    answer = core.plot_slice(CASE_URI, LEAF, FIRST_INSTANT)
    assert answer['kind'] == 'QVizCurvePlot', answer
    assert answer['drawn'] == 100, answer
    assert answer['time_requested'] == pytest.approx(FIRST_INSTANT)
    assert answer['time_slice_time'] == pytest.approx(FIRST_INSTANT), answer

    frame = core.api.figureframes[answer['figure']]
    traces = frame.pgPlotWidget.getPlotItem().listDataItems()
    assert len(traces) == 1, answer
    xs, ys = traces[0].getData()
    assert xs.size == 100 and ys.size == 100
    assert xs[0] == 0 and xs[-1] == 99, 'the abscissa is the radial element rank'
    assert np.isfinite(ys).all()


def test_an_ask_outside_the_pulse_is_clamped_and_named_not_refused(core):
    """t=30 s asks below the case's range (32,29 s): the slice the case
    answered with is the one named, not the ask."""
    answer = core.plot_slice(CASE_URI, LEAF, 30.0)
    assert answer['time_requested'] == pytest.approx(30.0)
    assert answer['time_slice_time'] == pytest.approx(FIRST_INSTANT), \
        'the slice answered is the case’s first instant, named as such'
    frame = core.api.figureframes[answer['figure']]
    traces = frame.pgPlotWidget.getPlotItem().listDataItems()
    assert len(traces) == 1
    assert traces[0].getData()[1].size == 100


def test_an_instant_the_case_cannot_read_is_named_not_swallowed(core):
    """t=60 s is inside the pulse but no slice past the first one reads --
    the refusal is the Access Layer's own, named in the words of the tool."""
    with pytest.raises(ValueError, match='get_slice'):
        core.plot_slice(CASE_URI, LEAF, 60.0)
