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

"""The dark theme drops the bold of the IDS nodes; the light theme keeps it.

The report: in the dark theme the IDS read as blue *and* bold, and the bold
made them harder to read. The blue is ``ColorOfNodesContainingData``,
``#0000ff`` by default, which sits at about 2:1 against the dark tree ground
(``#181d22``) -- against about 8.6:1 on the white of the light theme -- and the
bold only made the clash worse.

What the dark theme drops, and what it keeps, is a decision asked of the node
(``QVizTreeNode._boldSuppressedByTheme``) and of the theme (``QVizStyle.name``):

* the **IDS root** and the **occurrence entry** -- the two kinds of node that
  read as "the IDS" in the shot view -- lose their bold in the dark theme and
  keep it in the light one;
* a **dynamic leaf** (and a structure node) keeps its bold in both themes: the
  suppression only ever answers for a node that names the IDS.

And the colour follows the same ground, by the node's own rule
(``QVizTreeNode._dataColourForTheme``): the dark theme paints the **stock** blue
with its accent (``#5fd4e4``) -- the contrast is the same wherever the blue
sits, so leaves and structures wear it too -- while a colour chosen by hand
(``Colour_of_data_nodes_containing_data=``) is respected in both themes. The
light theme wears the blue, which answers about 8.6:1 on white.
"""

import pytest

from PySide6.QtGui import QBrush, QColor

from imasviz.VizGUI.VizGuiCustomization import QVizStyle
from imasviz.VizGUI.VizTreeView.QVizTreeNode import QVizTreeNode
from imasviz.VizUtils import GlobalColors, QVizPreferences

pytestmark = pytest.mark.ui


@pytest.fixture(params=['dark', 'light'])
def theme(request):
    """The theme in force for one test, and the node colour the styling reads.

    ``ColorOfNodesContainingData`` is ``None`` until ``build()`` has run, and
    ``setForeground(0, None)`` raises -- so the colour is named here the way a
    real session has it, and both attributes go back the way they were.
    """
    before_theme = QVizPreferences.Theme
    before_colour = QVizPreferences.ColorOfNodesContainingData
    QVizPreferences.Theme = request.param
    QVizPreferences.ColorOfNodesContainingData = GlobalColors.BLUE
    try:
        yield request.param
    finally:
        QVizPreferences.Theme = before_theme
        QVizPreferences.ColorOfNodesContainingData = before_colour


def _node(**info):
    """A bare tree node carrying only what the styling asks of it."""
    node = QVizTreeNode()
    node.infoDict = dict(info)
    return node


def test_the_theme_is_what_the_styling_asks(qapp, monkeypatch):
    """The pin under the pin: ``QVizStyle.name`` reads the theme the styling
    consults, so a test that sets ``QVizPreferences.Theme`` moves the answer."""
    monkeypatch.setattr(QVizPreferences, 'Theme', 'dark')
    assert QVizStyle.name() == 'dark'
    monkeypatch.setattr(QVizPreferences, 'Theme', 'light')
    assert QVizStyle.name() == 'light'


def test_the_ids_root_loses_its_bold_only_in_the_dark(qapp, theme):
    node = _node(isIDSRoot=1)
    node.setStyleForIDS(True)
    if theme == 'dark':
        assert node.font(0).bold() is False
    else:
        assert node.font(0).bold() is True


def test_the_occurrence_entry_loses_its_bold_only_in_the_dark(qapp, theme):
    node = _node(isSignal=1)
    node.setOccurrenceEntry(True)
    node.setStyleWhenContainingData()
    if theme == 'dark':
        assert node.font(0).bold() is False
    else:
        assert node.font(0).bold() is True


def test_a_dynamic_leaf_keeps_its_bold_in_both_themes(qapp, theme):
    """The suppression is for the nodes that name the IDS, and a leaf is not
    one: its bold is the signal that its array varies, in either theme."""
    node = _node(isSignal=1)
    node.setStyleWhenContainingData()
    assert node.font(0).bold() is True


def test_a_static_node_is_not_bold_in_either_theme(qapp, theme):
    """The bold was never on a node that holds no varying data: the dark theme
    drops nothing here, and the light theme adds nothing."""
    node = _node(isSignal=1, isStatic=1)
    node.setStyleWhenContainingData()
    assert node.font(0).bold() is False


def test_the_stock_blue_wears_the_accent_only_in_the_dark(qapp, theme):
    """The colour rule (``_dataColourForTheme``): the dark theme paints the
    stock blue with its accent -- about 2:1 against the dark ground for the
    blue, about 9.6:1 for the accent -- and the light theme wears the blue."""
    node = _node(isIDSRoot=1)
    node.setStyleForIDS(True)
    if theme == 'dark':
        assert node.foreground(0).color().name() == '#5fd4e4'
    else:
        assert node.foreground(0).color().name() == '#0000ff'


def test_a_leaf_wears_the_accent_too_in_the_dark(qapp, theme):
    """The contrast is the same wherever the blue sits: the rule is about the
    colour, not the kind of node, so a leaf wears the accent in the dark."""
    node = _node(isSignal=1)
    node.setStyleWhenContainingData()
    if theme == 'dark':
        assert node.foreground(0).color().name() == '#5fd4e4'
    else:
        assert node.foreground(0).color().name() == '#0000ff'


def test_a_chosen_colour_is_respected_in_both_themes(qapp, theme, monkeypatch):
    """The theme replaces the stock blue and nothing else: a colour chosen by
    hand (``Colour_of_data_nodes_containing_data=``) is what the node wears,
    in either theme -- the accent is the answer for the stock blue, not an
    override of the preference."""
    monkeypatch.setattr(QVizPreferences, 'ColorOfNodesContainingData',
                        QBrush(QColor('#ff8800')))
    node = _node(isIDSRoot=1)
    node.setStyleForIDS(True)
    assert node.foreground(0).color().name() == '#ff8800'