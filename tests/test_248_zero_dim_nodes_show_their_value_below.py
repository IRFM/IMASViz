# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""A 0D leaf shows its name and its data type; its value lives one level below.

The label a leaf used to carry was ``name=value=path`` plus the units and
data-type suffix -- ``major_radius=1.7=equilibrium.ids_properties/...
[m] (FLT_0D)``. For a scalar that is unreadable at a glance. A 0D node
now answers its name and its type -- ``major_radius (FLT_0D)`` -- like a
field of rank >= 1, with no units and no path; the value the walk read is
an ordinary ``value=...`` child, first among the note children the
builder appends.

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
    element.set('dataName', 'equilibrium.' + name)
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
    element.set('dataName', 'equilibrium.' + name)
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


def test_a_zero_dim_leaf_shows_its_name_and_its_data_type(qtbot):
    node = _build(qtbot, _leaf('major_radius', '1.7', 'FLT_0D',
                               units='m'))
    # The type, not the units: a 0D label carries no units.
    assert node.text(0) == 'major_radius (FLT_0D)'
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
    assert node.text(0) == 'provider (STR_0D)'
    assert node.childCount() == 1
    assert node.child(0).text(0) == 'value=' + value


def test_a_zero_dim_leaf_carries_its_data_name(qtbot):
    # `addNewNode` reads the data name off the element itself; a leaf with
    # no `dataName` attribute carries none.
    node = _build(qtbot, _leaf('major_radius', '1.7', 'FLT_0D'),
                  itemDataDict={'dataName': 'equilibrium.major_radius'})
    assert node.getDataName() == 'equilibrium.major_radius'
    node = _build(qtbot, _leaf('major_radius', '1.7', 'FLT_0D'))
    assert node.getDataName() is None


def test_a_leaf_adds_no_synthetic_name_leaf(qtbot):
    # The whole view is built by `addChildren` recursing over the shadow
    # tree, so a child left on a leaf is a leaf of the tree: the walk used
    # to hang a synthetic `name` (STR_0D) child on every leaf, and the tree
    # showed it as `name (STR_0D)` under every quantity. `buildLeaf` no
    # longer writes one, and the leaf is left with only its `value=` child.
    node = _build(qtbot, _leaf('major_radius', '1.7', 'FLT_0D'))
    assert node.childCount() == 1
    assert node.child(0).text(0) == 'value=1.7'


def test_a_rank_one_leaf_keeps_its_value_and_path_in_the_label(qtbot):
    node = _build(qtbot, _arrayLeaf('time', 'FLT_1D', units='s'))
    assert node.text(0) == 'time=equilibrium.time [s] (FLT_1D)'
    assert node.childCount() == 0


def test_an_int_zero_dim_leaf_shows_its_name_and_its_data_type(qtbot):
    node = _build(qtbot, _leaf('n_r', '4', 'INT_0D'))
    assert node.text(0) == 'n_r (INT_0D)'
    assert node.child(0).text(0) == 'value=4'
