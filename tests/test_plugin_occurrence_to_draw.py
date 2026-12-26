# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""Which occurrence one equilibrium line draws, on stubs.

The three equilibrium plugins used to read occurrence 0 whatever the line
was offered on. The order is now: the answer a session or a tool call
already gave, then the occurrence of the node the line was clicked on,
then the first occurrence the case holds -- and an occurrence the case
does not hold is refused by name, listing what it answers.
"""

import pytest

from imasviz.VizPlugins.VizPlugin import (QVizPluginAnswers,
                                          QVizPluginContext,
                                          occurrenceToDraw)


class _Occurrences:
    def __init__(self, held):
        self.held = held

    def occurrencesOf(self, idsName):
        return list(self.held)


class _View:
    def __init__(self, held):
        self.occurrences = _Occurrences(held)


class _Node:
    def __init__(self, occurrence):
        self._occurrence = occurrence

    def getOccurrence(self):
        return self._occurrence


def _context(held, node=None, answers=None):
    return QVizPluginContext(view=_View(held), node=node, answers=answers)


def test_answers_win_over_the_clicked_node():
    context = _context([0, 1, 2], node=_Node(1),
                       answers=QVizPluginAnswers(occurrence=2))
    assert occurrenceToDraw(context, 'equilibrium') == 2


def test_the_clicked_node_occurrence_is_drawn():
    context = _context([0, 1, 2], node=_Node(1))
    assert occurrenceToDraw(context, 'equilibrium') == 1


def test_a_root_carrying_no_occurrence_takes_the_first_held():
    context = _context([1, 2], node=_Node(None))
    assert occurrenceToDraw(context, 'equilibrium') == 1


def test_an_answer_with_no_occurrence_falls_through_to_the_node():
    context = _context([0, 1], node=_Node(1),
                       answers=QVizPluginAnswers(occurrence=None))
    assert occurrenceToDraw(context, 'equilibrium') == 1


def test_an_occurrence_the_case_does_not_hold_is_refused_by_name():
    context = _context([0, 1], answers=QVizPluginAnswers(occurrence=99))
    with pytest.raises(ValueError) as raised:
        occurrenceToDraw(context, 'equilibrium')
    assert 'holds no occurrence 99' in str(raised.value)
    assert '0 and 1' in str(raised.value)


def test_a_clicked_occurrence_the_case_does_not_hold_is_refused():
    context = _context([0, 1], node=_Node(3))
    with pytest.raises(ValueError) as raised:
        occurrenceToDraw(context, 'equilibrium')
    assert 'holds no occurrence 3' in str(raised.value)


def test_a_case_holding_no_occurrence_is_refused():
    with pytest.raises(ValueError) as raised:
        occurrenceToDraw(_context([]), 'equilibrium')
    assert 'holds no occurrence of the equilibrium IDS' in str(raised.value)


def test_no_view_is_refused_by_name():
    with pytest.raises(ValueError) as raised:
        occurrenceToDraw(QVizPluginContext(view=None), 'equilibrium')
    assert 'without a shot view' in str(raised.value)
