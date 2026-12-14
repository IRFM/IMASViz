# Copyright holders : Commissariat à l'Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The `job_status` tool: the record of one job, and the figure it drew.

Chantier progression temps réel, phase 3a. The registry (phase 1) keeps
one record per call that outlived the wait a surface gives it; this is
the ask that reads one back, on both halves of the contract:

* the gesture (`core_jobs.JobOps`, on the core's own registry): the
  record as it stands -- status, progress, message, partial data, the
  gesture's result or the error that closed it -- and the figure keys
  lifted to the top of the answer on a completed job, because that is
  where `_groundedFigureKeys` reads them;
* the table: the name is offered, its `job_id` is required and the only
  word it takes, and the refusals of the parameter checks speak.

And the grounding decision this phase makes, pinned: `job_status` is a
READ (`agent_guards._READ_GESTURES`), never a work gesture -- it moves
no job and draws nothing, the work a completed job reports was done by
the gesture that wrote the record. A claim on the figure the job drew
stands on this read the way a `list_windows` claim does; a job still
running carries no figure, so it grounds nothing until the job closes.
"""

import pytest

# core first, then the mixins: the entry point decides which half finds the
# name it needs defined (the pattern test_209 and test_226 set)
import imasviz.VizAgent.core  # noqa: F401
from imasviz.VizAgent.agent_guards import (
    _READ_GESTURES, _WORK_GESTURES, _groundedFigureKeys)
from imasviz.VizAgent.core import McpGuiCore
from imasviz.VizAgent.core_jobs import JobOps
from imasviz.VizAgent.jobs import COMPLETED, ERROR, RUNNING, JobRegistry
from imasviz.VizAgent.tools import (
    FAMILIES, TOOLS, TOOL_PARAMETERS, missingParameters, resolveCall,
    unknownParameters)

FIGURE_KEY = 'CouplingImage:1'


class Stand(JobOps):
    """The mixin on a stand-in: the registry is the only thing the read
    asks of the core, and no case, window or session is needed (the
    pattern test_226 and test_232 set)."""

    def __init__(self):
        self.jobs = JobRegistry()


@pytest.fixture
def stand():
    return Stand()


# ------------------------------------------------------------- the gesture

def test_a_running_job_answers_what_it_moved(stand):
    job_id = stand.jobs.start('windowed_coupling',
                              params={'method': 'coherence'})
    stand.jobs.progress(job_id, progress=45, message='la phase est calculée',
                        partial_data={'time': [1.0, 2.0]})
    answer = stand.job_status(job_id)
    assert answer['status'] == RUNNING
    assert answer['tool_name'] == 'windowed_coupling'
    assert answer['progress'] == 45
    assert answer['message'] == 'la phase est calculée'
    assert answer['partial_data'] == {'time': [1.0, 2.0]}
    assert answer['result'] is None
    assert answer['error'] is None
    assert answer['params'] == {'method': 'coherence'}
    assert answer['started_at'] and not answer['finished_at']
    # A job still running has nothing to lift: no figure field at the top.
    assert 'figure' not in answer and 'window' not in answer


def test_a_completed_job_lifts_the_figure_key_to_the_top(stand):
    job_id = stand.jobs.start('windowed_coupling')
    stand.jobs.complete(job_id, result={'peak': 0.8, 'figure': FIGURE_KEY})
    answer = stand.job_status(job_id)
    assert answer['status'] == COMPLETED
    assert answer['result'] == {'peak': 0.8, 'figure': FIGURE_KEY}
    # The lift is what the loop's grounding reads: the key the draw went
    # on, at the top of the answer, the way the gesture that drew it
    # answers it.
    assert answer['figure'] == FIGURE_KEY
    assert 'window' not in answer


def test_the_lift_covers_the_window_and_the_list_fields_and_no_more(stand):
    job_id = stand.jobs.start('plot_slices')
    stand.jobs.complete(job_id, result={
        'window': 'SlicesPlot1',
        'figures': ['SlicesPlot1', 'SlicesPlot2'],
        # `drawn` is the number of points a profile gesture answers -- an
        # int, not a list of keys; lifting it would ground nothing and
        # `_groundedFigureKeys` skips it for the same reason.
        'drawn': 49})
    answer = stand.job_status(job_id)
    assert answer['window'] == 'SlicesPlot1'
    assert answer['figures'] == ['SlicesPlot1', 'SlicesPlot2']
    assert 'drawn' not in answer


def test_an_error_job_carries_its_error_and_lifts_nothing(stand):
    job_id = stand.jobs.start('windowed_coupling')
    stand.jobs.fail(job_id, 'les deux série ne partagent pas une horloge')
    answer = stand.job_status(job_id)
    assert answer['status'] == ERROR
    assert 'horloge' in answer['error']
    assert answer['result'] is None
    assert 'figure' not in answer


def test_an_unknown_job_is_refused_by_name(stand):
    with pytest.raises(ValueError) as raised:
        stand.job_status('no-such-job')
    assert 'no-such-job' in str(raised.value)
    assert 'registry' in str(raised.value)


def test_the_answer_is_a_copy_of_the_record(stand):
    job_id = stand.jobs.start('windowed_coupling')
    answer = stand.job_status(job_id)
    answer['status'] = 'tampered'
    answer['progress'] = 999
    record = stand.jobs.get(job_id)
    assert record['status'] == RUNNING
    assert record['progress'] is None


# ------------------------------------------------------------ the session

def test_the_session_core_owns_the_registry_and_answers_the_read(qapp,
                                                                  tmp_path,
                                                                  monkeypatch):
    """The wiring, on the real core: `McpGuiCore` holds one registry per
    session and the gesture reads it -- the full lifecycle through the
    session's own attribute, no stand-in. No case is opened: the read
    needs none."""
    home = tmp_path / 'jobsHome'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    session = McpGuiCore()
    assert isinstance(session.jobs, JobRegistry)
    job_id = session.jobs.start('windowed_coupling')
    session.jobs.progress(job_id, progress=90,
                          message='le bloc est prêt')
    session.jobs.complete(job_id, result={'peak': 0.8, 'figure': FIGURE_KEY})
    answer = session.job_status(job_id)
    assert answer['status'] == COMPLETED
    assert answer['figure'] == FIGURE_KEY


# --------------------------------------------------------- the table face

def test_the_tool_is_offered_with_one_required_word():
    names = [tool['function']['name'] for tool in TOOLS]
    assert 'job_status' in names
    schema = TOOL_PARAMETERS['job_status']
    assert schema['required'] == ['job_id']
    assert schema['additionalProperties'] is False
    assert list(schema['properties']) == ['job_id']


def test_the_family_answers_it_on_its_own_name():
    families = [family for family in FAMILIES if 'job_status' in family[1]]
    assert len(families) == 1, 'job_status is answered by more than one family'
    label, _members, offers = families[0]
    assert offers == (('job_status', None, ()),), \
        'a standalone answers no discriminant: %s' % (label,)


def test_the_call_resolves_and_the_parameter_checks_speak():
    member, args = resolveCall('job_status', {'job_id': 'abc'})
    assert member == 'job_status'
    assert args == {'job_id': 'abc'}
    assert missingParameters('job_status', {}) == ['job_id']
    assert unknownParameters('job_status', {'job_id': 'abc', 'job': 'abc'}) \
        == ['job']


# ------------------------------------------------------------- the grounding

def test_the_read_is_a_read_and_not_the_work_it_reports():
    assert 'job_status' in _READ_GESTURES
    assert 'job_status' not in _WORK_GESTURES, \
        'the read moves no job and draws nothing: the work it reports is ' \
        'the gesture that wrote the record'


def test_a_completed_job_grounds_a_claim_on_the_figure_it_drew(stand):
    job_id = stand.jobs.start('windowed_coupling')
    # A running job grounds nothing: the draw has not happened yet.
    assert _groundedFigureKeys({'job_id': job_id},
                               stand.job_status(job_id)) == set()
    stand.jobs.complete(job_id, result={'figure': FIGURE_KEY})
    keys = _groundedFigureKeys({'job_id': job_id}, stand.job_status(job_id))
    assert keys == {FIGURE_KEY}


def test_a_job_without_a_figure_grounds_nothing(stand):
    job_id = stand.jobs.start('rolling_correlation_only')
    stand.jobs.complete(job_id, result={'valid_fraction': 0.9})
    keys = _groundedFigureKeys({'job_id': job_id}, stand.job_status(job_id))
    assert keys == set()