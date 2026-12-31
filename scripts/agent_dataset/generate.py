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
"""Generate the agent tool-use dataset from scripted scenarios.

A scenario (``scenarios.py``) is replayed through the real ``AgentLoop``
against a fresh ``McpGuiCore`` on the reference case, with a scripted LLM
that answers the planned calls in the offered spelling and a final answer
templated from the real tool results it has just seen. The accepted
``AgentLoop.history`` -- the system prompt plus the turn, tool traffic
included, loop-internal re-anchors excluded -- is emitted as one OpenAI
tools JSONL line.

A scenario that the loop refuses, or whose template cannot be filled
from the results, is rejected with a reason and never written. The
schema itself (``TOOLS``) is dumped once, from its source, into
``tools.json`` beside the data, so the dataset cannot drift from the
vocabulary the loop is offered.

The imasviz imports are lazy: the template helpers below are pure
Python, and importing this module does not pull Qt or the IMAS HLI.
"""

import argparse
import json
import os
import re
import sys
import tempfile

_HOLE = re.compile(r'\{([^{}]+)\}')


def _lookup(results, expression):
    """Resolve one ``{...}`` hole against the tool results, in order.

    ``r2.curves.0.n`` walks the third result (0-based, in call order);
    a trailing ``|len`` answers the length of what was walked; ``HOME``
    answers the current environment value. Anything else is a hole the
    results cannot fill, and the scenario is rejected rather than
    written with a guess.
    """
    base, sep, suffix = expression.partition('|')
    parts = base.split('.')
    head = parts[0]
    if head == 'HOME':
        if len(parts) != 1:
            raise KeyError('bad hole {%s}' % expression)
        value = os.environ.get('HOME')
    elif head.startswith('r') and head[1:].isdigit():
        index = int(head[1:])
        if index >= len(results):
            raise KeyError('hole {%s} asks result %d, only %d seen'
                           % (expression, index, len(results)))
        value = results[index]
        for part in parts[1:]:
            if isinstance(value, dict):
                if part not in value:
                    raise KeyError('hole {%s}: %r has no %r'
                                   % (expression, list(value), part))
                value = value[part]
            elif isinstance(value, (list, tuple)) and part.isdigit():
                if int(part) >= len(value):
                    raise KeyError('hole {%s}: index %s out of %d'
                                   % (expression, part, len(value)))
                value = value[int(part)]
            else:
                raise KeyError('hole {%s}: cannot walk %r through %r'
                               % (expression, type(value).__name__, part))
    else:
        raise KeyError('bad hole {%s}' % expression)
    if sep:
        if suffix != 'len':
            raise KeyError('bad hole {%s}: unknown filter %r'
                           % (expression, suffix))
        return len(value)
    return value


def _render(value):
    if isinstance(value, (list, tuple)):
        return ', '.join(str(item) for item in value)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _substitute(text, results):
    """Fill holes, honouring ``{{...}}`` as a literal ``{...}``.

    A prompt body saved through a tool may itself carry holes
    (``Shot {{shot}} analysis.``); those are the tool's variables, not
    this generator's, and must survive the resolution untouched.
    """
    text = text.replace('{{', '\x00').replace('}}', '\x01')
    text = _HOLE.sub(
        lambda match: _render(_lookup(results, match.group(1))), text)
    return text.replace('\x00', '{').replace('\x01', '}')


def resolve_template(text, results):
    """Fill every ``{...}`` hole of a final-answer template."""
    return _substitute(text, results)


def resolve_value(value, results):
    """Resolve holes inside an argument value, recursively."""
    if isinstance(value, str):
        return _substitute(value, results)
    if isinstance(value, dict):
        return {key: resolve_value(item, results)
                for key, item in value.items()}
    if isinstance(value, list):
        return [resolve_value(item, results) for item in value]
    return value


class ScriptedLLM:
    """An LLM that plays a scenario: planned calls, then a grounded final.

    It reads the tool results back from the ``messages`` the loop hands
    it -- the same wire the real client reads -- so the final answer is
    templated from what the core actually answered, never from the
    scenario's hopes. A refused call still lands a tool message, and
    the next planned call is the corrected one.
    """

    def __init__(self, scenario):
        self.scenario = scenario
        self._planned = list(scenario['calls'])
        self.results = []
        # Tool messages are harvested by position, not by `tool_call_id`:
        # the loop numbers ids per response (`call_0` on every turn), so
        # an id set would drop every result after the first.
        self._messages_seen = 0
        self.calls = []

    def _harvest_results(self, messages):
        for message in messages[self._messages_seen:]:
            if message.get('role') != 'tool':
                continue
            try:
                parsed = json.loads(message.get('content') or '{}')
            except ValueError:
                parsed = {}
            if parsed.get('error') is not None:
                self.results.append({'error': parsed['error']})
            else:
                self.results.append(parsed.get('result'))
        self._messages_seen = len(messages)

    def chat(self, messages, tools=None, **kwargs):
        from imasviz.VizAgent.llm_client import LLMResponse
        self.calls.append({'messages': list(messages), 'tools': tools})
        self._harvest_results(messages)
        if self._planned:
            name, args = self._planned.pop(0)
            return LLMResponse(
                tool_calls=[{'name': name,
                             'args': resolve_value(args, self.results)}])
        return LLMResponse(
            content=resolve_template(self.scenario['final'], self.results))


class FakeDispatcher:
    """A synchronous dispatcher: runs the function on the calling thread."""

    def call(self, function, timeout=300.0):
        return function()


def _validate_trajectory(scenario, messages):
    """Refuse a trajectory that is not a legal offered-spelling run.

    A call the loop itself refused (its ``tool`` message carries an
    error) is exempt when the scenario declares ``allow_invalid`` --
    that refusal is the lesson, and it may sit behind setup calls, not
    necessarily first.
    """
    from imasviz.VizAgent.tools import (missingParameters,
                                        resolveCall, unknownParameters)
    calls = []  # (call, refused?) in wire order
    next_call = 0
    for message in messages:
        if message.get('role') == 'assistant' and message.get('tool_calls'):
            calls.extend((call, False) for call in message['tool_calls'])
        elif message.get('role') == 'tool' and next_call < len(calls):
            try:
                refused = json.loads(message.get('content') or '{}').get(
                    'error') is not None
            except ValueError:
                refused = False
            calls[next_call] = (calls[next_call][0], refused)
            next_call += 1
    if not calls:
        raise ValueError('no tool call in the trajectory')
    for call, refused in calls:
        if refused and scenario.get('allow_invalid'):
            continue
        args = json.loads(call['function']['arguments'])
        resolveCall(call['function']['name'], args)
        unknown = unknownParameters(call['function']['name'], args)
        if unknown:
            raise ValueError('%s: unknown parameters %s'
                             % (call['function']['name'], unknown))
        missing = missingParameters(call['function']['name'], args)
        if missing:
            raise ValueError('%s: missing parameters %s'
                             % (call['function']['name'], missing))
    final = messages[-1]
    if final.get('role') != 'assistant' or not final.get('content'):
        raise ValueError('trajectory does not end on a final answer')


def _default_core():
    from PySide6.QtWidgets import QApplication
    if QApplication.instance() is None:
        QApplication([])
    from mcp_server.core import McpGuiCore
    return McpGuiCore()


def run_scenario(scenario, core_factory=None):
    """Replay one scenario; return its dataset record, or raise."""
    from imasviz.VizAgent.agent import AgentLoop
    from imasviz.VizAgent.tools import SYSTEM_INSTRUCTIONS

    home = tempfile.mkdtemp(prefix='agent-dataset-home-')
    previous_home = os.environ.get('HOME')
    os.environ['HOME'] = home
    try:
        core = (core_factory or _default_core)()
        setup = scenario.get('setup')
        if setup is not None:
            setup(core)
        llm = ScriptedLLM(scenario)
        loop = AgentLoop(core=core, llm=llm, dispatcher=FakeDispatcher())
        finished = []
        loop.askFinished.connect(finished.append)
        loop.ask(scenario['prompt'], tools_mode='verbose')
        if finished != [None]:
            raise ValueError('loop refused the ask: %r' % (finished,))
        messages = [{'role': 'system', 'content': SYSTEM_INSTRUCTIONS}]
        messages += list(loop.history)
        _validate_trajectory(scenario, messages)
        return {'id': scenario['id'], 'family': scenario['family'],
                'language': scenario['language'], 'messages': messages}
    finally:
        if previous_home is None:
            os.environ.pop('HOME', None)
        else:
            os.environ['HOME'] = previous_home


def _write_readme(path, summary):
    lines = [
        '# IMASViz agent tool-use dataset',
        '',
        'Generated by `scripts/agent_dataset/generate.py` from scripted',
        'scenarios replayed against the real `McpGuiCore` on the reference',
        'case through the real `AgentLoop`. One JSONL line per trajectory:',
        'system prompt, user prompt, `assistant` tool calls and `tool`',
        'results in the OpenAI tools shape, then the final answer.',
        '',
        '- Case: `%s`, data dictionary `%s`' % (summary['case_uri'],
                                                summary['dd_version']),
        '- Generated: %s' % summary['generated'],
        '- Trajectories: %d accepted, %d rejected' % (summary['accepted'],
                                                      summary['rejected']),
        '- Tools schema: `tools.json` (dumped from `imasviz/VizAgent/tools.py`).',
        '',
        '## Per family',
        '',
        '| family | trajectories | fr | en |',
        '|---|---|---|---|',
    ]
    for family in sorted(summary['families']):
        counts = summary['families'][family]
        lines.append('| %s | %d | %d | %d |'
                     % (family, counts['total'], counts.get('fr', 0),
                        counts.get('en', 0)))
    lines.append('')
    if summary['rejected_ids']:
        lines += ['## Rejected scenarios', '']
        lines += ['- %s: %s' % (sid, why)
                  for sid, why in summary['rejected_ids']]
        lines.append('')
    path.write_text('\n'.join(lines), encoding='utf-8')


def generate_dataset(scenarios, out_dir, core_factory=None,
                     only_families=None, only_ids=None):
    """Run every selected scenario and write the dataset to ``out_dir``."""
    from datetime import date
    from imasviz.VizAgent import tools as agent_tools

    out = os.fspath(out_dir)
    os.makedirs(out, exist_ok=True)
    selected = [s for s in scenarios
                if (not only_families or s['family'] in only_families)
                and (not only_ids or s['id'] in only_ids)]
    records, rejected = [], []
    for scenario in selected:
        try:
            records.append(run_scenario(scenario, core_factory=core_factory))
            print('ok      %s' % scenario['id'])
        except Exception as error:  # a rejected scenario is data, not a crash
            rejected.append((scenario['id'], str(error)))
            print('REJECTED %s: %s' % (scenario['id'], error))
    with open(os.path.join(out, 'agent_tool_use.jsonl'), 'w',
              encoding='utf-8') as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + '\n')
    with open(os.path.join(out, 'tools.json'), 'w',
              encoding='utf-8') as handle:
        json.dump(agent_tools.TOOLS, handle, ensure_ascii=False, indent=1)
    families = {}
    for record in records:
        counts = families.setdefault(record['family'],
                                     {'total': 0, 'fr': 0, 'en': 0})
        counts['total'] += 1
        counts[record['language']] = counts.get(record['language'], 0) + 1
    summary = {'case_uri': os.environ.get(
        'IMASVIZ_TEST_URI',
        'imas:hdf5?path=/afs/eufus.eu/g2itmdev/user/g2lfleur/public/imasdb/west/3/54924/0'),
        'dd_version': os.environ.get('IMASVIZ_TEST_CASE_DD_VERSION', '3.35.0'),
        'generated': date.today().isoformat(),
        'accepted': len(records), 'rejected': len(rejected),
        'families': families, 'rejected_ids': rejected}
    _write_readme(__import__('pathlib').Path(out) / 'README.md', summary)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(
        description='Generate the IMASViz agent tool-use dataset.')
    parser.add_argument('--out', default='dataset',
                        help='output directory (default: dataset)')
    parser.add_argument('--family', action='append', default=None,
                        help='only generate this family (repeatable)')
    parser.add_argument('--only', action='append', default=None,
                        help='only generate this scenario id (repeatable)')
    args = parser.parse_args(argv)
    from scripts.agent_dataset.scenarios import SCENARIOS
    summary = generate_dataset(SCENARIOS, args.out,
                               only_families=set(args.family) if args.family else None,
                               only_ids=set(args.only) if args.only else None)
    print('accepted %d, rejected %d -> %s'
          % (summary['accepted'], summary['rejected'], args.out))
    return 0 if summary['rejected'] == 0 else 1
