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
"""The count ask is answered by ``element_count``, never by ``quantity_count``.

The field failure of 2026-12-15 on WEST 54924: the user loaded
``magnetics`` and asked the agent how many probes the case holds. The
answer was "one". The data was right in front of it -- the quantities
answer carries ``elements: 130`` per quantity -- but the group's
front-facing number was ``quantity_count: 1``, one *kind* of quantity
(``field/data``), and the model read it as one *probe* among 130.

The fix has the two halves this file pins:

* the group of ``inspect_tree(action="quantities")`` answers
  ``element_count`` -- how many elements its array of structures holds,
  measured on the reference case: ``bpol_probe`` 130, ``flux_loop`` 17
  -- beside ``quantity_count``, which counts the kinds of quantities the
  group carries. The field is at the group level because that is where
  the question is asked: "how many probes" is a question about the array,
  not about its quantity kinds;
* both instruction copies tell the model which count answers the ask:
  the in-app block's STRICT RULES bullet HOW A COUNT IS MADE, and the MCP
  block's point 6. The rule is said in the block, not in a description,
  for the economy test_176 stands on -- and it is said once per copy, as
  test_176 asks of the other shared rules.

What the prompt must NOT carry is a count of its own: test_120 already
refuses a number spelled before a family name in the in-app block, and
the bullet above is written without any -- the count a turn answers comes
from the tool, never from the prompt.
"""

import pytest

from imasviz.VizAgent.tools import SYSTEM_INSTRUCTIONS
from mcp_server.core import McpGuiCore
from mcp_server.tools import INSTRUCTIONS

from conftest import (CASE_DATA_DICTIONARY_VERSION, CASE_URI,
                      case_uri_or_skip)

IDS_NAME = 'magnetics'

# The phrase both copies carry: the shape of the ask the rule answers.
THE_ASK = 'how many probes, channels or loops'


def _plain(text):
    """Collapsed and with the backticks off, as test_147 and test_176 read
    the two copies: they are wrapped for readability and mark a parameter
    name differently, and what is pinned is a sentence."""
    return ' '.join(text.replace('`', '').split()).lower()


@pytest.fixture(scope='module')
def core(qapp, tmp_path_factory):
    """One session of the core, the case opened and `magnetics` loaded --
    the IDS of the field failure, the one that holds both families."""
    if case_uri_or_skip() is None:
        pytest.skip('reference case not reachable: %s' % CASE_URI)
    home = tmp_path_factory.mktemp('countCoreHome')
    patch = pytest.MonkeyPatch()
    patch.setenv('HOME', str(home))
    session = McpGuiCore()
    try:
        session.open_case(CASE_URI, CASE_DATA_DICTIONARY_VERSION)
        session.load_ids(CASE_URI, IDS_NAME, 0)
        yield session, home
    finally:
        patch.undo()


@pytest.mark.case
@pytest.mark.ui
def test_the_groups_answer_element_count_beside_quantity_count(core):
    """The shape of the field failure, measured on the case itself.

    The bpol_probe group of the reference case holds 130 elements of one
    kind of quantity: that is the exact shape the model misread, and the
    exact shape `element_count` now answers at the group level. The flux
    loops answer 17, and a quantity outside any array answers one -- the
    field never crashes on a group without an array to count.
    """
    session, _home = core
    answer = session.list_quantities(CASE_URI, IDS_NAME, 0)
    groups = {g['label']: g for g in answer['groups']}

    probe = groups['bpol_probe']
    assert probe['element_count'] == 130, \
        'the case holds 130 bpol_probe elements'
    assert probe['quantity_count'] == 1, \
        'and one kind of quantity -- the number the field failure read as a probe count'

    loops = groups['flux_loop']
    assert loops['element_count'] == 17
    assert loops['quantity_count'] == 1

    alone = groups['(no array of structures)']
    assert alone['element_count'] == 1, \
        'a quantity outside any array holds one element, and answers one'

    # element_count is the largest elementsOf the group answers, and each
    # quantity carries the elements of its own array beside it.
    for group in answer['groups']:
        assert group['element_count'] == \
            max(q['elements'] for q in group['quantities']), \
            'group %r: the group count is the largest of its quantities' \
            % group['label']
    assert answer['total_quantities'] == 4


def test_the_in_app_block_points_the_count_ask_at_element_count():
    """The STRICT RULES bullet, in the block the panel, viz_web and viz_cli
    all send: the count ask is answered by `element_count`, and the rule
    says what `quantity_count` counts so the misread has nowhere to stand.
    Said once, as test_176 asks of the other shared rules."""
    text = _plain(SYSTEM_INSTRUCTIONS)
    assert 'how a count is made' in text, \
        'the in-app copy lost the count rule'
    assert text.count('how a count is made') == 1, \
        'the count rule is said more than once in the in-app copy'
    assert THE_ASK in text, 'the rule no longer names the ask it answers'
    assert 'element_count' in text and 'quantity_count' in text
    assert ('never by quantity_count, which counts the kinds of quantities '
            'the group carries, not its members' in text), \
        'the rule lost the direction: element_count counts members'


def test_the_mcp_block_points_the_count_ask_at_element_count():
    """The endpoint's copy carries the same direction in its own words --
    point 6, beside the quantities answer it describes. A copy that loses
    the rule is a surface that misreads the count again: the external
    caller is policed by the prompt alone (test_147)."""
    text = _plain(INSTRUCTIONS)
    assert THE_ASK in text, 'the mcp copy no longer names the ask'
    assert 'element_count' in text and 'quantity_count' in text
    assert ('which counts the kinds of quantities the group carries, '
            'not its members' in text), \
        'the mcp rule lost the direction: quantity_count counts kinds'