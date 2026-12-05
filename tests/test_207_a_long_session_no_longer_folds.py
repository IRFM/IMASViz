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
"""The widened history guard -- chantier 6.2.

A fold rewrites the head of the conversation: the summary line carries a
count that grows at every fold, and it is the first message of the history,
so the model server's prefix cache misses on everything that follows and the
next ask pays a cold prefill of the whole history -- measured at ~5 s for
27 000 tokens (a renvoi of the same history costs 0,19 s). The old guard
(``MAX_HISTORY_TURNS = 6``) fired from the 7th accepted ask of a session,
which is inside the useful life of any session.

Measured 2026-12-05 on the local endpoint (llama-server,
``Qwen4-35B-A3B-GGUF:UD-Q4_K_M``, n_ctx 1 048 576): generation holds
~45-52 tok/s up to ~200 000 tokens of context, then drops to ~32 tok/s at
400 000. The window is therefore set where a fold essentially never fires
inside a session: 128 turns, and 256 KiB -- ~108 000 tokens at the measured
~2,4 caractères/token, half the good region, with room to spare.

What this file pins, off the case and off the network:

* a long session no longer folds: 100 turns -- sixteen times the old
  window -- come back exactly as they went in. This is the regression pin:
  the old guard folded this history from its 7th turn, and every ask that
  followed re-sent a rewritten head;
* the window is the measured one: the two constants stand at the values the
  measurement chose, so narrowing them is a decision and not a drift.
"""

from imasviz.VizAgent.agent import (
    MAX_HISTORY_CHARS,
    MAX_HISTORY_TURNS,
    _compactHistory,
)


def _turn(i):
    """One accepted turn, as the loop stores it: the ask and the final answer."""
    return [{'role': 'user', 'content': 'ask %d' % i},
            {'role': 'assistant', 'content': 'answer %d' % i}]


def _history(n):
    return [m for i in range(n) for m in _turn(i)]


def test_a_long_session_no_longer_folds(qapp):
    """100 turns come back exactly as they went in.

    Sixteen times the old window, and still under the new one: the fold
    does not fire, the history stands whole, and the next ask re-sends a
    prefix the server can cache. Under the old guard (6 turns) this history
    folded from its 7th turn.
    """
    history = _history(100)
    assert _compactHistory(history) == history


def test_the_window_is_the_measured_one(qapp):
    """The two constants stand at the values the 2026-12-05 measurement
    chose: a fold rewrites the head of the conversation, so the window is
    wide enough that one never fires inside a session -- and generation
    holds up to ~200 000 tokens, so the byte budget stays inside the
    measured good region. Narrowing either one is a decision, and this
    line is where it shows."""
    assert MAX_HISTORY_TURNS == 128
    assert MAX_HISTORY_CHARS == 256 * 1024