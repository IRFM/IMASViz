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

"""The coupling surface, run on the two reads it already holds.

`test_201` pins the math on synthetic signals; this pins the wiring around
it, the way `test_156` does for the spectrum:

* **rolling** -- the per-window co-moving read of `path` and `path_b`, its
  window width, and the share of the windows the read answered, as a light
  summary the LLM gets back with none of the series beside it;
* **lag** -- how far `path_b` lags `path` window by window, the median of the
  delays and the best fit, likewise light;
* **coherence** -- the shared band of the two over the shot, drawn as the
  `CouplingImage:` picture with its own colour scale, and published to a page
  in `~/.imasviz/reports` the way the other reports are.

The stand-in refusals (a frequency named with one bound, a method given a
parameter it does not take) need no case; the rest run on the reference case
and skip when it is not reachable, the way `test_156` does.
"""

import pytest

from mcp_server.core import McpGuiCore

from conftest import (CASE_DATA_DICTIONARY_VERSION, CASE_URI,
                      case_uri_or_skip)

FLUX = 'magnetics.flux_loop[3].flux.data'
BPOLO = 'magnetics.bpol_probe[0].field.data'
IDS_NAME = 'magnetics'

pytestmark = [pytest.mark.case, pytest.mark.ui]


@pytest.fixture(scope='module')
def core(qapp, tmp_path_factory):
    """One self-contained session: the case open and magnetics loaded.

    HOME is patched for the module and undone on the way out, and any figure
    left is closed, the way `test_156` keeps the session clean.
    """
    if case_uri_or_skip() is None:
        pytest.skip('reference case not reachable: %s' % CASE_URI)
    home = tmp_path_factory.mktemp('couplingHome')
    patch = pytest.MonkeyPatch()
    patch.setenv('HOME', str(home))
    session = McpGuiCore()
    session.open_case(CASE_URI, CASE_DATA_DICTIONARY_VERSION)
    session.load_ids(CASE_URI, IDS_NAME, 0)
    try:
        yield session
    finally:
        for key in list(getattr(session.api, 'figureframes', []) or {}):
            try:
                session.close_window(key)
            except Exception:
                pass
        patch.undo()


def test_rolling_answers_a_bounded_co_moving_read(core):
    out = core.windowed_coupling(CASE_URI, FLUX, BPOLO, method='rolling',
                                 window_ms=100.0)
    assert out['method'] == 'rolling'
    assert 0.0 < out['valid_fraction'] <= 1.0
    assert out['window_ms'] == 100.0
    # The answer is light: the per-window series is on the figure, not here.
    assert 'correlation' not in out
    assert 'time' not in out


def test_lag_answers_the_delay_between_the_two_reads(core):
    out = core.windowed_coupling(CASE_URI, FLUX, BPOLO, method='lag',
                                 window_ms=100.0, max_lag_ms=50.0)
    assert out['method'] == 'lag'
    assert out['median_lag_s'] >= 0
    assert 0.0 <= out['max_abs_correlation'] <= 1.0
    # The per-position delay is on the figure, not in the answer.
    assert 'optimal_lag' not in out


def test_coherence_draws_a_picture_of_the_shared_band(core):
    out = core.windowed_coupling(CASE_URI, FLUX, BPOLO, method='coherence',
                                 window_ms=200.0)
    assert out['method'] == 'coherence'
    assert 0.0 <= out['peak']['coherence'] <= 1.0
    assert out['peak']['frequency'] >= 0
    key = out['figure']
    assert key.startswith('CouplingImage:')
    frame = core.api.figureframes[key]
    assert frame.isDrawing()
    low, high = frame.levels()
    assert 0.0 <= low <= high


def test_a_coupling_report_is_a_page_that_keeps_the_facts(core):
    out = core.windowed_coupling(CASE_URI, FLUX, BPOLO, method='coherence',
                                 window_ms=200.0, name='t202_coupling')
    path = out['saved_to']
    assert path.endswith('t202_coupling.html')
    with open(path) as file:
        text = file.read()
    assert FLUX in text
    assert BPOLO in text
    assert 'coherence' in text.lower()
    # The picture is published into the page, the way the report keeps it.
    assert '<img' in text


def test_a_frequency_named_with_one_bound_is_refused(core):
    with pytest.raises(ValueError, match='both or neither'):
        core.windowed_coupling(CASE_URI, FLUX, BPOLO,
                               method='coherence', freq_low=100.0)


def test_a_method_refuses_the_parameters_it_does_not_take(core):
    with pytest.raises(ValueError, match='does not take them'):
        core.windowed_coupling(CASE_URI, FLUX, BPOLO,
                               method='rolling',
                               freq_low=100.0, freq_high=1e4)
