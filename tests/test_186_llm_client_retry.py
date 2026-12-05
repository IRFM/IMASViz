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
"""The LLM client's retry policy and its shared HTTP plumbing.

Every endpoint call -- the LLM, the embeddings -- goes through the one
``_request`` helper, and **what is retried is what costs nothing to
retry**: a connection refused is the transient shape and costs nothing
(measured, 0,01 s for the whole pair), so it is retried once with a short
backoff; a non-2xx answer is never retried, because the server said
something; a caller asking for one attempt gets one.

A **timeout** is the shape this file grew for, and it is the one that is
neither. It spends its whole budget every time it is spent, so repeating it
doubles the wait and answers the same thing -- measured on Python 3.11.5
against a server that accepts the connection and never answers, a 1 s
timeout with the module's two attempts cost **2,02 s**, and the refusal said
``Cannot reach``, which was false: the server was there and simply did not
answer. It is now an ``EndpointTimeout``, named apart from an unreachable
endpoint and spent once.

Two shapes carry it, and they arrive differently -- measured, which is why
both are pinned here rather than one: a timeout of the **read** (the
connection is made, the answer never comes) reaches ``urlopen``'s caller as
a bare ``TimeoutError`` with no ``.reason``, while a timeout of the
**connection** (the SYN goes into a void) arrives as a ``URLError`` whose
``.reason`` *is* that ``TimeoutError``. A refused connection also arrives as
a ``URLError``, with a ``ConnectionRefusedError`` as its reason -- so the
test is on the type of the reason, never on its text: the two print almost
alike.
"""

import io
import socket
import threading
import time
import urllib.error

import pytest

from imasviz.VizAgent.llm_client import (EndpointTimeout, HTTPStatusError,
                                         _request)


def test_a_transient_failure_is_retried_once(monkeypatch):
    """The server is absent -- the transient shape: one retry, then the
    answer or the named refusal. Never a second refusal in a row, never
    silence."""
    calls = []

    class Response:
        def read(self):
            return b'{"ok": true}'

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=None):
        calls.append(1)
        if len(calls) == 1:
            raise urllib.error.URLError('connection refused')
        return Response()

    monkeypatch.setattr('urllib.request.urlopen', fake_urlopen)
    raw = _request('POST', 'http://127.0.0.1:1/x', {'a': 1}, None, 1.0,
                   label='LLM', attempts=2, backoff=0.01)
    assert raw == '{"ok": true}'
    assert len(calls) == 2


def test_a_non_2xx_is_never_retried(monkeypatch):
    """The server said something; a second try would only repeat it."""
    calls = []

    def fake_urlopen(req, timeout=None):
        calls.append(1)
        raise urllib.error.HTTPError(
            'http://127.0.0.1:1/x', 500, 'Internal', {},
            io.BytesIO(b'boom'))

    monkeypatch.setattr('urllib.request.urlopen', fake_urlopen)
    with pytest.raises(HTTPStatusError) as excinfo:
        _request('POST', 'http://127.0.0.1:1/x', {'a': 1}, None, 1.0,
                 label='LLM', attempts=2, backoff=0.01)
    assert excinfo.value.status == 500
    assert len(calls) == 1


def test_one_attempt_when_it_is_asked_for(monkeypatch):
    calls = []

    def fake_urlopen(req, timeout=None):
        calls.append(1)
        raise urllib.error.URLError('connection refused')

    monkeypatch.setattr('urllib.request.urlopen', fake_urlopen)
    with pytest.raises(ConnectionError):
        _request('POST', 'http://127.0.0.1:1/x', {'a': 1}, None, 1.0,
                 label='LLM', attempts=1, backoff=0.01)
    assert len(calls) == 1


def test_a_persistent_connection_failure_names_the_endpoint(monkeypatch):
    def fake_urlopen(req, timeout=None):
        raise urllib.error.URLError('connection refused')

    monkeypatch.setattr('urllib.request.urlopen', fake_urlopen)
    with pytest.raises(ConnectionError) as excinfo:
        _request('POST', 'http://127.0.0.1:1/x', {'a': 1}, None, 0.1,
                 label='LLM', attempts=2, backoff=0.01)
    assert '127.0.0.1:1' in str(excinfo.value)


# ------------------------------------------------- the timeout, spent once


def test_a_read_timeout_is_not_retried(monkeypatch):
    """A server that accepts and never answers is asked once.

    The bare ``TimeoutError`` is the shape a **read** timeout takes -- no
    ``URLError`` wrapper, no ``.reason`` -- and it is the half of the refusal
    that used to be spent twice.
    """
    calls = []

    def fake_urlopen(req, timeout=None):
        calls.append(1)
        raise TimeoutError('timed out')

    monkeypatch.setattr('urllib.request.urlopen', fake_urlopen)
    with pytest.raises(EndpointTimeout):
        _request('POST', 'http://127.0.0.1:1/x', {'a': 1}, None, 0.1,
                 label='LLM', attempts=2, backoff=0.01)
    assert len(calls) == 1, 'the timeout was spent %d times' % len(calls)


def test_a_connect_timeout_is_not_retried(monkeypatch):
    """The same refusal when the connection itself never completes.

    It arrives wrapped, and the reason carries the type -- so the branch that
    reads ``URLError`` has to look at the reason and not at its text.
    """
    calls = []

    def fake_urlopen(req, timeout=None):
        calls.append(1)
        raise urllib.error.URLError(TimeoutError('timed out'))

    monkeypatch.setattr('urllib.request.urlopen', fake_urlopen)
    with pytest.raises(EndpointTimeout):
        _request('POST', 'http://127.0.0.1:1/x', {'a': 1}, None, 0.1,
                 label='LLM', attempts=2, backoff=0.01)
    assert len(calls) == 1, 'the timeout was spent %d times' % len(calls)


def test_a_timeout_is_a_connection_error_so_no_caller_changes(monkeypatch):
    """The named refusal stays under the name every face already reads.

    ``EndpointTimeout`` is a ``ConnectionError`` on purpose: no face of the
    application catches that name today, and the ones that will read the
    endpoint's silence should not have to learn two.
    """
    def fake_urlopen(req, timeout=None):
        raise TimeoutError('timed out')

    monkeypatch.setattr('urllib.request.urlopen', fake_urlopen)
    with pytest.raises(ConnectionError) as excinfo:
        _request('POST', 'http://127.0.0.1:1/x', {'a': 1}, None, 0.1,
                 label='LLM', attempts=1)
    assert isinstance(excinfo.value, EndpointTimeout)


def test_a_timeout_does_not_say_the_endpoint_is_unreachable(monkeypatch):
    """The two refusals say different things, and both are true.

    ``Cannot reach`` would send the user to start a server that is already
    running; the timeout names the seconds and says what to do about them.
    """
    def fake_urlopen(req, timeout=None):
        raise TimeoutError('timed out')

    monkeypatch.setattr('urllib.request.urlopen', fake_urlopen)
    with pytest.raises(EndpointTimeout) as excinfo:
        _request('POST', 'http://127.0.0.1:7/x', {'a': 1}, None, 120.0,
                 label='LLM', attempts=1)
    said = str(excinfo.value)
    assert 'Cannot reach' not in said, said
    assert '120.0 s' in said, said
    assert 'http://127.0.0.1:7/x' in said, said


def test_a_refused_connection_is_still_retried(monkeypatch):
    """The contrast, in one place: free to repeat, so repeated.

    A refused connection costs nothing -- measured, 0,01 s for the pair
    against 2,02 s for a 1 s timeout spent twice -- which is the whole
    reason the two shapes are treated differently.
    """
    calls = []

    def fake_urlopen(req, timeout=None):
        calls.append(1)
        raise urllib.error.URLError(ConnectionRefusedError(
            111, 'Connection refused'))

    monkeypatch.setattr('urllib.request.urlopen', fake_urlopen)
    with pytest.raises(ConnectionError) as excinfo:
        _request('POST', 'http://127.0.0.1:1/x', {'a': 1}, None, 0.1,
                 label='LLM', attempts=2, backoff=0.01)
    assert len(calls) == 2
    assert 'Cannot reach' in str(excinfo.value)
    assert not isinstance(excinfo.value, EndpointTimeout)


def test_a_real_silent_server_is_asked_once():
    """The same rule on a real socket, counted rather than timed.

    The fakes above can only pin what the module does with the exception it
    is handed; this one pins what ``urlopen`` actually raises, which is what
    the two branches were written against. The count of the connections the
    server accepted is the signal, and it does not move with the load of the
    node -- a wall-clock assertion here would.
    """
    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(('127.0.0.1', 0))
    server.listen(8)
    port = server.getsockname()[1]
    accepted = []

    def serve():
        while True:
            try:
                connection, _ = server.accept()
            except OSError:
                return
            accepted.append(connection)       # accepted, never answered

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        with pytest.raises(EndpointTimeout):
            _request('POST', 'http://127.0.0.1:%d/x' % port, {'a': 1}, None,
                     0.3, label='LLM', attempts=2, backoff=0.01)
        # A connection the client opens lands here at once; the pause is for
        # the one a *second* attempt would have opened, so that a retry
        # cannot pass for a single ask by arriving late.
        time.sleep(0.3)
        assert len(accepted) == 1, (
            'the endpoint was asked %d times: a timeout spends its whole '
            'budget every time' % len(accepted))
    finally:
        for connection in accepted:
            connection.close()
        server.close()
