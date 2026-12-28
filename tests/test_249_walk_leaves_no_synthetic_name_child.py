# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""The walk hangs no `name` child on a leaf any more.

`QVizIDSViewParser.buildLeaf` used to append a synthetic
``<name data_type="STR_0D">`` child carrying the rendered data path to
every leaf it wrote. `QVizDataTreeView.addChildren` recurses over the
shadow tree, so that child was built as a second leaf of its own, and
every quantity of the tree showed a ``name (STR_0D)`` leaf under it
that corresponds to nothing.

The rendered path the child carried -- the data name the view evaluates
against the IDS instance it holds -- now travels on the leaf itself, as
its `dataName` attribute. These tests drive `buildLeaf` on real
dictionary metadata, the way `test_241` does, and need no case.
"""

import xml.etree.ElementTree as ET

from imasviz.VizDataAccess.QVizIDSViewParser import (dataTypeName,
                                                     QVizIDSViewParser)


def buildLeafOnMetadata(childMeta, pathText):
    import imas
    from PySide6.QtCore import QThread

    parser = QVizIDSViewParser.__new__(QVizIDSViewParser)
    QThread.__init__(parser)
    parser.metadataDescents = 0
    parser.indexStack = [0, 0]
    parser.maxStack = [1, 1]
    parser._structureCoordinates = []
    parser._coordinateMetaData = {}
    parser._coordinateAlternatives = {}
    parser.rootMetaData = imas.IDSFactory().distributions().metadata
    parser.sliceSelection = None
    parser.ggd_warning_done = 0
    parent = ET.Element('root')
    parser.buildLeaf(parent, childMeta, None, pathText,
                     2, dataTypeName(childMeta))
    return parent[0]


def test_a_leaf_carries_no_synthetic_name_child():
    import imas
    density = imas.IDSFactory().distributions().metadata[
        'distribution/profiles_2d/density']
    element = buildLeafOnMetadata(density, 'distribution.profiles_2d[i]')
    assert element.find('name') is None
    assert len(element) == 0


def test_a_leaf_carries_its_data_name_as_an_attribute():
    import imas
    density = imas.IDSFactory().distributions().metadata[
        'distribution/profiles_2d/density']
    element = buildLeafOnMetadata(density, 'distribution.profiles_2d[i]')
    # The rendered spelling: the loop placeholder is replaced by the
    # index actually visited (0 in the stack above), brackets kept.
    assert element.get('dataName') == 'distribution.profiles_2d[0].density'
