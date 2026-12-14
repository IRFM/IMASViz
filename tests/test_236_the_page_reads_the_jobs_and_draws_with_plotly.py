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
"""The page reads the jobs and draws with the Plotly the node holds.

Chantier « progression temps réel des appels MCP », phase 5. The stream
of phase 4 is what a page reads with `EventSource`; this is the reading
side: the Jobs section of `viz_web/static/index.html`, and the chart
library it draws with.

What is pinned here, and why:

* the bundle's road -- `GET /static/plotly.min.js` serves
  `plotly/package_data/plotly.min.js` off the installed package, as
  `application/javascript`. No CDN (the page is reached through a
  tunnel, where a CDN would not answer) and no vendored copy in the
  repository (a four-megabyte file in git is a file nobody updates);
* the named refusal -- a node without the package answers the route's
  sentence as JSON, the way every refusal of this server is, and the
  page prints that sentence beside the section instead of a chart;
* the page's wiring, read off the file it ships in: the EventSource on
  `/api/events`, the four event names of the contract, the filter, the
  `defer` script tag that names the route, the Read button that asks
  `job_status` (the result is not on the stream -- the registry keeps
  it), and the draw itself.
"""

import os

import pytest
from starlette.testclient import TestClient

from imasviz.VizAgent.jobs import JobRegistry

import viz_web.server
from viz_web.server import buildApp
from viz_web.web_session import WebSession

from test_120_viz_web_routes import FakeWindow, ScriptedLLM

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX = os.path.join(REPO_ROOT, 'viz_web', 'static', 'index.html')


class JobCore:
    """The core a route test serves: the job registry and nothing else --
    the plotly route reads no gesture, and the session is built whole."""


def build(tmp_path):
    session = WebSession(app=None, window=FakeWindow(), core=JobCore(),
                         client=ScriptedLLM([]),
                         shots_dir=str(tmp_path / 'shots'),
                         max_turns=8)
    return session


def page():
    with open(INDEX, 'r', encoding='utf-8') as f:
        return f.read()


def plotly_bundle_path():
    """The bundle the installed plotly carries, or `None` when the
    package is not on this node -- the refusal the route answers with is
    pinned beside, so both halves of the agreement hold either way."""
    try:
        return viz_web.server._plotlyJsPath()
    except ValueError:
        return None


# ------------------------------------------------------------- the bundle

def test_the_route_serves_the_bundle_the_package_carries(tmp_path):
    """The bundle's road: the route answers the file the installed plotly
    package carries, byte for byte, as `application/javascript` -- the
    page draws with the library the node holds, not a copy of its own."""
    bundle = plotly_bundle_path()
    if bundle is None:
        pytest.skip('plotly is not installed on this node: the refusal is '
                    'the agreement, and the test below pins it')
    client = TestClient(buildApp(build(tmp_path)), base_url='http://t')
    response = client.get('/static/plotly.min.js')
    assert response.status_code == 200
    assert response.headers['content-type'].startswith('application/javascript')
    with open(bundle, 'rb') as f:
        whole = f.read()
    assert response.content == whole
    # The browser holds the copy it fetched: a four-megabyte bundle is
    # fetched once, not once per page load.
    assert 'max-age' in response.headers.get('cache-control', '')


def test_the_route_refuses_by_name_without_the_package(tmp_path, monkeypatch):
    """A node without plotly: the route answers its sentence as JSON, the
    way every refusal of this server is -- never a silence the page has
    to guess at, and never a half-loaded library."""
    def refuse():
        raise ValueError(
            'plotly is not installed on this node: the page draws with the '
            'bundle the plotly package carries, and `pip install plotly` is '
            'what puts it there.')
    monkeypatch.setattr(viz_web.server, '_plotlyJsPath', refuse)
    client = TestClient(buildApp(build(tmp_path)), base_url='http://t')
    response = client.get('/static/plotly.min.js')
    assert response.status_code == 500
    assert 'plotly is not installed' in response.json()['error']
    assert 'pip install plotly' in response.json()['error']


# ------------------------------------------------------------------- the page

def test_the_page_reads_the_job_stream():
    """The Jobs section is a reader of `/api/events`, and a native one:
    `EventSource` reconnects on its own -- the reason the transport was
    SSE and not a WebSocket -- and it listens to the four names the
    contract gives, each fielded by the six fields of phase 4."""
    text = page()
    assert "new EventSource('/api/events')" in text, \
        'the page does not open the job stream'
    for name in ('job_started', 'job_progress', 'job_completed',
                 'job_error'):
        assert name in text, 'the page does not read %s' % name
    # The keepalive comments are the stream's, not the session's: the
    # reader skips them (EventSource ignores them by the API itself, and
    # the note below is what a dropped stream wears).
    assert 'reconnects on its own' in text


def test_the_page_filters_the_jobs():
    """The filter the chantier names: by job id or by tool, one input,
    applied as it is typed."""
    text = page()
    assert 'id="jobFilter"' in text, 'no filter input on the Jobs section'
    assert 'applyJobFilter' in text, 'the filter is not applied'
    assert 'jobId.indexOf(text)' in text, 'the filter does not read the job id'


def test_the_page_draws_with_the_served_bundle():
    """The chart library's road and its use: the `defer` script tag names
    the session's own route -- never a CDN, the page is reached through a
    tunnel -- and the draw is `Plotly.newPlot` on the arrays an answer
    carries, the JSON standing in when there are none."""
    text = page()
    assert 'src="/static/plotly.min.js"' in text, \
        'the page does not load the bundle the session serves'
    assert 'src="/static/plotly.min.js" defer' in text, \
        'the bundle blocks the parse'
    assert 'Plotly.newPlot' in text, 'the page does not draw with Plotly'
    assert 'plotTraces' in text, 'no reading of the arrays an answer carries'
    # The refusal is printed, not swallowed: a node without the package
    # answers the route's sentence, and the page shows it.
    assert 'notePlotlyRefusal' in text, 'the Plotly refusal is not named'


def test_the_page_asks_job_status_for_the_answer():
    """The result is not on the stream -- the registry keeps it, and
    `job_status` is the read that answers it (the loop grounds work on
    that read). A finished job therefore carries a Read button, and the
    button asks that gesture by name."""
    text = page()
    assert "gesture('job_status'" in text, \
        'the Read button does not ask job_status'
    assert 'Read' in text, 'a finished job carries no way to read its answer'
    # The error of a closed job is read the same way: the stream names
    # the job as errored, the record says why.
    assert 'record.error' in text, 'the error of a closed job is not read'


def test_the_jobs_section_is_english_and_has_its_empty():
    """The page's language agreement (test_121) reaches the new section:
    its heading, its empty and its filter stand in English."""
    text = page()
    assert '<h2>Jobs</h2>' in text, 'no Jobs section'
    assert 'No job yet.' in text, 'the Jobs section has no empty state'
    assert 'Filter by job id or tool' in text, 'the filter says nothing'