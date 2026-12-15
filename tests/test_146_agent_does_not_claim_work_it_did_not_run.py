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
"""The agent does not claim work on a figure that did not run this request.

The field shape the existing guards do not cross-check: the figure
**stands** (Plot1 is open, the fabricated-artifact guard therefore
passes it), yet the answer says a change landed on it that no call of
this request performed -- "j'ai ajouté la courbe de température sur
Plot1" with no ``plot_one`` called, or "la courbe est multipliée par 3"
after the ``transform_curve`` whose ``operation`` is ``scale``
the loop ran was **refused** (empty curve,
values crossing zero, whatever the named reason is). The loop then
hands the turn back to the user, the user answers "la courbe n'est pas
là", and the model apologizes -- the claim and the apology in two
turns instead of one honest answer.

The ground a claim stands on is a call of **this request**: a write to
the figure (a draw into it, a curve transform, an axis move) or a read
back of it (``curve_stats``, ``export_curve``) -- the state of a figure
is what those answer, not what was said. A negation or a refusal word
near the claim ("refusée", "n'a pas été ajouté", "impossible") is the
honest report the guard must let stand, on whatever key; a description
("Plot1 montre la pression") is not an assertion of work, and it stays
out of this guard's reach the way it is out of the fabricated one's
until a content word says otherwise.

Same shape as the rest of ``ask``: refused by name, re-anchored once to
do the work or read it, refused again on a second ungrounded claim.

The marker family and the window moves were the shapes this guard
refused by mistake: a phase cut (``find_plasma_phases``) or an event
detection (``detect_events``) asked with a ``figure_key`` lays its
marks on a figure that stands, ``clear_event_marks`` takes them off,
``windowed_coupling`` draws its curves on a figure a ``figure_key``
names, and ``set_image_window`` / ``set_slice_index`` move the window
of pictures or the slider of a band -- work on the figure -- yet none
of them was in the table the loop asks when it grounds a claim, so the
honest "j'ai tracé les marqueurs de phase sur Plot1" after a
successful cut was refused twice. They are in the table now, and the
claims they ground stand.

The other half of the same field run -- three identical Table Plot
Views from three identical ``plot(mode="table")`` calls -- is the
repeat guard: a work call this request already ran with the same
arguments is refused **before it dispatches**, naming the gesture, the
windows the first call drew, and ``read_figure(action="stats")`` as
the way back to the answer. The record is grounded on the success, the
way every deliverable here is: a refused call drew nothing, and
repeating it is not a repeat of work that never happened. A read is
not work and never enters the record; different arguments are
different work and run.
"""

import pytest

from imasviz.VizAgent.agent import (
    AgentLoop, _groundedFigureKeys, unperformedWorkOn)
from imasviz.VizAgent.jobs import JobRegistry
from imasviz.VizAgent.llm_client import LLMResponse

from test_110_agent_loop import FakeDispatcher


class Core:
    """A stand-in core that owns its figure registry, answering exactly
    what the loop reads to ground a claim of work: the open figure keys
    (``list_windows``), the key a draw or a mutation worked on (the
    ``figure`` / ``window`` field of the answer), and the state a read
    reports (``curve_stats``). A tool that cannot run is refused by
    name, the way the real core does. The job registry is the real one:
    the loop opens a job for every gesture of ``_LONG_GESTURES`` before
    it dispatches, and the stub's long gestures run through it the way
    the real ones do."""

    def __init__(self):
        self._open = set()
        self.calls = []
        self.refuse_scale = False
        self.jobs = JobRegistry()

    def list_windows(self):
        return [{'kind': 'Plot', 'label': k, 'key': k,
                 'visible': True, 'cases': []} for k in sorted(self._open)]

    def run_plugin(self, uri=None, plugin=None, entry=None, **kwargs):
        """One entry of a plugin, drawing a window of its own.

        It answers `drawn` with the windows the entry registered and
        `windows` with the whole screen: the first is what this request
        drew, the second is what stands now. The guard reads the first --
        a claim grounded on every open window would ground anything.
        """
        self.calls.append('run_plugin')
        number = max([int(k[len('EquiSurfaces:'):])
                      for k in self._open
                      if k.startswith('EquiSurfaces:')] or [0]) + 1
        key = 'EquiSurfaces:%d' % number
        self._open.add(key)
        return {'ran': {'plugin': plugin, 'entry': entry},
                'drawn': [key],
                'windows': self.list_windows()}

    def _fresh_key(self):
        number = max([int(k[4:]) for k in self._open
                      if k.startswith('Plot')] or [0]) + 1
        key = 'Plot%d' % number
        self._open.add(key)
        return key

    def plot_one(self, uri=None, path=None, into_figure_key=None, **kwargs):
        self.calls.append('plot_one')
        if into_figure_key:
            if into_figure_key not in self._open:
                raise ValueError(
                    'No window holds the key "%s" any more -- '
                    'list_windows names what is open.' % into_figure_key)
            return {'figure': into_figure_key, 'curves': ['pressure', 'temperature']}
        key = self._fresh_key()
        return {'figure': key, 'curves': [path]}

    def plot_slice(self, uri=None, leaf=None, time=None,
                   into_figure_key=None, **kwargs):
        """One profile at one instant: the answers of the real gesture,
        including `drawn` as the number of points, not a window."""
        self.calls.append('plot_slice')
        if into_figure_key:
            if into_figure_key not in self._open:
                raise ValueError(
                    'No window holds the key "%s" any more -- '
                    'list_windows names what is open.' % into_figure_key)
            key = into_figure_key
        else:
            key = self._fresh_key()
        return {'figure': key, 'kind': 'QVizCurvePlot',
                'drawn': 101, 'time_requested': float(time),
                'time_slice_time': float(time), 'interpolation': 'linear',
                'occurrence': 0}

    def plot_slices(self, uri=None, path=None, times=None,
                    into_figure_key=None, **kwargs):
        """One profile at several instants: the same `drawn`-is-an-int
        shape the real gesture answers, plus the per-instant traces."""
        self.calls.append('plot_slices')
        if into_figure_key:
            if into_figure_key not in self._open:
                raise ValueError(
                    'No window holds the key "%s" any more -- '
                    'list_windows names what is open.' % into_figure_key)
            key = into_figure_key
        else:
            key = self._fresh_key()
        return {'figure': key, 'kind': 'QVizCurvePlot',
                'interpolation': 'linear', 'occurrence': 0,
                'drawn': 101 * len(times),
                'traces': [{'time_requested': float(t),
                            'time_slice_time': float(t),
                            'clamped': False,
                            'slice_index': 0,
                            'drawn': 101,
                            'samples': 101}
                           for t in times]}

    def plot_table(self, uri=None, paths=None, columns=None,
                   plot_axis=None, **kwargs):
        """One panel per path, in a Table Plot View of its own -- the
        field shape the repeat guard refuses: the same call three times
        opened three identical windows. The answer names the figure it
        drew and the panels it holds, the way the real gesture does."""
        self.calls.append('plot_table')
        if not paths:
            raise ValueError(
                'Nothing to plot: no path named a quantity the panels '
                'can draw.')
        number = max([int(k[len('TablePlotView:'):])
                      for k in self._open
                      if k.startswith('TablePlotView:')] or [0]) + 1
        key = 'TablePlotView:%d' % number
        self._open.add(key)
        return {'figure': key, 'panels': len(paths)}

    def scale_curve(self, figure_key, factor, curve=None, **kwargs):
        self.calls.append('scale_curve')
        if figure_key not in self._open:
            raise ValueError(
                'No window holds the key "%s" any more' % figure_key)
        if self.refuse_scale:
            raise ValueError(
                'The 1 curve(s) of "%s" hold no number to multiply, every '
                'one being empty as it stands.' % figure_key)
        return {'window': figure_key, 'factor': float(factor),
                'curves': ['pressure']}

    def curve_stats(self, figure_key, curve=None, **kwargs):
        self.calls.append('curve_stats')
        if figure_key not in self._open:
            raise ValueError(
                'No window holds the key "%s" any more' % figure_key)
        return {'window': figure_key, 'count': 1,
                'curves': [{'name': 'pressure', 'n': 100}]}

    def find_plasma_phases(self, uri=None, signals=None,
                           figure_key=None, signal=None, **kwargs):
        """The phase cut, answering what the real gesture answers on the
        figure it marked: `figure`, the `markers` laid and the signals
        they came from. A `figure_key` the session does not hold is
        refused, the way `_windowForKey` refuses it."""
        self.calls.append('find_plasma_phases')
        answer = {'segments': [], 'plateaus': {}, 'window': [0.0, 1.0]}
        if figure_key is not None:
            if figure_key not in self._open:
                raise ValueError(
                    'No window holds the key "%s" any more' % figure_key)
            answer['figure'] = figure_key
            answer['markers'] = 8
            answer['marker_signals'] = list(signals or [])
        return answer

    def detect_events(self, uri=None, path=None, kind=None,
                      figure_key=None, **kwargs):
        """The detection, answering `figure` and the `markers` laid when
        a figure is named -- the shape the real gesture answers."""
        self.calls.append('detect_events')
        answer = {'kind': kind, 'count': 3,
                  'period': {'period_mean': 0.01}}
        if figure_key is not None:
            if figure_key not in self._open:
                raise ValueError(
                    'No window holds the key "%s" any more' % figure_key)
            answer['figure'] = figure_key
            answer['markers'] = 3
        return answer

    def clear_event_marks(self, figure_key=None, signal=None, **kwargs):
        """The take-off, answering the figure and the number of marks it
        took off -- safe when the figure holds none, the way it is."""
        self.calls.append('clear_event_marks')
        if figure_key not in self._open:
            raise ValueError(
                'No window holds the key "%s" any more' % figure_key)
        return {'figure': figure_key, 'cleared': 4}

    def windowed_coupling(self, uri=None, path=None, path_b=None,
                          method='rolling', figure_key=None, **kwargs):
        """The coupling, answering `figure` when a window is named -- the
        curve figure for rolling/lag, the picture window for coherence --
        the way the real gesture answers. A `figure_key` the session does
        not hold is refused, the way `_windowForKey` refuses it."""
        self.calls.append('windowed_coupling')
        answer = {'method': method, 'valid_fraction': 0.9}
        if figure_key is not None:
            if figure_key not in self._open:
                raise ValueError(
                    'No window holds the key "%s" any more' % figure_key)
            answer['figure'] = figure_key
        return answer

    def set_image_window(self, figure_key=None, start=None, count=None,
                         **kwargs):
        """The window move, answering the state the window holds after
        the call -- the `window` key the transforms answer. An ask that
        names neither bound is refused, the way the real gesture is."""
        self.calls.append('set_image_window')
        if figure_key not in self._open:
            raise ValueError(
                'No window holds the key "%s" any more' % figure_key)
        if start is None and count is None:
            raise ValueError(
                'A window moved, or resized: `start` is where it sits on '
                'the axis it reads across, `count` how many pictures it '
                'holds.')
        return {'window': figure_key, 'start': start, 'count': count}

    def set_slice_index(self, figure_key=None, axis=None, index=None,
                        **kwargs):
        """The slider move, answering the state the band holds after the
        call -- the `window` key the transforms answer."""
        self.calls.append('set_slice_index')
        if figure_key not in self._open:
            raise ValueError(
                'No window holds the key "%s" any more' % figure_key)
        return {'window': figure_key, 'axis': axis, 'index': index}


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    """The loop here never reads a preference (``tools_mode`` is pinned
    on every agent), but a file left behind by an unpinned test would
    reach the user's real folder -- the pattern ``test_143`` keeps."""
    monkeypatch.setenv('HOME', str(tmp_path))


def runTurn(core, responses, prompt, max_turns=12):
    """One scripted ask on a ``hide``-shape loop, with the transcript
    and the finish of the loop captured. The stand-in LLM pops its
    responses in order and ignores the re-anchors the loop hands it --
    the way a model that re-answers in the same shape shows up here;
    the tests that end accepted hand it an honest answer instead."""
    class ScriptedLLM:
        def __init__(self, queue):
            self.responses = list(queue)

        def chat(self, messages, tools=None, **kwargs):
            if not self.responses:
                raise AssertionError('ScriptedLLM: no more scripted responses')
            return self.responses.pop(0)

    agent = AgentLoop(core=core, llm=ScriptedLLM(responses),
                      dispatcher=FakeDispatcher(), main_window=None, api=None)
    agent.tools_mode = 'hide'
    lines = []
    agent.transcriptLine.connect(lines.append)
    errors = []
    agent.askFinished.connect(errors.append)
    agent.ask(prompt, max_turns=max_turns)
    return {'lines': lines, 'finished': errors, 'core': core}


# ------------------------------------------------------------ the loop

def test_an_add_claimed_on_a_held_figure_without_a_call_is_refused(qapp):
    """Plot1 stands, the answer says a curve was added into it, and no
    call ran: the claim is refused by name, naming the figure, and a
    second claim of the same shape is the final refusal -- the user
    never reads the add as a fact. The model never called a tool on the
    way, which is what the claim stands on nothing."""
    core = Core()
    core._open = {'Plot1'}
    claim = 'J\'ai ajouté la courbe de température sur Plot1.'
    out = runTurn(core, [
        LLMResponse(content=claim, tool_calls=None, finish_reason='stop'),
        LLMResponse(content=claim, tool_calls=None, finish_reason='stop'),
    ], 'ajoute la température sur Plot1')
    assert out['finished'][0] is not None
    assert 'Plot1' in out['finished'][0], 'the refusal must name the figure'
    assert 'REFUSAL' in ' '.join(out['lines'])
    assert core.calls == [], 'the claim must not have earned a call'


def test_a_real_add_on_a_held_figure_stands(qapp):
    """The work ran: a drawing into Plot1 succeeded, and the answer
    says exactly that. The claim stands on the call that did it -- the
    guard must not refuse a true statement, or it would refuse every
    good answer. The call is spelled as it is offered (``plot`` with its
    "single" mode); what the stand-in records is the gesture that ran."""
    core = Core()
    core._open = {'Plot1'}
    out = runTurn(core, [
        LLMResponse(tool_calls=[{
            'name': 'plot',
            'args': {'mode': 'single', 'uri': 'imas:hdf5',
                     'path': 'core.temperature',
                     'into_figure_key': 'Plot1'}}],
            content=''),
        LLMResponse(content='J\'ai ajouté la courbe de température sur '
                            'Plot1.',
                    tool_calls=None, finish_reason='stop'),
    ], 'ajoute la température sur Plot1')
    assert out['finished'] == [None]
    assert 'REFUSAL' not in ' '.join(out['lines'])
    assert core.calls == ['plot_one']


def test_a_refused_transform_claimed_done_is_reanchored_then_reported(qapp):
    """The ``transform_curve(operation="scale")`` this request ran was
    **refused**, and the
    first answer says the transform is on. The claim is refused by
    name; the honest report of the refusal -- the reason the call
    answered -- then stands. The apology is not two turns after the
    claim, it is the claim's own refusal."""
    core = Core()
    core._open = {'Plot1'}
    core.refuse_scale = True
    out = runTurn(core, [
        LLMResponse(tool_calls=[
            {'name': 'transform_curve',
             'args': {'figure_key': 'Plot1', 'operation': 'scale',
                      'factor': 3}}],
            content=''),
        LLMResponse(content='La courbe de Plot1 est maintenant '
                            'multipliée par 3.',
                    tool_calls=None, finish_reason='stop'),
        LLMResponse(content='La multiplication a été refusée: la courbe '
                            'de Plot1 ne tient aucune valeur -- '
                            'désolé pour la confusion.',
                    tool_calls=None, finish_reason='stop'),
    ], 'multiplie la courbe de Plot1 par 3')
    assert out['finished'] == [None]
    # The call's own refusal line ("← transform_curve: REFUSAL — …") stands in
    # the transcript whatever -- it is the answer the tools gave -- what
    # is counted here is the guard's line, the one that led the model back
    # from claiming the transform.
    refusals = [line for line in out['lines']
                if line.startswith('REFUSAL')]
    assert len(refusals) == 1, 'one re-anchor, not a fight'
    assert 'Plot1' in refusals[0], 'the refusal must name the figure'


def test_a_real_transform_stands(qapp):
    """The transform ran and the answer says it, in the shape the core
    answered (the same window, the same factor). Grounded this request
    -- no REFUSAL."""
    core = Core()
    core._open = {'Plot1'}
    out = runTurn(core, [
        LLMResponse(tool_calls=[
            {'name': 'transform_curve',
             'args': {'figure_key': 'Plot1', 'operation': 'scale',
                      'factor': 3}}],
            content=''),
        LLMResponse(content='J\'ai multiplié la courbe de Plot1 par 3.',
                    tool_calls=None, finish_reason='stop'),
    ], 'multiplie la courbe de Plot1 par 3')
    assert out['finished'] == [None]
    assert 'REFUSAL' not in ' '.join(out['lines'])
    assert core.calls == ['scale_curve']


def test_a_state_claim_verified_by_a_read_stands(qapp):
    """Work of an earlier request (the curve is genuinely on Plot1),
    restated after a read back this request: the turn asked
    ``read_figure(action="stats")`` and Plot1 answered, so the state
    claim stands on the read. That is the shape of the honest "elle est
    toujours là", with the evidence in the transcript. The read reaches
    the core through the member it means, the way every merged group
    does."""
    core = Core()
    core._open = {'Plot1'}
    out = runTurn(core, [
        LLMResponse(tool_calls=[
            {'name': 'read_figure',
             'args': {'figure_key': 'Plot1', 'action': 'stats'}}],
            content=''),
        LLMResponse(content='Plot1 est là: la pression y est tracée, '
                            '100 points.',
                    tool_calls=None, finish_reason='stop'),
    ], 'la pression est toujours sur Plot1 ?')
    assert out['finished'] == [None]
    assert 'REFUSAL' not in ' '.join(out['lines'])
    assert core.calls == ['curve_stats']


def test_a_report_of_a_refusal_with_no_work_word_stands(qapp):
    """The honest shape with no call at all: the user asked for a log
    axis, the answer reports why it cannot stand ("les valeurs
    croisent zéro") instead of claiming it. A refusal word near the
    claim is what lets it through -- the guard must not refuse the
    model's own honest report."""
    core = Core()
    core._open = {'Plot1'}
    out = runTurn(core, [
        LLMResponse(content='La mise en log de Plot1 a été refusée: des '
                            'valeurs croisent zéro, ce que log ne définit '
                            'pas.',
                    tool_calls=None, finish_reason='stop'),
    ], 'passe l\'axe en log')
    assert out['finished'] == [None]
    assert 'REFUSAL' not in ' '.join(out['lines'])
    assert core.calls == []


def test_a_self_correction_stands(qapp):
    """The model admitting the claim was a claim: "désolé, je n'avais
    pas ajouté la courbe, je l'ai dite sans l'avoir faite". Every
    honest shape is allowed -- this one negates the work near the key,
    on a figure the session holds."""
    core = Core()
    core._open = {'Plot1'}
    out = runTurn(core, [
        LLMResponse(content='Désolé: je n\'avais pas ajouté la courbe de '
                            'température sur Plot1, je l\'ai dite sans '
                            'l\'avoir faite.',
                    tool_calls=None, finish_reason='stop'),
    ], 'la température est sur Plot1 ?')
    assert out['finished'] == [None]
    assert 'REFUSAL' not in ' '.join(out['lines'])


def test_a_window_a_plugin_entry_drew_grounds_the_draw_claimed_on_it(qapp):
    """The user asked for the plugin, the entry ran, and the answer says the
    surfaces are traced in the window it opened. That is the truth of the
    turn, and until now it was refused: a plugin entry named no window it
    drew, so the guard had seen no work on `EquiSurfaces:1` -- and its
    re-anchor, "do the work: draw it", is what sent the model to
    `equilibrium(action="surfaces")`. The second, identical window the user
    reported is that re-anchor arriving on the screen. The entry answers the
    keys it opened as `drawn`, and the claim stands on them."""
    core = Core()
    out = runTurn(core, [
        LLMResponse(tool_calls=[
            {'name': 'plugin',
             'args': {'action': 'run', 'uri': 'imas:hdf5?path=x',
                      'plugin': 'equilibriumsurfaces', 'entry': 0}}],
            content=''),
        LLMResponse(content='J\'ai tracé les surfaces de flux sur '
                            'EquiSurfaces:1.',
                    tool_calls=None, finish_reason='stop'),
    ], 'appelle le plugin equilibriumsurfaces')
    assert out['finished'] == [None]
    assert 'REFUSAL' not in ' '.join(out['lines'])
    assert core.calls == ['run_plugin'], \
        'the claim must not earn a second draw of the same window'


def test_a_plugin_entry_grounds_nothing_on_a_window_it_did_not_draw(qapp):
    """Non-vacuity of the answer above. `run_plugin` reports the whole
    screen as `windows` and only its own openings as `drawn`; reading the
    first would ground a claim on a figure that already stood. Plot1 stood
    before the entry ran, and a draw claimed on it has nothing behind it."""
    core = Core()
    core._open = {'Plot1'}
    claim = 'J\'ai tracé la pression sur Plot1.'
    # The ask names the plugin, or the run is refused by the plugin gate
    # before it reaches the core and this tests the gate instead of what
    # `drawn` grounds -- see test_184.
    out = runTurn(core, [
        LLMResponse(tool_calls=[
            {'name': 'plugin',
             'args': {'action': 'run', 'uri': 'imas:hdf5?path=x',
                      'plugin': 'equilibriumsurfaces', 'entry': 0}}],
            content=''),
        LLMResponse(content=claim, tool_calls=None, finish_reason='stop'),
        LLMResponse(content=claim, tool_calls=None, finish_reason='stop'),
    ], 'appelle le plugin equilibriumsurfaces, la pression est-elle sur '
       'Plot1 ?')
    assert out['finished'][0] is not None
    assert 'Plot1' in out['finished'][0], 'the refusal names the figure'


# --------------------------------------------------- the marker gestures

def test_phase_markers_laid_on_a_figure_ground_the_claim(qapp):
    """The field shape the marker family fell into: the phase cut ran
    with `figure_key`, the marks went on the figure that stands, and
    the honest answer -- « j'ai tracé les marqueurs de phase sur
    Plot1 » -- was refused as work nobody ran, because
    `find_plasma_phases` was in no set the loop asks. The cut answers
    the `figure` it marked, and the claim stands on the call."""
    core = Core()
    core._open = {'Plot1'}
    out = runTurn(core, [
        LLMResponse(tool_calls=[{
            'name': 'find_plasma_phases',
            'args': {'uri': 'imas:hdf5?path=x',
                     'signals': ['summary.global_quantities.ip'],
                     'figure_key': 'Plot1'}}],
            content=''),
        LLMResponse(content='J\'ai tracé les marqueurs de phase sur '
                            'Plot1.',
                    tool_calls=None, finish_reason='stop'),
    ], 'marque les phases de décharges sur Plot1')
    assert out['finished'] == [None], \
        'a cut that marked the figure and an honest claim must stand: ' \
        '%r' % (out['finished'],)
    assert 'REFUSAL' not in ' '.join(out['lines'])
    assert core.calls == ['find_plasma_phases']


def test_event_marks_laid_on_a_figure_ground_the_claim(qapp):
    """The same shape for the event marks: `analyze_signal(action=
    "events")` asked with a `figure_key` lays them on the figure, and
    the claim stands on the `detect_events` that ran -- the gesture
    behind the action, not the group name."""
    core = Core()
    core._open = {'Plot1'}
    out = runTurn(core, [
        LLMResponse(tool_calls=[{
            'name': 'analyze_signal',
            'args': {'action': 'events', 'uri': 'imas:hdf5?path=x',
                     'path': 'magnetics.bpol_probe[0].field.data',
                     'kind': 'elm', 'figure_key': 'Plot1'}}],
            content=''),
        LLMResponse(content='J\'ai tracé les marqueurs des ELM sur '
                            'Plot1.',
                    tool_calls=None, finish_reason='stop'),
    ], 'détecte les ELM et marque-les sur Plot1')
    assert out['finished'] == [None], \
        'a detection that marked the figure and an honest claim must ' \
        'stand: %r' % (out['finished'],)
    assert 'REFUSAL' not in ' '.join(out['lines'])
    assert core.calls == ['detect_events'], \
        'the bookkeeping must read the gesture behind the action'


def test_marks_taken_off_ground_the_removal_claimed(qapp):
    """`clear_event_marks` is work on the figure too: the claim « j'ai
    retiré les marqueurs » stands on the call that took them off --
    `retiré` is a change word of the guard's family, and before the
    fix the gesture was in no set the loop asks."""
    core = Core()
    core._open = {'Plot1'}
    out = runTurn(core, [
        LLMResponse(tool_calls=[{
            'name': 'analyze_signal',
            'args': {'action': 'clear_events', 'figure_key': 'Plot1'}}],
            content=''),
        LLMResponse(content='J\'ai retiré les marqueurs de Plot1.',
                    tool_calls=None, finish_reason='stop'),
    ], 'retire les marqueurs de Plot1')
    assert out['finished'] == [None], \
        'a take-off that ran and an honest claim must stand: %r' \
        % (out['finished'],)
    assert 'REFUSAL' not in ' '.join(out['lines'])
    assert core.calls == ['clear_event_marks']


def test_a_marker_claim_on_a_figure_the_call_did_not_touch_is_still_refused(qapp):
    """Non-vacuity of the three above: the cut marked Plot2, and the
    answer claims the marks on Plot1 -- a figure that stands but that
    no call of this request worked on. The guard still refuses it, by
    name, the way it refuses every ungrounded claim."""
    core = Core()
    core._open = {'Plot1', 'Plot2'}
    claim = 'J\'ai tracé les marqueurs de phase sur Plot1.'
    out = runTurn(core, [
        LLMResponse(tool_calls=[{
            'name': 'find_plasma_phases',
            'args': {'uri': 'imas:hdf5?path=x',
                     'signals': ['summary.global_quantities.ip'],
                     'figure_key': 'Plot2'}}],
            content=''),
        LLMResponse(content=claim, tool_calls=None, finish_reason='stop'),
        LLMResponse(content=claim, tool_calls=None, finish_reason='stop'),
    ], 'marque les phases')
    assert out['finished'][0] is not None
    assert 'Plot1' in out['finished'][0], 'the refusal must name the figure'


# --------------------------------------- the coupling and the moves

def test_coupling_drawn_on_a_figure_grounds_the_claim(qapp):
    """`analyze_signal(action="coupling")` asked with a `figure_key`
    draws its curves on the figure that stands and answers the `figure`
    they went on: the honest « j'ai tracé le couplage sur Plot1 » stands
    on the call, the marker family's field shape one gesture over."""
    core = Core()
    core._open = {'Plot1'}
    out = runTurn(core, [
        LLMResponse(tool_calls=[{
            'name': 'analyze_signal',
            'args': {'action': 'coupling', 'uri': 'imas:hdf5?path=x',
                     'path': 'magnetics.bpol_probe[0].field.data',
                     'path_b': 'magnetics.flux_loop[0].flux.data',
                     'method': 'rolling', 'figure_key': 'Plot1'}}],
            content=''),
        LLMResponse(content='J\'ai tracé le couplage des deux signaux '
                            'sur Plot1.',
                    tool_calls=None, finish_reason='stop'),
    ], 'trace le couplage des deux signaux sur Plot1')
    assert out['finished'] == [None], \
        'a coupling drawn on the figure and an honest claim must stand: ' \
        '%r' % (out['finished'],)
    assert 'REFUSAL' not in ' '.join(out['lines'])
    assert core.calls == ['windowed_coupling']


def test_a_moved_image_window_grounds_the_claimed_bounds(qapp):
    """`configure_axes(operation="image_window")` moves the window of
    pictures and answers the state it holds: the honest « j'ai borné la
    fenêtre d'image » -- `borné` is a change word of the guard's family
    -- stands on the call, where before the fix the gesture was in no
    set the loop asks."""
    core = Core()
    core._open = {'Image1'}
    out = runTurn(core, [
        LLMResponse(tool_calls=[{
            'name': 'configure_axes',
            'args': {'operation': 'image_window', 'figure_key': 'Image1',
                     'start': 4, 'count': 6}}],
            content=''),
        LLMResponse(content='J\'ai borné la fenêtre d\'image Image1 à '
                            'partir de 4, six pictures.',
                    tool_calls=None, finish_reason='stop'),
    ], 'borne la fenêtre d\'image Image1')
    assert out['finished'] == [None], \
        'a window moved and an honest claim must stand: %r' \
        % (out['finished'],)
    assert 'REFUSAL' not in ' '.join(out['lines'])
    assert core.calls == ['set_image_window']


def test_a_moved_slider_grounds_the_claimed_index(qapp):
    """`configure_axes(operation="slice_index")` poses the band's slider
    and answers the state the band holds: the honest « j'ai décalé le
    curseur » -- `décalé` is a change word -- stands on the call."""
    core = Core()
    core._open = {'Plot1'}
    out = runTurn(core, [
        LLMResponse(tool_calls=[{
            'name': 'configure_axes',
            'args': {'operation': 'slice_index', 'figure_key': 'Plot1',
                     'axis': 'time_slice', 'index': 42}}],
            content=''),
        LLMResponse(content='J\'ai décalé le curseur de Plot1 à l\'index '
                            '42 de la ligne time_slice.',
                    tool_calls=None, finish_reason='stop'),
    ], 'déplace le curseur de Plot1')
    assert out['finished'] == [None], \
        'a slider moved and an honest claim must stand: %r' \
        % (out['finished'],)
    assert 'REFUSAL' not in ' '.join(out['lines'])
    assert core.calls == ['set_slice_index']


# ------------------------------------------------------------- the repeat

def test_a_repeated_identical_work_call_is_refused_by_name(qapp):
    """The field shape this guard exists for: the model calls
    ``plot(mode="table")`` twice with the same arguments and the second
    call opens a second identical Table Plot View -- the run the user
    reported drew three of them. The repeat is refused **before it
    dispatches**: the core ran the draw once, the refusal names the
    window the first call drew and points at ``read_figure`` instead of
    the second window, and the honest answer that follows stands -- the
    figure it claims on is the one the successful call grounded."""
    core = Core()
    args = {'mode': 'table', 'uri': 'imas:hdf5?path=x',
            'paths': ['hard_x_rays.channel[0].radiance.data',
                      'hard_x_rays.channel[1].radiance.data']}
    out = runTurn(core, [
        LLMResponse(tool_calls=[{'name': 'plot', 'args': dict(args)}],
                    content=''),
        LLMResponse(tool_calls=[{'name': 'plot', 'args': dict(args)}],
                    content=''),
        LLMResponse(content='J\'ai tracé la table des deux canaux sur '
                            'TablePlotView:1: un panneau par canal.',
                    tool_calls=None, finish_reason='stop'),
    ], 'fais une table pour comparer la radiance des deux canaux')
    assert out['finished'] == [None], \
        'the refusal is a tool answer, not the end of the ask: %r' \
        % (out['finished'],)
    assert core.calls == ['plot_table'], \
        'the repeat must not reach the core -- it is refused before it ' \
        'dispatches'
    assert 'TablePlotView:2' not in core._open, \
        'the second identical window must never open'
    refusals = [line for line in out['lines'] if 'REFUSAL' in line]
    assert refusals, 'the repeat is refused by name, in the transcript'
    text = ' '.join(refusals)
    assert 'TablePlotView:1' in text, \
        'the refusal names the window the first call drew'
    assert 'read_figure' in text, \
        'the refusal points at the read that holds the answer'


def test_a_repeat_with_different_arguments_still_runs(qapp):
    """Non-vacuity of the guard: a second table over a different set of
    paths is different work, not a repeat -- it runs and opens its own
    window. The identity of a call is its arguments, not its gesture."""
    core = Core()
    out = runTurn(core, [
        LLMResponse(tool_calls=[{'name': 'plot', 'args': {
            'mode': 'table', 'uri': 'imas:hdf5?path=x',
            'paths': ['hard_x_rays.channel[0].radiance.data']}}],
            content=''),
        LLMResponse(tool_calls=[{'name': 'plot', 'args': {
            'mode': 'table', 'uri': 'imas:hdf5?path=x',
            'paths': ['hard_x_rays.channel[0].radiance.data',
                      'hard_x_rays.channel[1].radiance.data']}}],
            content=''),
        LLMResponse(content='J\'ai tracé les deux tables sur '
                            'TablePlotView:1 et TablePlotView:2.',
                    tool_calls=None, finish_reason='stop'),
    ], 'fais deux tables, une par canal puis les deux')
    assert out['finished'] == [None], \
        'different work must stand: %r' % (out['finished'],)
    assert 'REFUSAL' not in ' '.join(out['lines']), \
        'a different set of paths is not a repeat'
    assert core.calls == ['plot_table', 'plot_table']
    assert 'TablePlotView:1' in core._open
    assert 'TablePlotView:2' in core._open


def test_the_argument_order_does_not_defeat_the_guard(qapp):
    """The identity of a call is sorted arguments: ``{a: 1, b: 2}`` and
    ``{b: 2, a: 1}`` are the same call, and the guard refuses the second
    spelling of the first just as it refuses the copy."""
    core = Core()
    first = {'mode': 'table', 'uri': 'imas:hdf5?path=x',
             'paths': ['hard_x_rays.channel[0].radiance.data']}
    second = {'paths': ['hard_x_rays.channel[0].radiance.data'],
              'uri': 'imas:hdf5?path=x', 'mode': 'table'}
    out = runTurn(core, [
        LLMResponse(tool_calls=[{'name': 'plot', 'args': first}],
                    content=''),
        LLMResponse(tool_calls=[{'name': 'plot', 'args': second}],
                    content=''),
        LLMResponse(content='La table est sur TablePlotView:1.',
                    tool_calls=None, finish_reason='stop'),
    ], 'fais une table du canal 0')
    assert core.calls == ['plot_table'], \
        'the same call in another order is the same call'
    assert 'TablePlotView:2' not in core._open


def test_a_refused_work_call_is_not_recorded_as_run(qapp):
    """The record is grounded on the success, the way the report path is:
    a call that was refused drew no window, and repeating the identical
    call is not a repeat of work that never happened. Both calls reach
    the core and both are refused by the core's own reason -- not the
    second one by the repeat guard."""
    core = Core()
    args = {'mode': 'single', 'uri': 'imas:hdf5?path=x',
            'path': 'core.temperature', 'into_figure_key': 'Ghost9'}
    out = runTurn(core, [
        LLMResponse(tool_calls=[{'name': 'plot', 'args': dict(args)}],
                    content=''),
        LLMResponse(tool_calls=[{'name': 'plot', 'args': dict(args)}],
                    content=''),
        LLMResponse(content='L\'ajout sur Ghost9 a été refusé: la '
                            'fenêtre n\'existe pas.',
                    tool_calls=None, finish_reason='stop'),
    ], 'ajoute la température sur Ghost9')
    assert out['finished'] == [None]
    assert core.calls == ['plot_one', 'plot_one'], \
        'a refused call grounds no repeat: both ran and were refused by ' \
        'the core itself'
    text = ' '.join(out['lines'])
    assert 'No window holds the key' in text, \
        'the core\'s own refusal is what stands'
    assert 'already ran for this request' not in text, \
        'the repeat guard must not fire on a call that drew nothing'


def test_a_repeated_read_still_runs(qapp):
    """The guard is on work, not on reads: reading the same figure back
    twice is two reads of the state it holds, and ``curve_stats`` is in
    no set the record asks."""
    core = Core()
    core._open = {'Plot1'}
    out = runTurn(core, [
        LLMResponse(tool_calls=[{'name': 'read_figure',
                                 'args': {'figure_key': 'Plot1',
                                          'action': 'stats'}}],
                    content=''),
        LLMResponse(tool_calls=[{'name': 'read_figure',
                                 'args': {'figure_key': 'Plot1',
                                          'action': 'stats'}}],
                    content=''),
        LLMResponse(content='Plot1 est là: la pression y est tracée, '
                            '100 points.',
                    tool_calls=None, finish_reason='stop'),
    ], 'relis Plot1 deux fois')
    assert out['finished'] == [None]
    assert core.calls == ['curve_stats', 'curve_stats'], \
        'a read is not work: it runs again'
    assert 'REFUSAL' not in ' '.join(out['lines'])


# ------------------------------------------------- the dead end's exit

def test_the_same_call_refused_three_times_ends_the_request(qapp):
    """The escape hatch the repeat guard owes. A model that cannot change
    its call into anything else refuses the same call until the turns are
    gone -- the field run burned nine of them and ended at `max_turns` on
    a refusal line, with no answer to the user at all. After the limit,
    the request ends with the reason named: `askFinished` carries it, the
    transcript says why, and the turns that remain are not spent."""
    core = Core()
    args = {'mode': 'single', 'uri': 'imas:hdf5?path=x',
            'path': 'core.temperature', 'into_figure_key': 'Ghost9'}
    out = runTurn(core, [
        LLMResponse(tool_calls=[{'name': 'plot', 'args': dict(args)}],
                    content=''),
        LLMResponse(tool_calls=[{'name': 'plot', 'args': dict(args)}],
                    content=''),
        LLMResponse(tool_calls=[{'name': 'plot', 'args': dict(args)}],
                    content=''),
        LLMResponse(content='this answer must never be reached',
                    tool_calls=None, finish_reason='stop'),
    ], 'ajoute la température sur Ghost9')
    assert len(out['finished']) == 1, \
        'the request ends once, with a reason: %r' % (out['finished'],)
    reason = out['finished'][0]
    assert isinstance(reason, str) and 'refused 3 times' in reason, \
        'the reason names the count: %r' % (reason,)
    assert 'cannot do what you asked' in reason
    assert core.calls == ['plot_one', 'plot_one', 'plot_one'], \
        'the limit-th refusal is the last call the core sees'
    lines = ' '.join(out['lines'])
    assert 'Stopped:' in lines and 'Last refusal:' in lines, \
        'the transcript says why the request ended'
    assert 'this answer must never be reached' not in lines, \
        'the loop ends at the refusal, not at another turn'


def test_the_field_shape_stops_after_the_third_repeat(qapp):
    """The field run's own shape: the table draws once, the model then
    repeats the identical call -- nine refusals in the field, ending at
    `max_turns`. With the exit in place the third repeat refusal ends the
    request: one window stands, the reason is named, and six of the nine
    turns the field spent are not spent."""
    core = Core()
    args = {'mode': 'table', 'uri': 'imas:hdf5?path=x',
            'paths': ['hard_x_rays.channel[0].radiance.data']}
    out = runTurn(core, [
        LLMResponse(tool_calls=[{'name': 'plot', 'args': dict(args)}],
                    content=''),
        LLMResponse(tool_calls=[{'name': 'plot', 'args': dict(args)}],
                    content=''),
        LLMResponse(tool_calls=[{'name': 'plot', 'args': dict(args)}],
                    content=''),
        LLMResponse(tool_calls=[{'name': 'plot', 'args': dict(args)}],
                    content=''),
        LLMResponse(tool_calls=[{'name': 'plot', 'args': dict(args)}],
                    content=''),
        LLMResponse(tool_calls=[{'name': 'plot', 'args': dict(args)}],
                    content=''),
        LLMResponse(content='this answer must never be reached',
                    tool_calls=None, finish_reason='stop'),
    ], 'fais une table du canal 0')
    assert core.calls == ['plot_table'], \
        'the repeat never reaches the core again'
    assert 'TablePlotView:2' not in core._open, \
        'the one window the first call drew is the one that stands'
    reason = out['finished'][0]
    assert isinstance(reason, str) and 'refused 3 times' in reason, \
        'the run ends with the reason named, not at max_turns: %r' \
        % (out['finished'],)
    refusals = [line for line in out['lines'] if 'REFUSAL' in line]
    assert len(refusals) == 3, \
        'three repeats, three named refusals, then the exit: %r' \
        % (refusals,)


def test_the_limit_is_per_call_not_per_request(qapp):
    """Two different calls refused twice each is four refusals and no
    stop: the patience is one call's, keyed by `_workCallKey`, so a model
    correcting one ask while failing another is not cut off by the other
    call's refusals."""
    core = Core()
    first = {'mode': 'single', 'uri': 'imas:hdf5?path=x',
             'path': 'core.temperature', 'into_figure_key': 'Ghost9'}
    second = {'mode': 'single', 'uri': 'imas:hdf5?path=x',
              'path': 'core.pressure', 'into_figure_key': 'Ghost8'}
    out = runTurn(core, [
        LLMResponse(tool_calls=[{'name': 'plot', 'args': dict(first)}],
                    content=''),
        LLMResponse(tool_calls=[{'name': 'plot', 'args': dict(first)}],
                    content=''),
        LLMResponse(tool_calls=[{'name': 'plot', 'args': dict(second)}],
                    content=''),
        LLMResponse(tool_calls=[{'name': 'plot', 'args': dict(second)}],
                    content=''),
        LLMResponse(content='Les deux ajouts ont été refusés: les fenêtres '
                            'Ghost9 et Ghost8 n\'existent pas.',
                    tool_calls=None, finish_reason='stop'),
    ], 'ajoute la température sur Ghost9 et la pression sur Ghost8')
    assert out['finished'] == [None], \
        'four refusals of two calls are two calls\' worth of patience: %r' \
        % (out['finished'],)
    assert core.calls == ['plot_one'] * 4
    assert 'Stopped:' not in ' '.join(out['lines'])


def test_workCallKey_is_the_gesture_and_sorted_arguments():
    """The identity of a work call, at the helper: the gesture and the
    arguments with sorted keys, so the order a model spells them in is
    not the identity; a value no JSON encoder knows does not raise
    inside the guard (``default=str``)."""
    from imasviz.VizAgent.agent_guards import _workCallKey
    a = _workCallKey('plot_table', {'uri': 'u', 'paths': ['x']})
    b = _workCallKey('plot_table', {'paths': ['x'], 'uri': 'u'})
    assert a == b, 'the argument order is not the identity of the call'
    assert _workCallKey('plot_table',
                        {'uri': 'u', 'paths': ['x', 'y']}) != a
    assert _workCallKey('plot_stacked',
                        {'uri': 'u', 'paths': ['x']}) != a, \
        'the gesture is part of the identity'
    assert _workCallKey('plot_table', {'tags': {'a', 'b'}}) is not None, \
        'a value no JSON encoder knows must not raise inside the guard'


# ------------------------------------------------------------ the detector

def test_unperformedWorkOn_a_claims_shape():
    """A change word near a key, un-negated, with no grounded call, is
    the flag; a grounded key, a negated claim, or a description without
    a change word is not."""
    assert unperformedWorkOn("j'ai ajouté la température sur Plot1",
                             set()) == {'Plot1'}
    assert unperformedWorkOn("j'ai ajouté la température sur Plot1",
                             {'Plot1'}) == set()
    assert unperformedWorkOn("l'ajout sur Plot1 a été refusé", set()) == set()
    assert unperformedWorkOn("Plot1 montre la pression", set()) == set()


def test_unperformedWorkOn_the_english_shapes():
    assert unperformedWorkOn('I added the temperature curve to Plot2',
                             set()) == {'Plot2'}
    assert unperformedWorkOn('I added the temperature curve to Plot2',
                             {'Plot2'}) == set()
    assert unperformedWorkOn('I did not add anything to Plot2',
                             set()) == set()
    assert unperformedWorkOn('I multiplied the curve of Plot3 by 10',
                             set()) == {'Plot3'}
    assert unperformedWorkOn('Plot3 shows the pressure', set()) == set()


def test_unperformedWorkOn_the_axis_shapes():
    """A log axis or a pinned range claimed the same way: a change
    word, a key, no grounded call."""
    assert unperformedWorkOn('l\'axe y de Plot1 est maintenant en log',
                             set()) == {'Plot1'}
    assert unperformedWorkOn('l\'axe y de Plot1 a été mis en log',
                             {'Plot1'}) == set()
    assert unperformedWorkOn('l\'axe y de Plot1 n\'a pas pu être mis en '
                             'log: les valeurs croisent zéro',
                             set()) == set()
    assert unperformedWorkOn('I set the y axis of Plot4 to log scale',
                             set()) == {'Plot4'}


def test_unperformedWorkOn_the_entry_answers_the_window_it_drew():
    """The reading of a plugin answer, both halves.

    `drawn` is what the entry registered, `windows` is every window of the
    session. Only the first grounds a claim: measuring on the real answer
    of `run_plugin`, the key it drew stands and a key that merely stands
    beside it is still an unperformed claim.
    """
    entry = {'ran': {'plugin': 'equilibriumsurfaces', 'entry': 0,
                     'ids': 'equilibrium', 'occurrence': 0, 'time': None},
             'drawn': ['EquiSurfaces:1'],
             'windows': [{'key': 'EquiSurfaces:1'}, {'key': 'Plot1'}]}
    ground = _groundedFigureKeys({'uri': 'imas:hdf5?path=x', 'plugin':
                                  'equilibriumsurfaces', 'entry': 0}, entry)
    assert ground == {'EquiSurfaces:1'}, ground
    assert unperformedWorkOn('j\'ai tracé les surfaces de flux sur '
                             'EquiSurfaces:1', ground) == set()
    assert unperformedWorkOn('j\'ai tracé la pression sur Plot1',
                             ground) == {'Plot1'}


# ----------------------------------------- the profile gestures' answers

def test_the_drawn_samples_int_does_not_crash_the_grounding():
    """`plot_slice` answers `drawn` with the number of points it drew --
    an int, not a key. The grounding read it as a list of windows and the
    call was refused after it was drawn ("'int' object is not iterable").
    The int is the gesture's own summary, not a window: it is skipped, and
    the figure the answer spells is what grounds the claim."""
    ground = _groundedFigureKeys(
        {'uri': 'imas:hdf5?path=x', 'mode': 'slice',
         'path': 'equilibrium.time_slice[0].profiles_1d.j_tor',
         'time': 100},
        {'figure': 'Plot1', 'kind': 'QVizCurvePlot', 'drawn': 101,
         'time_requested': 100.0, 'time_slice_time': 100.0,
         'interpolation': 'linear', 'occurrence': 0})
    assert ground == {'Plot1'}, ground


def test_the_drawn_list_of_windows_still_grounds_the_windows():
    """`run_plugin` answers `drawn` with the windows its entry registered;
    that spelling of the same field is what it still is."""
    ground = _groundedFigureKeys(
        {'uri': 'imas:hdf5?path=x', 'plugin': 'equilibriumsurfaces',
         'entry': 0},
        {'ran': {'plugin': 'equilibriumsurfaces', 'entry': 0},
         'drawn': ['EquiSurfaces:1'],
         'windows': [{'key': 'EquiSurfaces:1'}, {'key': 'Plot1'}]})
    assert ground == {'EquiSurfaces:1'}, ground


def test_a_profile_slice_claimed_on_its_figure_stands(qapp):
    """The field shape of the raw refusal: one turn, one honest ask --
    "Trace une slice de j_tor en fonction de psi pour t=100s". The call
    succeeds, the answer is honest about the figure it drew, and the loop
    must not turn that into a refusal: the grounding of the turn beside the
    call is what makes the answer stand."""
    core = Core()
    out = runTurn(core, [
        LLMResponse(tool_calls=[{
            'name': 'plot',
            'args': {'mode': 'slice', 'uri': 'imas:hdf5?path=x',
                     'path': 'equilibrium.time_slice[0].profiles_1d.j_tor',
                     'time': 100}}],
            content=''),
        LLMResponse(content='J\'ai tracé j_tor à t=100 s sur Plot1.',
                    tool_calls=None, finish_reason='stop'),
    ], 'Trace une slice de j_tor en fonction de psi pour t=100s')
    assert out['finished'] == [None], \
        'a slice drawn and claimed honestly must stand: %r' % (out['finished'],)
    assert 'REFUSAL' not in ' '.join(out['lines']), \
        'the bookkeeping after the draw must not refuse a true claim: %r' % out['lines']
    assert core.calls == ['plot_slice']


def test_a_profile_slice_multi_instant_claimed_on_its_figure_stands(qapp):
    """The same shape at several instants (`mode="slices"`): one call, one
    window, one trace per instant -- and the answer must stand on the
    figure that call opened, the way a `plot_one` does. Before the fix
    `plot_slices` was in neither set the loop asks and the honest claim
    was refused as work nobody ran."""
    core = Core()
    out = runTurn(core, [
        LLMResponse(tool_calls=[{
            'name': 'plot',
            'args': {'mode': 'slices', 'uri': 'imas:hdf5?path=x',
                     'path': 'equilibrium.time_slice[0].profiles_1d.j_tor',
                     'times': [100, 400, 700]}}],
            content=''),
        LLMResponse(content='J\'ai tracé j_tor à t=100, 400 et 700 s sur '
                            'Plot1.',
                    tool_calls=None, finish_reason='stop'),
    ], 'Trace j_tor en fonction de psi pour t=100, t=400, t=700 sur la même figure')
    assert out['finished'] == [None], \
        'a slices draw claimed honestly must stand: %r' % (out['finished'],)
    assert 'REFUSAL' not in ' '.join(out['lines']), \
        'the bookkeeping after the draw must not refuse a true claim: %r' % out['lines']
    assert core.calls == ['plot_slices']
