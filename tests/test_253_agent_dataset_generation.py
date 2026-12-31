# Copyright holders : Commissariat à l'Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C
# open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted
# upon downloading the software and/or exercising any of the rights granted
# under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""The agent tool-use dataset generator.

What it pins:

* the template holes resolve against real tool results, in call order,
  and an unfilled hole is a refusal, never a guess;
* ``{{...}}`` survives as a literal hole (a prompt body saved through a
  tool keeps its own variables);
* the scenario catalogue covers every offered family, with unique ids
  and no call spelled under a member name (``resolveCall`` refuses
  those, so a scenario written that way could only ever be rejected);
* on the reference case, a small batch generates end to end and the
  JSONL it writes parses, with ``tools.json`` identical to
  ``tools.TOOLS``.
"""

import json
import os

import pytest

from scripts.agent_dataset import generate, scenarios
from scripts.agent_dataset.generate import (resolve_template,
                                            resolve_value)

from conftest import case_uri_or_skip

pytestmark = [pytest.mark.ui]


# ------------------------------------------------------------ templates


def test_template_holes_walk_results_in_call_order():
    results = [{'uri': 'U'}, {'figure': 'Plot1', 'x': [1, 2, 3]}]
    assert resolve_template('{r0.uri} -> {r1.figure} ({r1.x|len} pts)',
                            results) == 'U -> Plot1 (3 pts)'


def test_template_hole_on_a_missing_key_is_refused():
    with pytest.raises(KeyError):
        resolve_template('{r0.nope}', [{'uri': 'U'}])


def test_template_hole_on_a_result_not_yet_seen_is_refused():
    with pytest.raises(KeyError):
        resolve_template('{r1.uri}', [{'uri': 'U'}])


def test_doubled_braces_survive_as_a_literal_hole():
    results = [{'uri': 'U'}]
    assert resolve_template('Shot {{shot}} at {r0.uri}', results) == \
        'Shot {shot} at U'
    assert resolve_value({'text': 'Shot {{shot}} at {r0.uri}'}, results) == \
        {'text': 'Shot {shot} at U'}


def test_resolve_value_walks_nested_arguments():
    results = [{'figure': 'Plot1'}]
    assert resolve_value({'figure_key': '{r0.figure}', 'n': 2}, results) == \
        {'figure_key': 'Plot1', 'n': 2}


# ------------------------------------------------------------ catalogue


def test_the_catalogue_covers_every_offered_family():
    from imasviz.VizAgent import tools
    families = {scenario['family'] for scenario in scenarios.SCENARIOS}
    assert families == set(tools.offeredNames())
    assert len(scenarios.SCENARIOS) >= 100


def test_scenario_ids_are_unique_and_languages_are_fr_or_en():
    ids = [scenario['id'] for scenario in scenarios.SCENARIOS]
    assert len(ids) == len(set(ids))
    assert {scenario['language'] for scenario in scenarios.SCENARIOS} == \
        {'fr', 'en'}


def test_no_scenario_calls_a_member_by_its_own_name():
    """A member name is refused by resolveCall; scenarios must spell
    the group, or the trajectory can only ever be rejected."""
    from imasviz.VizAgent import tools
    offered = set(tools.offeredNames())
    members = set(tools.memberNames())
    for scenario in scenarios.SCENARIOS:
        for name, _args in scenario['calls']:
            assert name in offered, (scenario['id'], name)
            assert name not in members - offered, (scenario['id'], name)


# ------------------------------------------------------------ generation


def test_a_small_batch_generates_on_the_reference_case(tmp_path):
    if case_uri_or_skip() is None:
        pytest.skip('reference case not reachable')
    summary = generate.generate_dataset(
        scenarios.SCENARIOS, tmp_path,
        only_families={'manage_case', 'describe_method'})
    assert summary['rejected'] == 0, summary['rejected_ids']
    assert summary['accepted'] >= 6
    lines = (tmp_path / 'agent_tool_use.jsonl').read_text(
        encoding='utf-8').splitlines()
    assert len(lines) == summary['accepted']
    for line in lines:
        record = json.loads(line)
        messages = record['messages']
        assert messages[0]['role'] == 'system'
        assert messages[1]['role'] == 'user'
        assert messages[-1]['role'] == 'assistant'
        assert messages[-1]['content']
        tool_calls = [m for m in messages if m.get('tool_calls')]
        assert tool_calls, record['id']
        for message in messages:
            if message['role'] == 'assistant' and message.get('tool_calls'):
                for call in message['tool_calls']:
                    json.loads(call['function']['arguments'])
            if message['role'] == 'tool':
                json.loads(message['content'])
    from imasviz.VizAgent import tools
    assert json.loads((tmp_path / 'tools.json').read_text(
        encoding='utf-8')) == tools.TOOLS
    assert os.path.exists(tmp_path / 'README.md')
