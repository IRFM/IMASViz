# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""A plugin written from a prompt, by two agents in the background.

One prompt, two roles, and a human in the middle twice. The
**orchestrator** turns the prompt into a specification -- a name, an
IDS, a menu title, a description, a behaviour -- pauses when the prompt
does not decide a question and resumes with the human's answer, and
pauses again so the human approves or edits the specification. Only
then does the **coder** start, seeing the specification alone, writing
one module in the user's own plugins folder and checking it. Both run
in a worker thread, on their own ``LLMClient``: the coder on the
endpoint and model of ``QVizPreferences.AgentLLM*``, the orchestrator
on the same endpoint and key with ``AgentOrchestratorLLMModel`` (the
coder's model when that line is empty); only the one thing a worker may
not do -- rebuilding the catalogs that import the new module -- goes
through the ``GuiDispatcher``, on the GUI thread that owns them.

What the coder may write is the whole point of the shape, and it is
asked at the disk boundary, not in the prompt: a name that
``pluginNameFor`` refuses, a folder that already holds a plugin, a
source that does not parse, a class that is not the module's name, a
``SCOPE`` that is not the single IDS of the specification, or an
``ACTIONS`` that is empty -- each is a refusal with the reason in words,
and the file that was there before is the file that stays. The
orchestrator may not decide an IDS the prompt did not name: a gap it
cannot fill from the context is a refusal, and the job stops with the
question for the human instead of guessing one.

Version one is one thing: a *new* plugin, one module, ``SCOPE = IDS``.
Modifying a plugin that exists is a second chantier, reusing this one.
"""

import ast
import importlib
import json
import os
import threading

from PySide6.QtCore import QObject, Signal

from imasviz.VizPlugins.QVizPluginSource import (builtinSources,
                                                 compileCheck,
                                                 pluginNameFor,
                                                 readSource,
                                                 userPluginsFolder,
                                                 writeSource)
from imasviz.VizPlugins.create_plugin import INIT_TEMPLATE, PLUGIN_TEMPLATE

MAX_SPEC_TURNS = 3
MAX_CLARIFY_ROUNDS = 3
MAX_SPEC_REVIEW = 3
MAX_CODER_TURNS = 12
MAX_FIX_TURNS = MAX_CODER_TURNS

ORCHESTRATOR_SYSTEM = """You are the orchestrator of IMASViz plugin creation.
The user gave one prompt asking for a plugin. Your job is to turn it
into a specification and to answer the coder's questions -- nothing else.

A plugin is offered on exactly one IDS root, through one declarative
contract: a class subclassing `VizPlugin`, a `SCOPE` of
`QVizPluginScope(IDS, ids=(<ids>,))`, and an `ACTIONS` tuple of
`QVizPluginAction(key, label, run=...)`. It is written into the user's
own plugins folder, one module, and it draws through the same commands
the tree's own gestures use.

Rules:
- Answer with `propose_spec` when the prompt names (or plainly implies)
  a plugin, an IDS and what it should do. The name is a short phrase;
  the IDS is one name, for example `equilibrium` or `magnetics`.
- Never invent an IDS, a path, or a behaviour the prompt does not
  support. If the prompt cannot be turned into a specification, answer
  with `refuse` and name the question the human must answer. The job
  pauses and resumes with the human's answer; do not guess while
  waiting.
- The human approves or edits the specification before the coder
  starts, so propose the best specification the prompt supports
  rather than holding back fields you are unsure about.
- When the coder asks a question, answer only from the specification
  and this contract. If the specification does not decide it, say
  "I cannot decide: ..." and name what is missing.
"""

CODER_SYSTEM = """You are the coder of IMASViz plugins. You receive one
specification from the orchestrator and write exactly one Python module
for it, in the user's own plugins folder.

The contract is declarative and it is the only shape that is accepted:
a class subclassing `VizPlugin`, named exactly as the module file,
with `SCOPE = QVizPluginScope(IDS, ids=(<the IDS of the specification>,))`
and a non-empty `ACTIONS` tuple. Start the file with the CeCILL-C
license header (the template shows it). Draw through the same commands
the tree's own gestures use -- `QVizPlotOneNode` for a figure -- and
log through `logging.getLogger(context.view.uri)`, never `print`.

Tools: `read_template` for the shape, `read_shipped_plugin` to read a
shipped plugin, `ask_orchestrator` when the specification does not
decide a question, `write_plugin` to write, `check_plugin` to verify
the write (syntax and import), and `finish` only after `check_plugin`
answers ok. A refusal from a tool names what to fix; fix it and try
again. Do not write anything but the one module of the specification.
"""


def _tool(name, description, parameters):
    """One OpenAI-format tool schema."""
    return {
        'type': 'function',
        'function': {
            'name': name,
            'description': description,
            'parameters': parameters,
        },
    }


def _string(name, description):
    return {'type': 'string', 'description': description}


ORCHESTRATOR_TOOLS = [
    _tool('propose_spec',
          'Propose the specification the coder will write. Use it only '
          'when the prompt supports every field.',
          {'type': 'object',
           'properties': {
               'name': _string('name', 'A short phrase, for example '
                                     '"flux loop summary".'),
               'ids': _string('ids', 'The one IDS root the plugin answers.'),
               'menu_title': _string('menu_title',
                                     'What the menu line says.'),
               'description': _string('description',
                                      'One sentence: what the plugin is '
                                      'for.'),
               'behaviour': _string('behaviour',
                                    'What the action draws or does.'),
           },
           'required': ['name', 'ids', 'menu_title', 'description',
                        'behaviour']}),
    _tool('refuse',
          'Ask the human the question that cannot be decided from the '
          'prompt, and wait for the answer; the job resumes with it. '
          'Use it when the prompt cannot be turned into a '
          'specification.',
          {'type': 'object',
           'properties': {'question': _string('question',
                                              'The question for the human.')},
           'required': ['question']}),
]

CODER_TOOLS = [
    _tool('read_template',
          'Read the working template and the contract a plugin must '
          'honour.',
          {'type': 'object', 'properties': {}}),
    _tool('read_shipped_plugin',
          'Read the source of a plugin IMASViz ships, read-only.',
          {'type': 'object',
           'properties': {'name': _string('name', 'The shipped plugin '
                                                  'name.')},
           'required': ['name']}),
    _tool('ask_orchestrator',
          'Ask the orchestrator a question the specification does not '
          'decide.',
          {'type': 'object',
           'properties': {'question': _string('question',
                                              'The question to answer.')},
           'required': ['question']}),
    _tool('write_plugin',
          'Write the one module of the specification, after checking it. '
          'Refused when the name, the IDS, the shape or the syntax is '
          'wrong, or when a plugin of that name exists.',
          {'type': 'object',
           'properties': {
               'name': _string('name', 'The plugin name from the '
                                       'specification.'),
               'ids': _string('ids', 'The IDS from the specification.'),
               'menu_title': _string('menu_title',
                                     'The menu line from the specification.'),
               'description': _string('description',
                                      'The description from the '
                                      'specification.'),
               'source': _string('source',
                                 'The whole Python module, license header '
                                 'included.'),
           },
           'required': ['name', 'ids', 'menu_title', 'description',
                        'source']}),
    _tool('check_plugin',
          'Verify the written module: it parses and it imports and '
          'builds as a plugin of this session. Refused until a write '
          'has landed.',
          {'type': 'object', 'properties': {}}),
    _tool('finish',
          'Declare the plugin done, with a short summary. Only after '
          '`check_plugin` has answered ok.',
          {'type': 'object',
           'properties': {'summary': _string('summary',
                                             'What was written, in one or '
                                             'two sentences.')},
           'required': ['summary']}),
]


class OrchestratorRefusal(ValueError):
    """The specification cannot be decided from the prompt."""


class PluginCodingJob(QObject):
    """One prompt, from specification to a loaded plugin.

    ``llm`` is the coder's ``LLMClient`` (or a stand-in in tests) and
    ``orchestrator_llm`` the orchestrator's; when the second is not
    given, the coder's client serves both roles, which is what a test
    with one scripted client asks for. ``dispatcher``, ``watcherOf``
    and ``apiOf`` are the GUI-thread bridge: when they are given, the
    import check goes through the watcher and the catalogs of the
    session; without them, the check imports the module directly,
    which is what a test with a private ``HOME`` asks for.

    Two pauses are the human's: ``clarify`` (a question, answered with
    ``submitAnswer``) and ``specReview`` (a specification, answered
    with ``submitSpec``). A listener -- the tracking window in the
    application, a slot in a test -- answers from its own thread; the
    worker thread waits on an event, never on a widget.
    """

    line = Signal(str)
    finished = Signal(object)
    clarify = Signal(str)
    specReview = Signal(object)

    def __init__(self, llm, orchestrator_llm=None, dispatcher=None,
                 watcherOf=None, apiOf=None, max_turns=MAX_CODER_TURNS):
        super().__init__()
        self.llm = llm
        self.orchestrator_llm = orchestrator_llm or llm
        self.dispatcher = dispatcher
        self._watcherOf = watcherOf
        self._apiOf = apiOf
        self.max_turns = max_turns
        self._stop_requested = False
        self._spec = None
        self._written = None
        self._checked_ok = False
        self._answerEvent = threading.Event()
        self._specEvent = threading.Event()
        self._humanValue = None

    def stop(self):
        """Request the job to stop at the next turn boundary.

        A pause for the human is a turn boundary too: the wait polls
        the flag, so stopping while a question or a review is on
        screen ends the job without an answer.
        """
        self._stop_requested = True

    def submitAnswer(self, text):
        """Answer the question ``clarify`` just asked."""
        self._humanValue = text
        self._answerEvent.set()

    def submitSpec(self, spec):
        """Approve (or edit) the specification ``specReview`` just showed."""
        self._humanValue = spec
        self._specEvent.set()

    def _waitForHuman(self, event):
        """Wait for the human's answer, or stop first."""
        while not event.wait(0.1):
            if self._stop_requested:
                raise ValueError('stopped by the user')
        event.clear()
        return self._humanValue

    # -- the job -----------------------------------------------------------

    def run(self, prompt):
        """Run the whole task: specification, then code, then the check.

        Returns the result dict (``ok``, ``source``, ``summary``) or
        raises the named refusal that stopped it; either way
        ``finished`` is emitted once, with the same answer.
        """
        try:
            spec = self._orchestrate(prompt)
            result = self._code(spec)
        except Exception as error:
            self._say('REFUSAL: %s' % error)
            self.finished.emit({'ok': False, 'error': str(error)})
            raise
        self.finished.emit(result)
        return result

    def _say(self, text):
        self.line.emit(text)

    def _chat(self, messages, tools=None, orchestrator=False):
        client = self.orchestrator_llm if orchestrator else self.llm
        return client.chat(messages, tools=tools)

    # -- the orchestrator ----------------------------------------------------

    def _orchestrate(self, prompt):
        messages = [
            {'role': 'system', 'content': ORCHESTRATOR_SYSTEM},
            {'role': 'user', 'content': prompt},
        ]
        last_error = 'the orchestrator did not answer with a tool'
        corrections = 0
        clarify_rounds = 0
        while corrections <= MAX_SPEC_TURNS and \
                clarify_rounds <= MAX_CLARIFY_ROUNDS:
            if self._stop_requested:
                raise ValueError('stopped by the user')
            response = self._chat(messages, tools=ORCHESTRATOR_TOOLS,
                                  orchestrator=True)
            if response.content:
                self._say('Orchestrator: %s' % response.content)
            if not response.tool_calls:
                corrections += 1
                messages.append({'role': 'assistant',
                                 'content': response.content or None})
                messages.append({'role': 'user', 'content':
                                 'Answer with `propose_spec` or `refuse`.'})
                continue
            call = response.tool_calls[0]
            messages.append({'role': 'assistant',
                             'content': response.content or None,
                             'tool_calls': [
                                 {'id': 'call_0', 'type': 'function',
                                  'function': {
                                      'name': call['name'],
                                      'arguments': json.dumps(
                                          call.get('args') or {})}}]})
            kind, payload = self._orchestratorTool(call)
            if kind == 'spec':
                self._spec = self._reviewSpec(payload)
                return self._spec
            if kind == 'clarify':
                clarify_rounds += 1
                if clarify_rounds > MAX_CLARIFY_ROUNDS:
                    raise OrchestratorRefusal(
                        'the orchestrator asked %d questions and the '
                        'prompt is still undecided: %s'
                        % (MAX_CLARIFY_ROUNDS, payload))
                answer = self._askHuman(payload)
                messages.append({'role': 'tool', 'tool_call_id': 'call_0',
                                 'content': 'The human answers: %s' % answer})
                continue
            corrections += 1
            last_error = payload
            messages.append({'role': 'tool', 'tool_call_id': 'call_0',
                             'content': 'REFUSAL: %s' % payload})
        raise OrchestratorRefusal(
            'the orchestrator did not produce a specification: %s'
            % last_error)

    def _orchestratorTool(self, call):
        """One orchestrator call, by kind.

        ``('spec', spec)`` for a valid ``propose_spec``; ``('clarify',
        question)`` for ``refuse`` -- a pause for the human, not an
        end; ``(None, reason)`` for a malformed call, answered as a
        tool result: the orchestrator is the one who can fix it.
        """
        name, args = call['name'], call.get('args') or {}
        if name == 'refuse':
            return 'clarify', (args.get('question') or
                               'the prompt cannot be turned into a '
                               'plugin specification')
        if name != 'propose_spec':
            return None, 'the orchestrator was offered no tool %r' % name
        try:
            spec = _validateSpec(args)
        except ValueError as error:
            return None, str(error)
        self._say('Orchestrator: %s on %s' % (spec['className'],
                                              spec['ids']))
        return 'spec', spec

    def _askHuman(self, question):
        """One question for the human, answered from the tracking window."""
        self._say('Orchestrator asks: %s' % question)
        self._answerEvent.clear()
        self.clarify.emit(question)
        answer = (self._waitForHuman(self._answerEvent) or '').strip()
        if not answer:
            raise ValueError('the human answered nothing to %r' % question)
        self._say('Human: %s' % answer)
        return answer

    def _reviewSpec(self, spec):
        """The human approves or edits the specification before coding."""
        for _round in range(MAX_SPEC_REVIEW):
            if self._stop_requested:
                raise ValueError('stopped by the user')
            self._say('Review the specification: %s on %s'
                      % (spec['className'], spec['ids']))
            self._specEvent.clear()
            self.specReview.emit(dict(spec))
            submitted = self._waitForHuman(self._specEvent)
            try:
                return _normalizeReviewedSpec(submitted)
            except ValueError as error:
                self._say('REFUSAL: %s' % error)
                echo = dict(spec)
                echo.update({key: value for key, value in
                             (submitted or {}).items() if value})
                spec = echo
        raise OrchestratorRefusal(
            'the specification was not approved after %d rounds'
            % MAX_SPEC_REVIEW)

    def _askOrchestrator(self, question):
        """One question from the coder, answered from the specification."""
        messages = [
            {'role': 'system', 'content': ORCHESTRATOR_SYSTEM},
            {'role': 'user', 'content': json.dumps(self._spec)},
            {'role': 'user', 'content': question},
        ]
        response = self._chat(messages, orchestrator=True)
        answer = (response.content or '').strip()
        if not answer:
            raise ValueError('the orchestrator answered nothing to %r'
                             % question)
        self._say('Orchestrator: %s' % answer)
        return answer

    # -- the coder -----------------------------------------------------------

    def _code(self, spec):
        # The specification alone: the prompt was the orchestrator's
        # input, and the human approved this specification -- the
        # coder follows it, not the words that produced it.
        messages = [
            {'role': 'system', 'content': CODER_SYSTEM},
            {'role': 'user',
             'content': 'Specification:\n%s' % json.dumps(spec, indent=2)},
        ]
        for turn in range(self.max_turns):
            if self._stop_requested:
                raise ValueError('stopped by the user')
            response = self._chat(messages, tools=CODER_TOOLS)
            if response.content:
                self._say('Coder: %s' % response.content)
            if not response.tool_calls:
                messages.append({'role': 'assistant',
                                 'content': response.content or None})
                messages.append({'role': 'user', 'content':
                                 'Use a tool: write the plugin, or ask the '
                                 'orchestrator. Finish only after '
                                 '`check_plugin` answers ok.'})
                continue
            messages.append({'role': 'assistant',
                             'content': response.content or None,
                             'tool_calls': [
                                 {'id': 'call_%d' % i, 'type': 'function',
                                  'function': {
                                      'name': tc['name'],
                                      'arguments': json.dumps(tc['args'])}}
                                 for i, tc in
                                 enumerate(response.tool_calls)]})
            for i, call in enumerate(response.tool_calls):
                self._say('Coder -> %s(%s)'
                          % (call['name'], json.dumps(call['args'])[:120]))
                try:
                    answer = self._coderTool(call['name'],
                                             call.get('args') or {})
                except ValueError as error:
                    answer = 'REFUSAL: %s' % error
                except Exception as error:  # a tool must never kill the job
                    answer = 'REFUSAL: %s: %s' % (type(error).__name__,
                                                  error)
                self._say('  %s' % answer[:200])
                messages.append({'role': 'tool',
                                 'tool_call_id': 'call_%d' % i,
                                 'content': answer})
                if call['name'] == 'finish' and answer.startswith('ok:'):
                    return {'ok': True, 'source': self._written,
                            'spec': spec,
                            'summary': answer[3:].strip()}
        raise ValueError('the coder did not finish after %d turns'
                         % self.max_turns)

    def _coderTool(self, name, args):
        """One coder call, by name. A refusal is a `ValueError`."""
        if name == 'read_template':
            return _templateAnswer()
        if name == 'read_shipped_plugin':
            return _readShippedPlugin(args.get('name'))
        if name == 'ask_orchestrator':
            return self._askOrchestrator(args.get('question') or '')
        if name == 'write_plugin':
            return self._writePlugin(args)
        if name == 'check_plugin':
            return self._checkPlugin()
        if name == 'finish':
            if not self._checked_ok or self._written is None:
                raise ValueError('`check_plugin` has not answered ok yet: '
                                 'write the plugin and check it first')
            return 'ok: %s' % (args.get('summary') or '')
        raise ValueError('the coder was offered no tool %r' % name)

    # -- writing ---------------------------------------------------------------

    def _writePlugin(self, args):
        spec = self._spec or {}
        source = writeGeneratedPlugin(
            args.get('name'), args.get('ids'), args.get('menu_title'),
            args.get('description'), args.get('source'),
            expected_ids=spec.get('ids'))
        self._written = source
        self._checked_ok = False
        return 'written: %s' % source.fileName

    def _checkPlugin(self):
        if self._written is None:
            raise ValueError('no plugin has been written yet')
        compileCheck(readSource(self._written), self._written.fileName)
        problem = self._importProblem()
        if problem:
            raise ValueError(problem)
        self._checked_ok = True
        return 'ok: %s imports and builds' % self._written.name

    def _importProblem(self):
        """None when the written module imports and builds, else the reason."""
        if self.dispatcher is not None:
            return self.dispatcher.call(self._importProblemOnGuiThread)
        return _importProblemLocally(self._written)

    def _importProblemOnGuiThread(self):
        """The import check, where the catalogs live.

        Reloading the watcher puts the catalogs back to what the disk
        holds now; the application's catalog then names the refusal it
        recorded for this plugin, if any. Building the catalog here --
        on the GUI thread -- is what makes the check one the session
        itself believes.
        """
        from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizPluginMenu \
            import QVizPluginMenu
        from imasviz.VizPlugins.QVizPluginCatalog import reloadEverywhere

        api = self._apiOf() if callable(self._apiOf) else self._apiOf
        if api is None:
            return _importProblemLocally(self._written)
        watcher = self._watcherOf() if callable(self._watcherOf) \
            else self._watcherOf
        if watcher is not None:
            watcher.reload()
        else:
            reloadEverywhere(api)
        catalog = QVizPluginMenu.appCatalogOf(api)
        return catalog.refused.get(self._written.name)


def _validateSpec(args):
    """The specification the orchestrator proposed, checked before use."""
    ids = (args.get('ids') or '').strip()
    if not ids:
        raise ValueError('the specification names no IDS')
    spec = {
        'className': pluginNameFor(args.get('name')),
        'ids': ids,
        'menuTitle': (args.get('menu_title') or '').strip()
        or '%s...' % pluginNameFor(args.get('name')),
        'description': (args.get('description') or '').strip()
        or 'A plugin of my own.',
        'behaviour': (args.get('behaviour') or '').strip(),
    }
    return spec


def _normalizeReviewedSpec(submitted):
    """The specification the human submitted, checked before use.

    The review shows the specification in its own shape (``className``,
    ``menuTitle``); the submitted fields are re-derived through the
    same naming rule as the orchestrator's, so a hand-typed phrase
    becomes a class name the way a proposed one did.
    """
    submitted = submitted or {}
    name = (submitted.get('className') or submitted.get('name') or '').strip()
    if not name:
        raise ValueError('the specification names no plugin')
    ids = (submitted.get('ids') or '').strip()
    if not ids:
        raise ValueError('the specification names no IDS')
    return {
        'className': pluginNameFor(name),
        'ids': ids,
        'menuTitle': (submitted.get('menuTitle')
                      or submitted.get('menu_title') or '').strip()
        or '%s...' % pluginNameFor(name),
        'description': (submitted.get('description') or '').strip()
        or 'A plugin of my own.',
        'behaviour': (submitted.get('behaviour') or '').strip(),
    }


def _templateAnswer():
    return ('Template (replace the placeholders; keep the license header '
            'and the contract):\n%s\n\n__init__.py:\n%s'
            % (PLUGIN_TEMPLATE, INIT_TEMPLATE))


def _readShippedPlugin(name):
    if not name:
        raise ValueError('a shipped plugin name is needed')
    for source in builtinSources():
        if source.name == name:
            text = readSource(source)
            if text is None:
                raise ValueError('%s has no source to read' % name)
            return text
    raise ValueError('%r is not a plugin IMASViz ships; the shipped names '
                     'are %s' % (name, ', '.join(
                         source.name for source in builtinSources())))


def writeGeneratedPlugin(name, ids, menu_title, description, source,
                         expected_ids=None, folder=None):
    """Write one generated module into the user's plugins folder.

    The guards are the ones the manual creator answers with, asked on
    the text the coder produced: one name, one IDS, one class, one
    ``SCOPE``, one non-empty ``ACTIONS``, a license header, and a source
    that parses. Nothing is written when a guard refuses.
    """
    className = pluginNameFor(name)
    ids = (ids or '').strip()
    if not ids:
        raise ValueError('a plugin needs the name of the IDS it is for, '
                         'for example "equilibrium"')
    if expected_ids and ids != expected_ids:
        raise ValueError('the IDS %r is not the IDS of the specification '
                         '(%r)' % (ids, expected_ids))
    if 'CeCILL' not in (source or '')[:400]:
        raise ValueError('the source does not start with the CeCILL-C '
                         'license header')
    _validateGeneratedSource(source, className, ids)

    folder = userPluginsFolder() if folder is None else folder
    directory = os.path.join(folder, 'viz_' + className.lower())
    if os.path.exists(directory):
        raise ValueError('%s already holds a plugin called %s'
                         % (folder, className))
    initSource = INIT_TEMPLATE.format(className=className)
    compileCheck(initSource, os.path.join(directory, '__init__.py'))
    modulePath = os.path.join(directory, className + '.py')
    target = None
    try:
        os.makedirs(directory)
        with open(os.path.join(directory, '__init__.py'), 'w',
                  encoding='utf-8') as handle:
            handle.write(initSource)
        from imasviz.VizPlugins.QVizPluginSource import QVizPluginSource, USER
        target = QVizPluginSource(className,
                                  os.path.basename(directory) + '.'
                                  + className, USER, folder=directory,
                                  fileName=modulePath)
        writeSource(target, source)
    except OSError as error:
        raise ValueError('%s could not be written: %s: %s'
                         % (directory, type(error).__name__, error))
    return target


def _validateGeneratedSource(source, className, ids):
    """The shape v1 accepts, read off the text the coder produced."""
    compileCheck(source, '<generated plugin>')
    tree = ast.parse(source, filename='<generated plugin>')
    cls = next((node for node in tree.body
                if isinstance(node, ast.ClassDef) and node.name == className),
               None)
    if cls is None:
        raise ValueError('the module declares no class %s: the class name '
                         'is the module name' % className)
    # The template sets its constants on the class body and its SCOPE and
    # ACTIONS in `__init__` (`self.SCOPE = ...`), so both are read wherever
    # they stand, not only at module level.
    constants = {}
    for node in cls.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name) \
                and isinstance(node.value, ast.Constant) \
                and isinstance(node.value.value, str):
            constants[node.targets[0].id] = node.value.value

    def _targetName(target):
        if isinstance(target, ast.Name):
            return target.id
        if isinstance(target, ast.Attribute) \
                and isinstance(target.value, ast.Name) \
                and target.value.id == 'self':
            return target.attr
        return None

    scope = None
    actions = None
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        name = _targetName(node.targets[0])
        if name == 'SCOPE' and scope is None:
            scope = node.value
        elif name == 'ACTIONS' and actions is None:
            actions = node.value
    if scope is None:
        raise ValueError('the module declares no SCOPE')
    if isinstance(scope, (ast.Tuple, ast.List)):
        raise ValueError('version one writes one IDS scope only, not a '
                         'tuple of scopes')
    if not isinstance(scope, ast.Call) or not isinstance(scope.func, ast.Name) \
            or scope.func.id != 'QVizPluginScope' or not scope.args \
            or not isinstance(scope.args[0], ast.Name) \
            or scope.args[0].id not in ('IDS', '_IDS'):
        raise ValueError('SCOPE must be QVizPluginScope(IDS, ids=(...))')
    ids_keyword = next((kw for kw in scope.keywords if kw.arg == 'ids'),
                       None)
    if ids_keyword is None or not isinstance(
            ids_keyword.value, (ast.Tuple, ast.List)):
        raise ValueError('SCOPE must name its IDS with ids=(...)')
    named = []
    for elt in ids_keyword.value.elts:
        if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
            named.append(elt.value)
        elif isinstance(elt, ast.Attribute) \
                and isinstance(elt.value, ast.Name) \
                and elt.value.id == 'self' and elt.attr in constants:
            named.append(constants[elt.attr])
        else:
            raise ValueError('SCOPE names an IDS that is not a string or a '
                             'class constant')
    if named != [ids]:
        raise ValueError('SCOPE names %r, not the IDS of the specification '
                         '(%r)' % (named, ids))
    if not isinstance(actions, (ast.Tuple, ast.List)) or not actions.elts:
        raise ValueError('ACTIONS must be a non-empty tuple of actions')


def _importProblemLocally(source):
    """Import and build one user plugin, off the GUI thread.

    The fallback for a job built without a dispatcher -- a test with a
    private ``HOME``. In the application the check goes through the
    watcher and the catalogs, on the GUI thread.
    """
    from imasviz.VizPlugins.QVizPluginSource import (attachUserPackage,
                                                     forgetUserModules)
    forgetUserModules()
    attachUserPackage()
    try:
        module = importlib.import_module(source.importName)
        plugin = getattr(module, source.name)()
    except Exception as error:
        return '%s does not import or build: %s: %s' % (
            source.name, type(error).__name__, error)
    if not getattr(plugin, 'ACTIONS', None):
        return '%s builds but offers no action' % source.name
    return None
