"""2D leaf regression: what the two soft_x_rays prompts do now, and the
radical reflectometer case.

This is a diagnostic, run offscreen, driving the same gestures viz_web's
agent uses. It reports, for each gesture, whether it drew a window, refused
(and with what words), so the regression is pinned against the case, not a
stub.

Run with the IMAS modules loaded:
    python3 -m pytest tests/test_192_2d_regression_diagnostic.py -q -s
"""
import os

import pytest

from mcp_server.core import McpGuiCore

CASE_URI = os.environ.get(
    'IMASVIZ_TEST_URI',
    'imas:hdf5?path=/afs/eufus.eu/g2itmdev/user/g2lfleur/public/imasdb/west/3/54924/0')
SXR = 'soft_x_rays'
BRIGHT = 'soft_x_rays.channel[20].brightness.data'

REFL_URI = os.environ.get(
    'IMASVIZ_TEST_65782_URI',
    'imas:hdf5?path=/afs/eufus.eu/g2itmdev/user/g2lfleur/public/imasdb/west/3/65782/0')
REFL = 'reflectometer_profile'
NE = 'reflectometer_profile.channel[0].n_e.data'

pytestmark = [pytest.mark.case, pytest.mark.ui]


def _on_disk(uri):
    return os.path.exists(os.path.join(uri.split('path=', 1)[-1], 'master.h5'))


def _report(label, fn):
    """Run a gesture and print DREW / REFUSED with the words."""
    print('\n=== %s ===' % label)
    try:
        ans = fn()
        print('DREW ->', {k: ans.get(k) for k in
                          ('figure', 'kind', 'drawing', 'drawn',
                           'time_requested', 'time_slice_time')})
        return ('drew', ans)
    except ValueError as e:
        print('REFUSED ->', str(e)[:400])
        return ('refused', str(e))
    except Exception as e:  # noqa: BLE001 - diagnostic
        print('ERROR(%s) ->' % type(e).__name__, str(e)[:400])
        return ('error', '%s: %s' % (type(e).__name__, e))


@pytest.fixture(scope='module')
def core(qapp, tmp_path_factory):
    if not _on_disk(CASE_URI) or not _on_disk(REFL_URI):
        pytest.skip('cases not reachable')
    home = tmp_path_factory.mktemp('diagHome')
    patch = pytest.MonkeyPatch()
    patch.setenv('HOME', str(home))
    session = McpGuiCore()
    try:
        yield session
    finally:
        patch.undo()


def test_soft_x_rays_two_prompts(core):
    core.open_case(CASE_URI, '3.35.0')
    core.load_ids(CASE_URI, SXR, 0)

    # Prompt 1: "trace brightness en fonction du temps"
    _report('P1 bare  plot(mode=single)',
            lambda: core.plot_one(CASE_URI, BRIGHT))
    _report('P1 along=time indices={band:0}',
            lambda: core.plot_one(CASE_URI, BRIGHT,
                                  along='time', indices={'channel': 0}))
    _report('P1 along_time=True (pre-refactor path)',
            lambda: core.plot_one(CASE_URI, BRIGHT, along_time=True))
    _report('P1 plot_slice t=30s',
            lambda: core.plot_slice(CASE_URI, BRIGHT, 30.0))
    _report('P1 plot_slices [30,40,50]',
            lambda: core.plot_slices(CASE_URI, BRIGHT, [30, 40, 50]))

    # Prompt 2: "trace brightness pour les canaux 20, 25 et 30"
    # The working shape: along_time=True for each channel, into_figure_key
    # on the 2nd+ calls. Three curves on one time axis.
    p20 = _report('P2 ch20 along_time=True',
                  lambda: core.plot_one(CASE_URI,
                                        'soft_x_rays.channel[20].brightness.data',
                                        along_time=True))
    if p20[0] == 'drew':
        key = p20[1]['figure']
        _report('P2 ch25 into %s' % key,
                lambda: core.plot_one(CASE_URI,
                                      'soft_x_rays.channel[25].brightness.data',
                                      along_time=True, into_figure_key=key))
        _report('P2 ch30 into %s' % key,
                lambda: core.plot_one(CASE_URI,
                                      'soft_x_rays.channel[30].brightness.data',
                                      along_time=True, into_figure_key=key))

    # Table and stacked: 2D channels should draw as curves along time
    paths = ['soft_x_rays.channel[%d].brightness.data' % i for i in range(5)]
    _report('P3 table 5 channels',
            lambda: core.plot_table(CASE_URI, paths))
    _report('P3 stacked 5 channels',
            lambda: core.plot_stacked(CASE_URI, paths))


def test_reflectometer_radical(core):
    core.open_case(REFL_URI, '3.35.0')
    core.load_ids(REFL_URI, REFL, 0)
    _report('n_e occ0 plot_slice t=33s',
            lambda: core.plot_slice(REFL_URI, NE, 33.0, occurrence=0))
    _report('n_e occ0 bare plot(single)',
            lambda: core.plot_one(REFL_URI, NE))
    # The user asked occurrence 1: it is empty, so the code must refuse
    # and name the occurrences the case does hold.
    core.load_ids(REFL_URI, REFL, 1)
    _report('n_e occ1 plot_slice t=33s (the ask)',
            lambda: core.plot_slice(REFL_URI, NE, 33.0, occurrence=1))
    _report('n_e occ1 bare plot(single) (the ask)',
            lambda: core.plot_one(REFL_URI, NE, occurrence=1))
