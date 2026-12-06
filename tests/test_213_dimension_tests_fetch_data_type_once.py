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
"""The dimension tests fetch data_type once, not once per comparison.

§6.8 profiled the all-load walk and found `getDataType` the top self-time
item -- 21,744,970 calls for a single load, 11% of the profiled self time.
The cause was the is* family: `is0D` compared `getDataType()` against seven
type names with `or`, `is1D` against seven, `is2D` against six, so one
`is0D()` made up to seven calls to a method that is itself only a
`dict.get`. `updateStyle` and the walk call those tests ~1.5M times each.

The fix fetches `data_type` once and tests membership in a module-level
`frozenset`. Two things are pinned here: that each test still answers True
for exactly the type names its `or` chain named and False for the rest, and
that each now makes one `getDataType()` call instead of six to eight.
"""

import pytest

from imasviz.VizGUI.VizTreeView.QVizTreeNode import QVizTreeNode

#: Every type name the dictionary uses for a leaf, plus the structure kinds,
#: the string type the 0D chain never named, and None (a node built without
#: a data_type). The dimension tests must agree with their name sets over all
#: of them -- a name mis-transcribed into the frozenset shows up here.
ALL_TYPES = (
    'FLT_0D', 'INT_0D', 'STR_0D', 'CPX_0D',
    'flt_type', 'int_type', 'str_type', 'cpx_type',
    'FLT_1D', 'INT_1D', 'STR_1D', 'CPX_1D',
    'flt_1d_type', 'int_1d_type', 'cplx_1d_type',
    'FLT_2D', 'INT_2D', 'CPX_2D',
    'flt_2d_type', 'int_2d_type', 'cplx_2d_type',
    'structure', 'struct_array', None)

#: The names each test answers True for -- transcribed from the `or` chains
#: this replaces. is0D names cpx_type but not str_type; the numeric variants
#: drop the string rank of their dimension.
TRUE_FOR = {
    'is0D': ('FLT_0D', 'INT_0D', 'STR_0D', 'flt_type', 'int_type',
             'CPX_0D', 'cpx_type'),
    'is1D': ('FLT_1D', 'INT_1D', 'STR_1D', 'flt_1d_type', 'int_1d_type',
             'CPX_1D', 'cplx_1d_type'),
    'is2D': ('FLT_2D', 'INT_2D', 'flt_2d_type', 'int_2d_type',
             'CPX_2D', 'cplx_2d_type'),
    'is0DAndNumeric': ('FLT_0D', 'INT_0D', 'flt_type', 'int_type',
                       'CPX_0D', 'cpx_type'),
    'is1DAndNumeric': ('FLT_1D', 'INT_1D', 'flt_1d_type', 'int_1d_type',
                       'CPX_1D', 'cplx_1d_type'),
}


def _nodeWithDataType(data_type):
    """A bare QVizTreeNode whose infoDict carries `data_type`."""
    node = QVizTreeNode()
    node.infoDict['data_type'] = data_type
    return node


@pytest.mark.parametrize('method', sorted(TRUE_FOR))
def test_each_dimension_test_is_true_for_exactly_its_names(qapp, method):
    """The frozenset answers what the or-chain answered, for every name.

    The answer must be True for exactly the names the `or` chain it replaces
    named, and False for every other name in ALL_TYPES -- so a type dropped
    from or mis-spelled in the frozenset fails here rather than silently
    changing what the tree treats as a 0D, 1D or 2D leaf.
    """
    names = TRUE_FOR[method]
    for data_type in ALL_TYPES:
        node = _nodeWithDataType(data_type)
        answer = getattr(node, method)()
        assert answer == (data_type in names), \
            '%s answered %r for data_type %r, expected %r' % (
                method, answer, data_type, data_type in names)


@pytest.mark.parametrize('method', sorted(TRUE_FOR))
def test_each_dimension_test_fetches_data_type_once(qapp, method):
    """The point of the chantier: one getDataType call, not six to eight.

    The old is0D made up to seven calls (one per `or` comparison); the
    is0DAndNumeric made eight (is0D's seven plus its own). Each now fetches
    data_type once and tests membership, which is what takes the 21.7M calls
    of §6.8 down to their one-call floor.
    """
    node = _nodeWithDataType('FLT_0D')
    calls = []
    original = node.getDataType

    def counting():
        calls.append(method)
        return original()

    node.getDataType = counting
    getattr(node, method)()
    assert len(calls) == 1, \
        '%s made %d getDataType calls, expected 1' % (method, len(calls))