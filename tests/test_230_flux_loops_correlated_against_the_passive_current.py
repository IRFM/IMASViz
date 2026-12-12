# Copyright holders : Commissariat à l'Energie Atomique et aux Energies
# Alternatives (CEA), France; and Laboratory for Engineering Design - LECAD,
# University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C
# open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted
# upon downloading the software and/or exercising any of the rights granted
# under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""The flux loops against the first passive current, end to end, on the case.

The scenario this pins (west 54924, `magnetics` and `pf_passive` loaded):
« la corrélation de chaque boucle de flux magnétique contre le premier
courant passif, entre 35 et 45 s, tracée en fonction de l'indice de la
boucle ».

The pair is two clocks -- the flux reads at ~488 Hz and the passive current
at ~976 Hz, so on the [35, 45] s window they answer different lengths and
`correlate` refuses them. `align` is the read that answers it: it resamples
the pair onto one grid and takes the correlation there, and it keeps the
result in the intermediate-data store under a deterministic key. The curve of
the family is one point per loop, drawn from those keys against the loop
index, so the correlations never pass through the conversation.

Pinned here, on the reference case:

* the case holds the family -- 17 flux loops (the `flux/data` leaf of every
  `flux_loop`) and a first passive current;
* `correlate` refuses one loop against the first passive current, naming the
  align read (the two-clock refusal test_221 pins on a synthetic pair, this
  pins it on the pair the case actually holds);
* `align` answers a finite correlation in [-1, 1] for every one of the 17
  loops, all of them positive and in one band -- every loop measures the same
  total current, so they couple the same way;
* the family is one curve: `plot_values` reads the 17 stored coefficients by
  their keys and draws them against the probe index 0..16.
"""

import math

import pytest

# core first, then the mixins: the entry point decides which half finds the
# name it needs defined (the pattern test_209 and test_226 set)
import imasviz.VizAgent.core  # noqa: F401
from mcp_server.core import McpGuiCore

from conftest import (CASE_DATA_DICTIONARY_VERSION, CASE_URI,
                      case_uri_or_skip)

pytestmark = [pytest.mark.case, pytest.mark.ui]

# the first passive current -- loop 0 of pf_passive, the one the scenario names
PASSIVE_CURRENT = 'pf_passive.loop[0].current'
# the window the scenario asks, in s
T_START, T_END = 35.0, 45.0
# how many flux loops the reference case holds, pinned below
N_LOOPS = 17


@pytest.fixture(scope='module')
def core(qapp, tmp_path_factory):
    """One self-contained session: the case open, magnetics and pf_passive
    loaded, the cache redirected so nothing written here reaches the user's
    store. The teardown closes the figure the drawing test opens."""
    if case_uri_or_skip() is None:
        pytest.skip('reference case not reachable: %s' % CASE_URI)
    home = tmp_path_factory.mktemp('corrFamilyHome')
    patch = pytest.MonkeyPatch()
    patch.setenv('HOME', str(home))
    session = McpGuiCore()
    session.open_case(CASE_URI, CASE_DATA_DICTIONARY_VERSION)
    session.load_ids(CASE_URI, 'magnetics', 0)
    session.load_ids(CASE_URI, 'pf_passive', 0)
    try:
        yield session
    finally:
        for key in list(getattr(session.api, 'figureframes', []) or {}):
            try:
                session.close_window(key)
            except Exception:
                pass
        patch.undo()


@pytest.fixture(scope='module')
def loops(core):
    """The flux value of every flux_loop member, in loop order -- the
    `flux/data` leaf of each, found off the tree the case built rather than
    listed by hand, and pinned to the count the reference case holds."""
    found = [node['path']
             for node in core.search_nodes(CASE_URI, 'flux', ids_name='magnetics',
                                           limit=1000)
             if node.get('filled') and node['path'].endswith('/flux/data')]
    assert len(found) == N_LOOPS, \
        'expected %d flux loops, found %d' % (N_LOOPS, len(found))
    return found


def test_correlate_refuses_the_pair_the_case_holds_naming_align(core, loops):
    """The ask as the user phrases it -- correlate a flux loop with the first
    passive current over [35, 45] s. The pair is two clocks, so correlate
    refuses it by its length, and now names the align read that answers it."""
    with pytest.raises(ValueError) as refused:
        core.cross_correlation(CASE_URI, loops[0], PASSIVE_CURRENT,
                               t_start=T_START, t_end=T_END)
    message = str(refused.value)
    assert 'length' in message
    assert 'align' in message


def test_each_flux_loop_correlates_with_the_passive_current(core, loops):
    """`align` is the read that answers the two-clock pair: one finite
    coefficient per loop, in [-1, 1], all positive and in one band -- every
    loop measures the same total current, so they couple the same way."""
    out = [core.align_signals(CASE_URI, path, PASSIVE_CURRENT,
                              t_start=T_START, t_end=T_END) for path in loops]
    assert len(out) == N_LOOPS
    corrs = [a['correlation']['correlation'] for a in out]
    assert all(math.isfinite(c) and -1.0 <= c <= 1.0 for c in corrs)
    assert all(c > 0.5 for c in corrs)
    # one family of loops, one coupling: the band is tight, not a spread
    assert max(corrs) - min(corrs) < 0.2
    # every answer is kept in the store under a key the drawing side can read
    assert all(a.get('cache_key') for a in out)


def test_the_family_is_one_curve_against_the_probe_index(core, loops):
    """The curve of the family: `plot_values` reads the 17 stored
    coefficients by their keys (the dotted field walks the `correlation`
    block) and draws them against the probe index -- `x` left out is 0..16,
    the loop order the store keeps."""
    refs = []
    for path in loops:
        answer = core.align_signals(CASE_URI, path, PASSIVE_CURRENT,
                                    t_start=T_START, t_end=T_END)
        refs.append({'cache': answer['cache_key'],
                     'field': 'correlation.correlation'})
    plot = core.plot_values(refs)
    assert plot['figure'] in core.api.figureframes
    assert plot['kind'] == 'QVizCurvePlot'
    assert plot['drawing'] is True
    assert plot['points'] == N_LOOPS
    frame = core.api.figureframes[plot['figure']]
    drawn_x, drawn_y = \
        frame.pgPlotWidget.getPlotItem().listDataItems()[0].getData()
    assert list(drawn_x) == [float(i) for i in range(N_LOOPS)]
    expected = [core._cacheGet(ref['cache'])['correlation']['correlation']
                for ref in refs]
    assert list(drawn_y) == pytest.approx(expected)
