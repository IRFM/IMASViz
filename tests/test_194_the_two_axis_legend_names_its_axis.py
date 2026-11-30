# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""A two-axis leaf's legend names the axis its rows walk.

The field was « Trace radiance pour le canal 1,10,20,30 » on `hard_x_rays`
WEST 65782: a "trace" that names no band draws every band at once, and the
legend of the 8 curves was `hard_x_rays.channel[1].radiance.data[i]` with
i=0..7 -- the user could not tell whether `[i]` was the band or the channel,
and the ask read as "channel 1 for the 8 energy bands" instead of "channel 1,
band i". Naming the axis the rows walk (energy_band) is what keeps the legend
readable beside a channel index.
"""

import os

import pytest

from mcp_server.core import McpGuiCore

CASE_URI = os.environ.get(
    'IMASVIZ_TEST_65782_URI',
    'imas:hdf5?path=/afs/eufus.eu/g2itmdev/user/g2lfleur/public/imasdb/west/3/65782/0')
IDS_NAME = 'hard_x_rays'
RADIANCE = 'hard_x_rays.channel[1].radiance.data'

pytestmark = [pytest.mark.case, pytest.mark.ui]


def _case_on_disk():
    path = CASE_URI.split('path=', 1)[-1]
    return os.path.exists(os.path.join(path, 'master.h5'))


def _legendLabels(frame):
    legend = frame.pgPlotWidget.getPlotItem().legend
    if legend is None or not legend.items:
        return []
    return [text.text for _sample, text in legend.items]


@pytest.fixture(scope='module')
def core(qapp, tmp_path_factory):
    if not _case_on_disk():
        pytest.skip('WEST 65782 not reachable: %s' % CASE_URI)
    home = tmp_path_factory.mktemp('legendHome')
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


def test_every_curve_of_the_two_axis_leaf_names_the_band(core):
    """The 8 curves carry 8 distinct legends, each naming the band, not a
    bare row number the user would read as a channel."""
    answer = core.plot_one(CASE_URI, RADIANCE, along='time')
    frame = core.api.figureframes[answer['figure']]
    labels = _legendLabels(frame)

    # 8 energy bands, 8 curves, 8 distinct legends.
    assert len(labels) == 8, labels
    assert len(set(labels)) == 8, \
        'the 8 curves must be told apart by their legend'

    # Each legend names the axis the rows walk (energy_band) and a distinct
    # index of it, and carries the channel the path fixed (channel[1]).
    for i, label in enumerate(labels):
        assert 'energy_band' in label, \
            'the legend must name the axis the rows walk: %s' % label
        assert ('= %d' % i) in label or ('=%d' % i) in label or \
            ('[%d]' % i) in label, \
            'the legend must carry the band index: %s' % label
        assert 'channel[1]' in label, \
            'the channel the path fixed must still be in the legend: %s' \
            % label


def test_a_single_row_keeps_its_bare_label(core):
    """A quantity of one row (one band, or a 1D leaf) keeps the plain path:
    naming the axis there would be a legend that says the same thing twice."""
    # Pin the band to one index: the read is one curve, not 8, so the legend
    # is the path alone, with no axis named.
    answer = core.plot_one(CASE_URI, RADIANCE, along='time',
                           indices={'energy_band': 0})
    frame = core.api.figureframes[answer['figure']]
    labels = _legendLabels(frame)
    assert len(labels) == 1, labels
    assert 'energy_band' not in labels[0], \
        'a single row needs no axis named: %s' % labels[0]
