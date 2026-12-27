# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The empty nodes of the tree are readable in the dark theme, and stay quiet.

The report: in the dark theme the empty IDS read as black on the dark tree
ground (``#181d22``) -- about 1.2:1 -- so they were not discreet, they were
invisible. The filled nodes already answer for that ground through
``QVizTreeNode._dataColourForTheme``, which paints the stock blue with the
accent (``#5fd4e4``) in the dark. The empty nodes now answer through
``_noDataColourForTheme``:

* the light theme keeps ``GlobalColors.BLACK`` (``#000000``) -- nothing
  about the light tree changes;
* the dark theme wears the palette's ``ink-faint`` (``#8494a0``) -- about
  4.5:1 on the ground, readable, and well under the accent the filled
  nodes wear, so an empty IDS still reads as quieter than a filled one.
"""

import pytest

from imasviz.VizGUI.VizGuiCustomization import QVizStyle
from imasviz.VizGUI.VizTreeView.QVizTreeNode import QVizTreeNode
from imasviz.VizUtils import QVizPreferences

pytestmark = pytest.mark.ui


@pytest.fixture(params=['dark', 'light'])
def theme(request):
    """The theme in force for one test, restored afterwards."""
    before_theme = QVizPreferences.Theme
    QVizPreferences.Theme = request.param
    try:
        yield request.param
    finally:
        QVizPreferences.Theme = before_theme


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


@pytest.mark.parametrize('style', ['ids', 'when_not', 'aos_not'])
def test_an_empty_node_is_black_in_light_and_faint_in_dark(
        qapp, theme, style):
    """The three paths that paint a node holding no data answer the same
    theme rule: black in the light theme, ``ink-faint`` in the dark."""
    node = _node(isIDSRoot=1, isSignal=1)
    if style == 'ids':
        node.setStyleForIDS(False)
    elif style == 'when_not':
        node.setStyleForWhenNotContainingData()
    else:
        node.setStyleForAOSNotContainingData()
    if theme == 'dark':
        assert node.foreground(0).color().name() == '#8494a0'
        assert node.foreground(0).color().name() == \
            QVizStyle.TOKENS['dark']['ink-faint']
    else:
        assert node.foreground(0).color().name() == '#000000'


def test_the_faint_colour_stays_quieter_than_the_accent(qapp, theme):
    """The point of the choice: readable, but not as loud as a filled node.

    Both colours are read off the dark palette and measured against the
    tree ground (``surface``): ``ink-faint`` answers above the WCAG 4.5
    floor and below the accent, so an empty IDS is seen and stays discreet.
    """
    if theme != 'dark':
        pytest.skip('the discreetness question is a dark-theme one')
    ground = QVizStyle.TOKENS['dark']['surface']

    def ratio(hex_colour):
        def luminance(h):
            rgb = [int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
            rgb = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
                   for c in rgb]
            return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
        hi, lo = sorted((luminance(hex_colour), luminance(ground)),
                        reverse=True)
        return (hi + 0.05) / (lo + 0.05)

    faint = ratio(QVizStyle.TOKENS['dark']['ink-faint'])
    accent = ratio(QVizStyle.TOKENS['dark']['accent'])
    assert faint >= 4.5, 'an empty IDS must stay readable: %.2f' % faint
    assert faint < accent, 'an empty IDS must stay quieter than a filled one'
