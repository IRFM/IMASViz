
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
"""A 0D leaf shows its name alone; its value lives one level below.

The label a leaf used to carry was ``name=value=path`` plus the units and
data-type suffix -- ``major_radius=1.7=equilibrium.ids_properties/...
[m] (FLT_0D)``. For a scalar that is unreadable at a glance. A 0D node
now answers its bare name, and the value the walk read is an ordinary
``value=...`` child, first among the note children the builder appends.
Nodes of rank 1 and above are untouched, as is the synthetic ``name``
child the walk hangs on every leaf -- it carries no ``content``
attribute, so it keeps its current label.

These tests drive `QVizDataTreeViewBuilder.build_nodes` on elements
spelled the way `QVizIDSViewParser.buildLeaf` spells them, with a
skeleton filled set that names none of the test families so the style
read -- which has nothing to do with the label -- is skipped. No case
is needed.
"""

import xml.etree.ElementTree as ET

import pytest
from PySide6.QtWidgets import QTreeWidget

from imasviz.VizGUI.VizTreeView.QVizDataTreeViewBuilder import \
    QVizDataTreeViewBuilder
from imasviz.VizGUI.VizTreeView.QVizTreeNode import QVizTreeNode


class _RootOccurrence:
    idsRef = None


class _TreeView:
    uri = 'test://0d-label'


def _leaf(name, value, data_type, **attributes):
    """A shadow-tree leaf as `buildLeaf` writes a 0D one."""
    element = ET.Element(name + '=' + value)
    element.text = 'equilibrium.' + name
    element.set('content', value)
    element.set('name', name)
    element.set('data_type', data_type)
    element.set('parametrizedPath', 'equilibrium.' + name)
    for key, given in attributes.items():
        element.set(key, given)
    return element


def _arrayLeaf(name, data_type, **attributes):
    """A shadow-tree leaf as `buildLeaf` writes a leaf of rank >= 1."""
    element = ET.Element(name)
    element.text = 'equilibrium.' + name
    element.set('name', name)
    element.set('data_type', data_type)
    element.set('parametrizedPath', 'equilibrium.' + name)
    for key, given in attributes.items():
        element.set(key, given)
    return element


_KEPT = []


def _build(qtbot, element, itemDataDict=None, path=None):
    parent = QTreeWidget()
    qtbot.addWidget(parent)
    _KEPT.append(parent)
    builder = QVizDataTreeViewBuilder()
    # The style read has nothing to do with the label. With a skeleton
    # filled set that names none of the test families, `_skipReadFor`
    # leaves the read alone entirely.
    builder.skeletonFilled = set()
    return builder.build_nodes(
        _TreeView(), element, parent,
        itemDataDict if itemDataDict is not None else {}, QVizTreeNode(),
        path if path is not None else 'equilibrium/' + element.get('name'),
        _RootOccurrence())


def test_a_zero_dim_leaf_shows_its_name_alone(qtbot):
    node = _build(qtbot, _leaf('major_radius', '1.7', 'FLT_0D',
                               units='m'))
    assert node.text(0) == 'major_radius'
    assert node.infoDict['0D_content'] == '1.7'


def test_the_value_is_the_first_child_of_a_zero_dim_leaf(qtbot):
    # `buildNamedDataElement` -- called by `addNewNode` before `build_nodes`
    # -- copies `documentation` from the element into `itemDataDict`, which
    # is what `addQtNodes` reads; hand it here what that call would.
    node = _build(qtbot, _leaf('major_radius', '1.7', 'FLT_0D',
                               documentation='The major radius.'),
                  itemDataDict={'documentation': 'The major radius.'})
    assert node.child(0).text(0) == 'value=1.7'
    # The documentation note keeps its place after the value child.
    assert node.child(1).text(0) == 'documentation= The major radius.'


@pytest.mark.parametrize('value', ['', '0'])
def test_a_zero_dim_leaf_always_has_a_value_child(qtbot, value):
    node = _build(qtbot, _leaf('provider', value, 'STR_0D'))
    assert node.childCount() == 1
    assert node.child(0).text(0) == 'value=' + value


def test_the_synthetic_name_child_keeps_its_label(qtbot):
    element = _leaf('major_radius', '1.7', 'FLT_0D')
    nameNode = ET.SubElement(element, 'name')
    nameNode.set('data_type', 'STR_0D')
    nameNode.text = 'equilibrium.major_radius'
    # As `buildNamedDataElement` would have left it on `itemDataDict`:
    # a 0D node with no data name, whose style is settled without a read.
    # The `name` child carries no `name` attribute of its own.
    node = _build(qtbot, nameNode, itemDataDict={'data_type': 'STR_0D'},
                  path='equilibrium/major_radius/name')
    assert node.text(0) == 'name (STR_0D)'
    assert node.childCount() == 0


def test_a_rank_one_leaf_keeps_its_value_and_path_in_the_label(qtbot):
    node = _build(qtbot, _arrayLeaf('time', 'FLT_1D', units='s'))
    assert node.text(0) == 'time=equilibrium.time [s] (FLT_1D)'
    assert node.childCount() == 0


def test_an_int_zero_dim_leaf_uses_the_plain_name(qtbot):
    node = _build(qtbot, _leaf('n_r', '4', 'INT_0D'))
    assert node.text(0) == 'n_r'
    assert node.child(0).text(0) == 'value=4'
