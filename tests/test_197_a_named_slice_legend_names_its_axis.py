# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""A named slice of a two-axis leaf is named in its legend, one per value.

The field was « trace en fonction du temps n_e/data pour le canal 0 et
dimension1=10 et dimension1=15 sur une même figure » on `reflectometer_profile`
WEST 65782 (occurrence 0): a radial-over-time leaf (100 elements by 20032
samples) the user asked for at two radial elements, on one figure. The traces
were the right ones, but the two legends were identical --
`reflectometer_profile.channel[0].n_e.data` twice -- so the user could not tell
which curve was element 10 and which was element 15.

The rule this pins: a slice the caller named by index is a *pinned* axis, and
the legend of the curve must name it. The plotted set of a two-axis leaf drawn
along its clock names the row axis as plotted (it is what a curve-per-element
would draw across), but a row the caller fixed is drawn at the one element the
ask named -- so it is pinned, and its index goes on the legend, where a bare
path does not say band or channel or radial element. A draw that pins no slice
still earns no axis in the legend (test_194 pins the other half: the all-band
draw, where the rows name themselves per element).
"""

import os

import pytest

from mcp_server.core import McpGuiCore

CASE_URI = os.environ.get(
    'IMASVIZ_TEST_65782_URI',
    'imas:hdf5?path=/afs/eufus.eu/g2itmdev/user/g2lfleur/public/imasdb/west/3/65782/0')
IDS_NAME = 'reflectometer_profile'
NE = 'reflectometer_profile.channel[0].n_e.data'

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
    home = tmp_path_factory.mktemp('namedSliceHome')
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


def test_two_named_slices_of_one_leaf_are_two_distinct_legends(core):
    """dimension 1=10 and dimension 1=15, on one figure: two curves, two
    distinct legends, each naming the axis and the element it holds."""
    first = core.plot_one(CASE_URI, NE, along='time', indices={'dimension 1': 10})
    second = core.plot_one(CASE_URI, NE, along='time',
                           indices={'dimension 1': 15},
                           into_figure_key=first['figure'])
    frame = core.api.figureframes[second['figure']]
    labels = _legendLabels(frame)

    assert len(labels) == 2, labels
    assert len(set(labels)) == 2, \
        'two named slices must be told apart by their legend'

    for label, index in zip(sorted(labels), (10, 15)):
        assert 'dimension 1' in label, \
            'the legend must name the axis the slice pins: %s' % label
        assert ('= %d' % index) in label or ('=%d' % index) in label or \
            ('[%d]' % index) in label, \
            'the legend must carry the element the slice pins: %s' % label
        assert 'channel[0]' in label, \
            'the channel the path fixed must still be in the legend: %s' \
            % label


def test_a_single_named_slice_keeps_the_path_and_names_the_element(core):
    """One named slice is one curve, its legend the path with the element
    named -- not the all-band suffix the multi-row draw earns (test_194)."""
    answer = core.plot_one(CASE_URI, NE, along='time', indices={'dimension 1': 7})
    frame = core.api.figureframes[answer['figure']]
    labels = _legendLabels(frame)
    assert len(labels) == 1, labels
    assert 'dimension 1' in labels[0], \
        'the named slice must say which element it is: %s' % labels[0]
    assert 'channel[0]' in labels[0], labels
