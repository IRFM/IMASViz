# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""What a plugin is, and where it is registered.

This file used to pin the machinery around that question as well, and the
measurements of T13 showed that machinery answering nothing useful:

* `getPluginsObjects` imported and built every registered plugin, in 4.186 s
  cold, and was called again on every menu -- 0,999 s for the first right click
  of a session, 0,0425 s for the second, 0,0008 s afterwards;
* `getPluginsNames` answered the keys of the registration table under another
  name;
* `getPluginsConfigurationFor` answered **KeyError** for both plugins that are
  registered -- its table named only the two that are not;
* `getAllEntries` existed twice: the contract stub raising ValueError was
  shadowed by a static lookup table declared below it, so `VizPlugin().
  getAllEntries()` answered `TypeError: missing 1 required positional argument:
  'pluginsName'`, and the contract the manual documents was unreachable;
* `getEntriesFor` was the fallback the menu took for a plugin that does not
  inherit this class, and its table named those same two unregistered plugins --
  which is how a plugin honouring every documented method stayed invisible
  without a word;
* `getMenuItem` read `self.getSubjects()`, which no class in the package
  defines: `AttributeError: 'equilibriumcharts' object has no attribute
  'getSubjects'`.

What is left is the registration table and the contract; deciding what a plugin
offers and running it belongs to `QVizPluginCatalog`, pinned in
`test_43_plugins_in_the_menu.py`.
"""

import importlib.util
import inspect

import pytest

from imasviz.VizPlugins.VizPlugin import (RegisteredPlugins, VizPlugin,
                                          getRegisteredPlugins)

from support.fakes import FakeTreeNode

# The machinery T13 removed, and what each of them answered when asked.
KILLED = ['getPluginsObjects', 'getPluginsNames', 'getPluginsConfigurationFor',
          'getEntriesFor', 'getMenuItem', 'getSubjects']


# --------------------------------------------------------------------------
# The registration table
# --------------------------------------------------------------------------

def test_the_registration_table_is_the_only_place_a_plugin_is_named():
    assert getRegisteredPlugins() is RegisteredPlugins
    assert all(isinstance(key, str) for key in RegisteredPlugins)
    # A dotted path for a Python plugin, a dictionary for a window drawn in Qt
    # Designer -- the two shapes the manual shows.
    assert all(isinstance(value, (str, dict))
               for value in RegisteredPlugins.values())


def test_a_python_registration_names_the_class_it_will_import():
    # The catalog resolves a string registration by taking the class named after
    # the key out of the module the value points at, so the two have to agree.
    for key, modulePath in RegisteredPlugins.items():
        if isinstance(modulePath, dict):
            continue
        assert key.isidentifier()
        assert modulePath.split('.')[-1] == key


def test_the_removed_ets_plugin_stays_unregistered():
    # ETSViz was deleted from the repository: an active entry would now answer
    # ModuleNotFoundError, which the catalog reports by name instead of taking
    # the menu down with it.
    assert 'ETSpluginIMASViz' not in RegisteredPlugins


def test_the_solps_plugin_is_out_of_the_package():
    # 11 files, 1 451 lines. It was never registered, and the five modules of it
    # the sweep could import were reachable by nothing: the window its .ui draws
    # comes out of QUiLoader as a bare QWidget standing in for the SOLPSwidget it
    # declares, with the 3 connections to it dropped.
    assert importlib.util.find_spec('imasviz.VizPlugins.viz_solps') is None
    # Asking for a module inside a package that is gone does not answer None --
    # the parent cannot be imported, and that is what says here.
    for modulePath in ('imasviz.VizPlugins.viz_solps.SOLPSplugin',
                       'imasviz.VizPlugins.viz_solps.SOLPSwidget',
                       'imasviz.VizPlugins.viz_solps.src.getIDS',
                       'imasviz.VizPlugins.viz_solps.src.GGDDialog'):
        with pytest.raises(ModuleNotFoundError) as missing:
            importlib.import_module(modulePath)
        assert 'viz_solps' in str(missing.value)
    assert not any('sol' in str(name + where).lower()
                   for name, where in RegisteredPlugins.items())


def test_the_slice_plugin_is_out_of_the_package():
    # The line drew every filled 1D-profile of one IDS at the slice the tree
    # stood on. The user who asked for it reported that it did not work and asked
    # for the line to go, so the gesture behind it went with it rather than stay
    # as code nothing reaches. An active registration would now answer
    # ModuleNotFoundError. The interpolated value at a named instant -- the
    # `plot_slice` tool -- is untouched.
    assert importlib.util.find_spec('imasviz.VizPlugins.viz_slice') is None
    assert not any('slice' in str(name + where).lower()
                   for name, where in RegisteredPlugins.items())


def test_the_slice_gesture_is_out_of_the_core():
    from imasviz.VizAgent.core import McpGuiCore
    assert not hasattr(McpGuiCore, 'plot_slice_all')


def test_the_campaign_trend_plugin_is_out_of_the_package():
    # `VizCampaignTrend` (the *Campagne* line of the application's Plugins
    # menu, with its *Export the report* action) was deleted together with
    # its socle -- the `trend` arithmetic, the `campaign` /
    # `campaign_report` gestures and the `trend_campaign` tool -- rather
    # than left as a registration pointing at a folder that is gone. An
    # active registration would now answer ModuleNotFoundError, and the
    # other reports (plot/case, spectrum, events...) are untouched.
    assert importlib.util.find_spec('imasviz.VizPlugins.viz_campaign_trend') is None
    assert 'VizCampaignTrend' not in RegisteredPlugins
    assert not any('campaigntrend' in str(name + where).lower()
                   or 'campaign_trend' in str(name + where).lower()
                   for name, where in RegisteredPlugins.items())
    with pytest.raises(ModuleNotFoundError) as missing:
        importlib.import_module('imasviz.VizPlugins.viz_campaign_trend.VizCampaignTrend')
    assert 'viz_campaign_trend' in str(missing.value)


def test_the_campaign_trend_gestures_are_out_of_the_core():
    from imasviz.VizAgent.core import McpGuiCore
    from imasviz.VizAgent.tools import TOOLS
    from imasviz.VizAnalysis import methods
    assert not hasattr(McpGuiCore, 'campaign')
    assert not hasattr(McpGuiCore, 'campaign_report')
    assert not hasattr(McpGuiCore, '_writeCampaignReport')
    assert importlib.util.find_spec('imasviz.VizAnalysis.trend') is None
    assert 'trend_campaign' not in {tool['function']['name'] for tool in TOOLS}
    assert 'trend' not in methods.names()


@pytest.mark.parametrize('name', KILLED)
def test_a_plugin_is_no_longer_looked_up_by_name_somewhere_else(name):
    # Every one of these named the registered plugins a second time, by hand,
    # and all of them were wrong about which plugins are registered.
    assert not hasattr(VizPlugin, name)
    assert not hasattr(getRegisteredPlugins, name)


def test_the_menu_is_no_longer_built_by_two_deleted_modules():
    for modulePath in ('imasviz.VizGUI.VizGUICommands.VizMenusManagement'
                       '.QVizPluginsHandler',
                       'imasviz.VizGUI.VizGUICommands.VizMenusManagement'
                       '.QVizPluginsPopUpMenu'):
        assert importlib.util.find_spec(modulePath) is None


# --------------------------------------------------------------------------
# The contract a plugin honours
# --------------------------------------------------------------------------

def test_a_fresh_plugin_declares_nothing():
    """A plugin that declares no scope and no actions is inert: the catalog
    refuses it by name ("it names no SCOPE"), and no other plugin costs its
    line for it."""
    plugin = VizPlugin()
    assert plugin.SCOPE is None
    assert plugin.ACTIONS == ()


def test_a_plugin_with_no_actions_returns_empty_offers():
    from imasviz.VizPlugins.VizPlugin import QVizPluginAction, QVizPluginScope, IDS
    class NoActions(VizPlugin):
        def __init__(self):
            super().__init__()
            self.SCOPE = QVizPluginScope(IDS)
            self.ACTIONS = ()
    plugin = NoActions()
    # offered() returns list(ACTIONS) = []
    from imasviz.VizPlugins.VizPlugin import QVizPluginContext
    assert plugin.offered(QVizPluginContext()) == []


def test_a_plugin_with_actions_offers_them():
    from imasviz.VizPlugins.VizPlugin import (APP, QVizPluginAction,
                                              QVizPluginContext,
                                              QVizPluginScope)
    class OneAction(VizPlugin):
        def _run(self, context): pass
        def __init__(self):
            super().__init__()
            self.SCOPE = QVizPluginScope(APP)
            self.ACTIONS = (QVizPluginAction(0, 'say something', run=self._run),)
    plugin = OneAction()
    offers = plugin.offered(QVizPluginContext(scope=APP))
    assert len(offers) == 1
    assert offers[0].key == 0
    assert offers[0].label == 'say something'
    assert callable(offers[0].run)


def test_the_dead_example_plugins_are_out_of_the_package():
    # The example plugins that spoke the abrogated contract -- tofu, the example
    # plugin, the spectrometer, the simple plot example and the empty gkdb package --
    # were deleted with the contract they used. An active registration would now
    # answer ModuleNotFoundError.
    for spec in ('imasviz.VizPlugins.viz_tofu',
                 'imasviz.VizPlugins.viz_example_plugin',
                 'imasviz.VizPlugins.viz_simple_plot_example',
                 'imasviz.VizPlugins.viz_gkdb'):
        assert importlib.util.find_spec(spec) is None
    for name in ('ToFuPlugin', 'viz_example_plugin', 'viz_spectrometer_plugin',
                 'simplePlotPluginExample'):
        assert name not in RegisteredPlugins
    assert not any('tofu' in str(name + where).lower()
                   or 'spectrometer' in str(name + where).lower()
                   or 'simpleplot' in str(name + where).lower()
                   or 'gkdb' in str(name + where).lower()
                   for name, where in RegisteredPlugins.items())


def test_the_demo_plugin_scripts_are_out_of_the_package():
    # test_imas_viz_plugin.py spoke a package name that never existed;
    # test_plugin.py called the example plugin through the abrogated contract.
    for spec in ('imasviz.VizPlugins.test_imas_viz_plugin',
                 'imasviz.VizExamples.test_plugin'):
        assert importlib.util.find_spec(spec) is None


# Asking for a module inside a package that is gone answers
# ModuleNotFoundError, like the SolPS test pins it.
@pytest.mark.parametrize('modulePath',
                         ('imasviz.VizPlugins.viz_tofu.viz_tofu_plugin',
                          'imasviz.VizPlugins.viz_example_plugin.viz_example_plugin',
                          'imasviz.VizPlugins.viz_simple_plot_example.simplePlotPluginExample'))
def test_a_dead_example_plugin_module_is_gone(modulePath):
    with pytest.raises(ModuleNotFoundError) as missing:
        importlib.import_module(modulePath)
    assert any(name in str(missing.value)
               for name in ('viz_tofu', 'viz_example_plugin',
                            'viz_simple_plot_example'))
