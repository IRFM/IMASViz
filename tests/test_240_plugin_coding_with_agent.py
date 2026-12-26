# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""A plugin written from a prompt: orchestrator, coder, and the guards.

The LLMs are scripted, so no server is needed: each answer is the tool
call or the text the next phase of the job should hear. What is pinned
is the shape of the job -- a specification before any write, a write
that only lands when its guards pass, a check before `finish`, a
clarification and a specification review answered by the human before
the coder starts, and a refusal that names the question when the
prompt cannot be decided.
"""

import json
import os

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMainWindow, QMenu, QWidget

from imasviz.VizAgent.llm_client import LLMResponse
from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizFileMenu import \
    QVizFileMenu
from imasviz.VizPlugins.QVizPluginCodingWindow import QVizPluginCodingWindow
from imasviz.VizPlugins.QVizPluginSource import (checkPluginName,
                                                 forgetUserModules,
                                                 userPluginsFolder)
from imasviz.VizPlugins.create_plugin import PLUGIN_TEMPLATE
from imasviz.VizPlugins.plugin_coding import (OrchestratorRefusal,
                                              PluginCodingJob,
                                              writeGeneratedPlugin)


@pytest.fixture(autouse=True)
def privateHome(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    forgetUserModules()
    yield home
    forgetUserModules()


def call(name, args):
    return LLMResponse(content='', tool_calls=[{'name': name, 'args': args}])


def say(text):
    return LLMResponse(content=text)


class ScriptedLLM:
    """Answers in order, whatever the phase of the job."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def chat(self, messages, tools=None, **kwargs):
        self.calls.append((messages, tools))
        if not self.responses:
            raise AssertionError('the script ran out of answers')
        return self.responses.pop(0)


def specResponse(name='flux loop summary', ids='magnetics'):
    return call('propose_spec', {
        'name': name, 'ids': ids,
        'menu_title': 'Draw flux loops...',
        'description': 'Draw the flux loops of magnetics.',
        'behaviour': 'Draw the first 1D signal of the IDS.'})


def pluginSource(className='FluxLoopSummaryPlugin', ids='magnetics'):
    return PLUGIN_TEMPLATE.format(
        className=className, idsName=ids,
        description='Draw the flux loops of magnetics.',
        menuTitle='Draw flux loops...')


def writeCall(source=None):
    return call('write_plugin', {
        'name': 'flux loop summary', 'ids': 'magnetics',
        'menu_title': 'Draw flux loops...',
        'description': 'Draw the flux loops of magnetics.',
        'source': source if source is not None else pluginSource()})


def orchestratorLLM():
    return ScriptedLLM([specResponse()])


def coderLLM():
    return ScriptedLLM([
        writeCall(),
        call('check_plugin', {}),
        call('finish', {'summary': 'Wrote FluxLoopSummaryPlugin.'}),
    ])


def happyLLM():
    """One client serving both roles, in the order the job asks."""
    return ScriptedLLM([
        specResponse(),
        writeCall(),
        call('check_plugin', {}),
        call('finish', {'summary': 'Wrote FluxLoopSummaryPlugin.'}),
    ])


def autoApprove(job, answer='magnetics'):
    """Answer every pause the way the tracking window would."""
    job.clarify.connect(lambda _question: job.submitAnswer(answer))
    job.specReview.connect(lambda spec: job.submitSpec(spec))


def test_a_prompt_becomes_a_loaded_plugin(qtbot):
    orchestrator = orchestratorLLM()
    coder = coderLLM()
    job = PluginCodingJob(coder, orchestrator_llm=orchestrator)
    autoApprove(job)
    result = job.run('Write a plugin for magnetics.')
    assert result['ok'] is True
    assert result['source'].name == 'FluxLoopSummaryPlugin'
    assert os.path.isfile(result['source'].fileName)
    assert os.path.isfile(os.path.join(result['source'].folder,
                                       '__init__.py'))
    assert result['spec']['ids'] == 'magnetics'
    # The roles were served by their own clients, and the coder saw
    # only the specification -- never the prompt itself.
    assert len(orchestrator.calls) == 1
    assert not any('Write a plugin for magnetics.' in json.dumps(messages)
                   for messages, _tools in coder.calls)
    # The first user message the coder ever saw is the specification.
    # (The recorded lists are the job's own, still growing: index 1
    # is the one message that never changes.)
    assert coder.calls[0][0][1]['content'].startswith('Specification:')


def test_one_client_can_serve_both_roles(qtbot):
    job = PluginCodingJob(happyLLM())
    autoApprove(job)
    assert job.run('Draw the flux loops of magnetics.')['ok'] is True


def test_the_coder_asks_the_orchestrator_and_gets_an_answer(qtbot):
    orchestrator = ScriptedLLM([
        specResponse(),
        say('The first 1D signal the IDS holds.'),
    ])
    coder = ScriptedLLM([
        call('ask_orchestrator', {'question': 'Which leaf first?'}),
        writeCall(),
        call('check_plugin', {}),
        call('finish', {'summary': 'Wrote it, first leaf first.'}),
    ])
    job = PluginCodingJob(coder, orchestrator_llm=orchestrator)
    autoApprove(job)
    result = job.run('Draw the flux loops of magnetics.')
    assert result['ok'] is True
    # The question went to the orchestrator's client, and its answer
    # reached the coder as a tool result.
    assert len(orchestrator.calls) == 2
    assert any('first 1D signal' in json.dumps(messages)
               for messages, _tools in coder.calls)


def test_a_clarification_round_trip(qtbot):
    orchestrator = ScriptedLLM([
        call('refuse', {'question': 'Which IDS?'}),
        specResponse(),
    ])
    job = PluginCodingJob(coderLLM(), orchestrator_llm=orchestrator)
    autoApprove(job, answer='magnetics')
    result = job.run('Draw something.')
    assert result['ok'] is True
    # The human's answer was handed back to the orchestrator.
    assert any('The human answers: magnetics' in json.dumps(messages)
               for messages, _tools in orchestrator.calls)


def test_clarifications_are_bounded(qtbot):
    orchestrator = ScriptedLLM([
        call('refuse', {'question': 'Which IDS?'}) for _ in range(4)
    ])
    job = PluginCodingJob(coderLLM(), orchestrator_llm=orchestrator)
    autoApprove(job)
    with pytest.raises(OrchestratorRefusal, match='still undecided'):
        job.run('Draw something.')
    assert not os.path.exists(userPluginsFolder())


def test_an_edited_specification_reaches_the_coder(qtbot):
    job = PluginCodingJob(coderLLM(), orchestrator_llm=orchestratorLLM())
    job.clarify.connect(lambda _question: job.submitAnswer('magnetics'))
    job.specReview.connect(lambda spec: job.submitSpec({
        **spec, 'menuTitle': 'Draw loops (edited)...',
        'description': 'Edited by the human.'}))
    result = job.run('Draw the flux loops of magnetics.')
    assert result['ok'] is True
    assert result['spec']['menuTitle'] == 'Draw loops (edited)...'
    assert result['spec']['description'] == 'Edited by the human.'


def test_finish_before_check_is_refused(qtbot):
    coder = ScriptedLLM([
        writeCall(),
        call('finish', {'summary': 'Done, unchecked.'}),
        call('check_plugin', {}),
        call('finish', {'summary': 'Checked now.'}),
    ])
    job = PluginCodingJob(coder, orchestrator_llm=orchestratorLLM())
    autoApprove(job)
    result = job.run('Draw the flux loops of magnetics.')
    assert result['ok'] is True
    assert result['summary'] == 'Checked now.'


def test_a_refused_write_is_fixed_and_checked(qtbot):
    bad = pluginSource().replace("IDS = \"magnetics\"", "IDS = \"equilibrium\"")
    coder = ScriptedLLM([
        writeCall(source=bad),
        writeCall(),
        call('check_plugin', {}),
        call('finish', {'summary': 'Fixed the IDS.'}),
    ])
    job = PluginCodingJob(coder, orchestrator_llm=orchestratorLLM())
    autoApprove(job)
    result = job.run('Draw the flux loops of magnetics.')
    assert result['ok'] is True


# ---------------------------------------------------------------------------
# The guards on the write itself.
# ---------------------------------------------------------------------------

def test_a_shipped_name_is_refused():
    # writeGeneratedPlugin names through pluginNameFor, which asks
    # checkPluginName; the shipped keys themselves are refused there.
    with pytest.raises(ValueError, match='already ships'):
        checkPluginName('VizPearsonCoupling')


def test_a_second_plugin_of_one_name_is_refused():
    writeGeneratedPlugin('flux loop summary', 'magnetics', 'Draw...',
                         'First.', pluginSource())
    with pytest.raises(ValueError, match='already holds'):
        writeGeneratedPlugin('flux loop summary', 'magnetics', 'Draw...',
                             'Second.', pluginSource())


def test_a_scope_naming_another_ids_is_refused():
    bad = pluginSource().replace("IDS = \"magnetics\"", "IDS = \"equilibrium\"")
    with pytest.raises(ValueError, match='not the IDS of the specification'):
        writeGeneratedPlugin('flux loop summary', 'magnetics', 'Draw...',
                             'Wrong IDS.', bad)


def test_a_source_without_the_license_header_is_refused():
    with pytest.raises(ValueError, match='CeCILL'):
        writeGeneratedPlugin('flux loop summary', 'magnetics', 'Draw...',
                             'No header.', 'x = 1\n')


def test_a_source_that_does_not_parse_is_refused():
    with pytest.raises(ValueError, match='line'):
        writeGeneratedPlugin('flux loop summary', 'magnetics', 'Draw...',
                             'Broken.', pluginSource() + '\ndef broken(:\n')


def test_an_ids_the_specification_did_not_name_is_refused():
    with pytest.raises(ValueError, match='not the IDS of the specification'):
        writeGeneratedPlugin('flux loop summary', 'equilibrium', 'Draw...',
                             'Other IDS.', pluginSource(ids='equilibrium'),
                             expected_ids='magnetics')


# ---------------------------------------------------------------------------
# The window and the menu.
# ---------------------------------------------------------------------------

def test_the_tracking_window_is_a_top_level_window_of_its_own(qtbot):
    """Parented on the main window, it is a window, not a child of it.

    A plain QWidget parented on a QMainWindow is painted at (0, 0) inside
    the client area, over the left dock panel, with no frame the window
    manager can move. The Window flag makes it a top-level window of its
    own, parent kept -- the shape `openPluginCoding`'s show/raise_ means.
    """
    main = QMainWindow()
    qtbot.addWidget(main)
    window = QVizPluginCodingWindow(main)
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    assert window.windowFlags() & Qt.Window, window.windowFlags()
    assert window.windowFlags() & Qt.WindowCloseButtonHint
    assert window.parent() is main


def test_the_tracking_window_reports_the_plugin_loaded(qtbot):
    window = QVizPluginCodingWindow(llm=coderLLM(),
                                    orchestrator_llm=orchestratorLLM())
    qtbot.addWidget(window)
    window.show()
    assert window.start('Draw the flux loops of magnetics.') is True
    qtbot.waitUntil(lambda: window.specSection.isVisible(), timeout=10000)
    window.approveButton.click()
    qtbot.waitUntil(lambda: window._result is not None, timeout=10000)
    assert 'loaded' in window.stateLabel.text()
    assert window.editorButton.isEnabled() is True
    assert window.managerButton.isEnabled() is True


def test_the_tracking_window_asks_a_question_and_takes_the_answer(qtbot):
    window = QVizPluginCodingWindow(
        llm=coderLLM(),
        orchestrator_llm=ScriptedLLM([
            call('refuse', {'question': 'Which IDS?'}),
            specResponse(),
        ]))
    qtbot.addWidget(window)
    window.show()
    assert window.start('Draw something.') is True
    qtbot.waitUntil(lambda: window.answerSection.isVisible(), timeout=10000)
    assert window.answerLabel.text() == 'Which IDS?'
    window.answerEdit.setPlainText('magnetics')
    window.answerButton.click()
    qtbot.waitUntil(lambda: window.specSection.isVisible(), timeout=10000)
    window.approveButton.click()
    qtbot.waitUntil(lambda: window._result is not None, timeout=10000)
    assert window._result['ok'] is True


def test_the_tracking_window_reports_a_refusal(qtbot):
    window = QVizPluginCodingWindow(
        llm=coderLLM(),
        orchestrator_llm=ScriptedLLM([
            call('refuse', {'question': 'Which IDS?'}) for _ in range(4)
        ]))
    qtbot.addWidget(window)
    window.show()
    assert window.start('Draw something.') is True
    for _ in range(4):
        qtbot.waitUntil(
            lambda: window.answerSection.isVisible()
            or window._thread is None, timeout=10000)
        if window._thread is None:
            break
        window.answerEdit.setPlainText('magnetics')
        window.answerButton.click()
    qtbot.waitUntil(lambda: window._thread is None, timeout=10000)
    assert 'Not written' in window.stateLabel.text()
    assert 'still undecided' in window.stateLabel.text()


def test_the_file_menu_offers_the_agent_entry(qtbot):
    window = QWidget()
    qtbot.addWidget(window)
    menu = QMenu(window)
    fileMenu = QVizFileMenu(menu, window)
    fileMenu.refresh()
    assert QVizFileMenu.CODING_PLUGIN in fileMenu.entries()
    assert fileMenu.entries().index(QVizFileMenu.CODING_PLUGIN) == \
        fileMenu.entries().index(QVizFileMenu.NEW_PLUGIN) + 1
