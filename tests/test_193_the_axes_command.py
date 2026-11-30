# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The `axes` command: what a quantity's axes are, so one of them can be named.

The field was « Trace radiance pour le canal 1,10,20,30 » on
`hard_x_rays` WEST 65782: a "trace the radiance" that names no band either
draws every band at once or is refused, because the leaf is two-axis
(energy_band x time) and the axis name to put in `along` + `indices`
(`get_signal`, `plot(mode="single")`) is exactly what this command answers.
Measured on the case: channel (38), energy_band (8), time (52694).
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


@pytest.fixture(scope='module')
def core(qapp, tmp_path_factory):
    if not _case_on_disk():
        pytest.skip('WEST 65782 not reachable: %s' % CASE_URI)
    home = tmp_path_factory.mktemp('axesHome')
    patch = pytest.MonkeyPatch()
    patch.setenv('HOME', str(home))
    session = McpGuiCore()
    session.open_case(CASE_URI, None)
    session.load_ids(CASE_URI, IDS_NAME, 0)
    try:
        yield session
    finally:
        patch.undo()


def test_a_two_axis_leaf_answers_its_axes_and_the_word_each_takes(core):
    """The energy-band x time leaf: three axes, named, with their extent, and
    the word each one takes in `along` + `indices`."""
    answer = core.axes(CASE_URI, RADIANCE)
    axes = {a['name']: a for a in answer['axes']}

    assert 'channel' in axes, answer
    assert axes['channel']['kind'] == 'array of structures'
    assert axes['channel']['length'] == 38
    assert axes['channel']['index'] == 1, 'the path fixed channel 1'

    assert 'energy_band' in axes, answer
    assert axes['energy_band']['kind'] == 'coordinate'
    assert axes['energy_band']['length'] == 8, \
        'the 8 is the energy bands, read off the leaf not recalled'

    assert 'time' in axes, answer
    assert axes['time']['kind'] == 'clock'
    assert axes['time'].get('clock') is True
    assert axes['time']['length'] > 0
    assert axes['time']['unit'] == 's'

    # What the caller does with it: draw along the clock, pin the band.
    assert answer['draws_along'] == 'time'
    assert 'energy_band' in answer['fix_with']
    assert 'channel' not in answer['fix_with'], \
        'the array of structures is addressed in the path, not by index'


def test_the_axis_named_is_the_axis_the_read_accepts(core):
    """The axis the command answers is the axis the read then takes.

    `indices={'energy_band': N}` -- the axis `axes` named as pinnable -- is
    not refused by the read, so a "draw one band over time" the command told
    the caller to spell is a curve; a word no axis answers is, and names the
    real axes. That is the seam that makes the command useful: its answer is
    the spelling the read will accept.
    """
    one = core.get_signal(CASE_URI, RADIANCE, along='time',
                          indices={'energy_band': 3})
    assert one['kind'] == 'curve', one
    assert len(one['y']) > 0

    with pytest.raises(ValueError):
        core.get_signal(CASE_URI, RADIANCE, along='time',
                        indices={'not_an_axis': 3})


def test_a_leaf_the_case_does_not_hold_is_refused_by_name(core):
    """A path the tree does not hold is a named refusal, not an invented axis
    list -- the same rule `get_signal` applies."""
    with pytest.raises(ValueError):
        core.axes(CASE_URI, 'hard_x_rays.channel[99].radiance.data')
