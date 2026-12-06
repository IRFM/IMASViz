# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""An addressed read of a leaf that holds no values is a named refusal, not a raw error.

The field was « trace brightness » on `soft_x_rays` WEST 65782 (occurrence
0), where the leaf holds no value at all. The addressed read -- `get_signal`
with `along` or `indices`, or `plot` naming the band -- indexes the leaf's
empty array by the axis the caller named, and that index is out of bounds:
before it was refused, it raised a raw numpy `IndexError: index 0 is out of
bounds for axis 0 with size 0`. The agent loop reads a raw error as a wrong
axis and retries, and when it stops it answers a table of values it put
together from the filled coordinate and invented numbers.

Refused before the read, in the words that name the emptiness: a leaf that
holds no values has no axis to pin and no instant to resolve, whatever the
addressing. A read with no axis named still answers an empty payload (that is
the soft refusal test_185 pins), so the named refusal is only for the
addressed path -- the one that would have raised.
"""

import os

import pytest

from imasviz.VizUtils import QVizPreferences
from mcp_server.core import McpGuiCore

CASE_URI = os.environ.get(
    'IMASVIZ_TEST_65782_URI',
    'imas:hdf5?path=/afs/eufus.eu/g2itmdev/user/g2lfleur/public/imasdb/west/3/65782/0')
IDS_NAME = 'soft_x_rays'
BRIGHTNESS = 'soft_x_rays.channel[0].brightness.data'

pytestmark = [pytest.mark.case, pytest.mark.ui]


def _case_on_disk():
    path = CASE_URI.split('path=', 1)[-1]
    return os.path.exists(os.path.join(path, 'master.h5'))


@pytest.fixture(scope='module')
def core(qapp, tmp_path_factory):
    if not _case_on_disk():
        pytest.skip('WEST 65782 not reachable: %s' % CASE_URI)
    home = tmp_path_factory.mktemp('emptyLeafHome')
    patch = pytest.MonkeyPatch()
    patch.setenv('HOME', str(home))
    session = McpGuiCore()
    # The skeleton tree (Show_empty_nodes 1): the leaf this file pins is one
    # the case holds no value at, and the pruning that is the default since
    # 6.9 takes such leaves out of the tree -- the named refusal below would
    # then never be reached, the node not being there to address. The
    # skeleton keeps every leaf the dictionary declares, which is the tree
    # this file was written against.
    previous = QVizPreferences.Show_empty_nodes
    QVizPreferences.Show_empty_nodes = 1
    session.open_case(CASE_URI, None)
    session.load_ids(CASE_URI, IDS_NAME, 0)
    try:
        yield session
    finally:
        QVizPreferences.Show_empty_nodes = previous
        patch.undo()


def test_an_addressed_read_of_an_empty_leaf_is_a_named_refusal(core):
    """`along`, `indices` and the plot of the band all name the emptiness,
    and none of them leaks a raw numpy error."""
    view = core._viewForUri(CASE_URI)
    node = core._nodeForPath(view, BRIGHTNESS)
    if node.hasAvailableData():
        pytest.skip('the case now holds values for this leaf; not the empty case')

    for label, call in [
        ('get_signal along', lambda: core.get_signal(CASE_URI, BRIGHTNESS,
                                                     along='time')),
        ('get_signal indices', lambda: core.get_signal(CASE_URI, BRIGHTNESS,
                                                       indices={'energy_band': 0})),
        ('plot_one indices', lambda: core.plot_one(CASE_URI, BRIGHTNESS,
                                                   indices={'energy_band': 0})),
    ]:
        with pytest.raises(ValueError) as exc:
            call()
        message = str(exc.value)
        assert isinstance(exc.value, ValueError), \
            '%s leaked %r, not a named refusal' % (label, type(exc.value))
        assert 'no values' in message, \
            '%s must name the emptiness: %s' % (label, message)
        assert 'out of bounds' not in message, \
            '%s leaked the numpy wording: %s' % (label, message)


def test_a_read_with_no_axis_named_is_the_soft_refusal_not_a_raise(core):
    """The unaddressed read of the same empty leaf answers an empty payload --
    the soft refusal test_185 pins -- not the named refusal that is only for
    the addressed path that would have raised."""
    view = core._viewForUri(CASE_URI)
    node = core._nodeForPath(view, BRIGHTNESS)
    if node.hasAvailableData():
        pytest.skip('the case now holds values for this leaf; not the empty case')

    answer = core.get_signal(CASE_URI, BRIGHTNESS)
    # The unaddressed read of this two-axis leaf is a handle (coordinate and
    # value arrays), not a curve: the point is that it answers a payload at
    # all, holding no values, rather than raising the raw error the addressed
    # path would have.
    assert isinstance(answer, dict), answer
    assert 'out of bounds' not in str(answer), \
        'the unaddressed read must not leak the numpy wording: %r' % answer
