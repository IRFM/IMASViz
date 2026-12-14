# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The job registry: one record per long tool call, one event per move.

Chantier progression temps réel, phase 1. The registry is plain Python --
no Qt, no case -- so these tests need neither; what they pin is the contract
the later phases build on: the lifecycle (`start` -> `progress` ->
`complete` / `fail`), the events a surface drains, the refusals by name, and
the two thread facts the design rests on -- events from two threads land
once each, and a job nobody drains stays bounded while its record stays
whole.
"""

import threading

import pytest

from imasviz.VizAgent.jobs import (
    COMPLETED, ERROR, RUNNING, JobRegistry)


def test_a_start_opens_a_job_and_says_so():
    registry = JobRegistry()
    job_id = registry.start('windowed_coupling')
    assert job_id
    record = registry.get(job_id)
    assert record['tool_name'] == 'windowed_coupling'
    assert record['status'] == RUNNING
    assert record['result'] is None
    assert record['error'] is None
    events = registry.drain_events()
    assert len(events) == 1
    assert events[0]['job_id'] == job_id
    assert events[0]['tool_name'] == 'windowed_coupling'
    assert events[0]['status'] == RUNNING


def test_progress_moves_the_job_and_emits_what_it_moved():
    registry = JobRegistry()
    job_id = registry.start('windowed_coupling')
    registry.drain_events()
    registry.progress(job_id, progress=45,
                      message='Calcul de la phase flat_top en cours...',
                      partial_data={'time': [1.0, 2.0]})
    record = registry.get(job_id)
    assert record['progress'] == 45
    assert record['message'].startswith('Calcul de la phase')
    assert record['partial_data'] == {'time': [1.0, 2.0]}
    events = registry.drain_events()
    assert len(events) == 1
    assert events[0]['status'] == RUNNING
    assert events[0]['progress'] == 45
    assert events[0]['partial_data'] == {'time': [1.0, 2.0]}


def test_a_field_left_out_of_a_progress_stays_as_it_was():
    registry = JobRegistry()
    job_id = registry.start('windowed_coupling')
    registry.progress(job_id, progress=10, message='premiere phase')
    registry.progress(job_id, progress=20)
    record = registry.get(job_id)
    assert record['progress'] == 20
    assert record['message'] == 'premiere phase'


def test_complete_closes_the_job_with_its_result():
    registry = JobRegistry()
    job_id = registry.start('windowed_coupling')
    registry.drain_events()
    registry.complete(job_id, result={'peak': 0.8})
    record = registry.get(job_id)
    assert record['status'] == COMPLETED
    assert record['result'] == {'peak': 0.8}
    assert record['finished_at'] is not None
    events = registry.drain_events()
    assert len(events) == 1
    assert events[0]['status'] == COMPLETED
    assert events[0]['result'] == {'peak': 0.8}
    assert 'error' not in events[0]


def test_fail_closes_the_job_naming_the_error():
    registry = JobRegistry()
    job_id = registry.start('windowed_coupling')
    registry.drain_events()
    registry.fail(job_id, ValueError('les deux signaux ne courent pas sur '
                                     'la même horloge'))
    record = registry.get(job_id)
    assert record['status'] == ERROR
    assert 'memes horloge' in record['error'] or 'horloge' in record['error']
    events = registry.drain_events()
    assert len(events) == 1
    assert events[0]['status'] == ERROR
    assert 'horloge' in events[0]['error']
    assert 'result' not in events[0]


def test_a_closed_job_is_closed_once():
    registry = JobRegistry()
    job_id = registry.start('windowed_coupling')
    registry.complete(job_id, result={})
    with pytest.raises(ValueError) as caught:
        registry.complete(job_id, result={'again': True})
    assert job_id in str(caught.value)
    with pytest.raises(ValueError):
        registry.fail(job_id, ValueError('too late'))
    with pytest.raises(ValueError):
        registry.progress(job_id, progress=99)
    record = registry.get(job_id)
    assert record['status'] == COMPLETED
    assert record['result'] == {}
    assert record['progress'] is None


def test_an_unknown_job_is_refused_by_name():
    registry = JobRegistry()
    for ask in (lambda: registry.get('nope'),
                lambda: registry.progress('nope', progress=1),
                lambda: registry.complete('nope'),
                lambda: registry.fail('nope', ValueError('x'))):
        with pytest.raises(ValueError) as caught:
            ask()
        assert 'nope' in str(caught.value)


def test_drain_takes_each_event_once():
    registry = JobRegistry()
    job_id = registry.start('windowed_coupling')
    registry.progress(job_id, progress=10)
    registry.progress(job_id, progress=20)
    events = registry.drain_events()
    assert [event['progress'] for event in events] == [None, 10, 20]
    assert registry.drain_events() == []


def test_a_job_nobody_drains_stays_bounded_while_the_record_stays_whole():
    registry = JobRegistry(event_bound=10)
    job_id = registry.start('windowed_coupling')
    for step in range(25):
        registry.progress(job_id, progress=step,
                          message='phase %d' % step)
    events = registry.drain_events()
    assert len(events) == 10
    assert events[-1]['message'] == 'phase 24'
    assert events[0]['message'] == 'phase 15'
    record = registry.get(job_id)
    assert record['progress'] == 24
    assert record['message'] == 'phase 24'


def test_two_threads_progressing_land_once_each():
    registry = JobRegistry()
    job_id = registry.start('windowed_coupling')
    registry.drain_events()

    def worker(tag, count):
        for step in range(count):
            registry.progress(job_id, message='%s-%d' % (tag, step))

    threads = [threading.Thread(target=worker, args=(tag, 25))
               for tag in ('a', 'b', 'c', 'd')]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    events = registry.drain_events()
    messages = [event['message'] for event in events]
    assert len(messages) == 100
    assert len(set(messages)) == 100