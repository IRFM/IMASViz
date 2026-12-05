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

"""A report page says what the data dictionary says a quantity is.

A page of statistics names a quantity and gives numbers under it. The reader
who does not know the quantity -- the physicist who opened a report of an IDS
they never browse -- still has to know what it is, in which unit, and whether
the dictionary still allows it to be used. Those three words are the three the
*Node Documentation* panel shows when the tree is clicked, and the three a
report row now carries under each of the three ``generate_report`` scopes:
``plot``, ``case_loaded`` and ``case_ids``.

What this file pins, without a case under it:

* the three words are read off the node, the same way the panel reads them --
  one spelling, so a page and the panel cannot disagree about what a quantity
  is (``test_41`` pins the panel, this pins the page against the same source);
* a node that answers nothing is an empty description, not an invented one:
  a missing getter, a getter that raises, a getter that answers ``None`` or a
  number -- all of them leave the field empty;
* the lifecycle status is printed **only** when the dictionary names one. On
  the reference case's ``equilibrium`` occurrence 0, 94 of the 7203 dictionary
  elements carry a status (56 ``obsolescent``, 38 ``alpha``); printing a blank
  for the other 7109 would read as the dictionary vouching for the quantity,
  which is the opposite of what an unstated status means;
* a description is escaped like any other word on the page, and a row with
  nothing to say carries no note at all.
"""

from imasviz.VizAgent.core import McpGuiCore
from imasviz.VizGUI.VizWidgets.VizNodeDocumentation.QVizNodeFacts \
    import QVizNodeFacts

from support.fakes import FakeDocItem

# A quantity the dictionary describes, in the shape the tree leaves it: a
# structure holds no values, so the panel's facts can be asked of it without
# reading a case.
PSI = dict(dataName='equilibrium.time_slice[0].profiles_1d.psi',
           documentation='Poloidal flux', units='Wb',
           lifecycleStatus='obsolescent', dataType='structure')


def test_the_three_words_come_off_the_dictionary():
    """Documentation, units, status -- in that order, off the node."""
    node = FakeDocItem(**PSI)
    assert McpGuiCore._nodeDescription(node) == ('Poloidal flux', 'Wb',
                                                 'obsolescent')


def test_a_dictionary_that_says_nothing_leaves_nothing_to_say():
    """Every hole the dictionary leaves is an empty field, never a guess.

    A quantity with no status is the usual case, and a quantity with no
    documentation is the ``ids_properties`` half of it. A node that has no
    such getter at all, one whose getter raises, and one whose getter answers
    ``None`` or a number rather than a word, all answer the same empty field:
    a report of three hundred curves must not die on the one node whose
    answer this PySide6 hands back as something unexpected.
    """
    node = FakeDocItem(documentation='', units='m', dataType='structure')
    assert McpGuiCore._nodeDescription(node) == ('', 'm', '')

    class Silent:
        """No getter at all."""

    assert McpGuiCore._nodeDescription(Silent()) == ('', '', '')

    class Unreadable:
        def getDocumentation(self):
            raise RuntimeError('Cannot lazy load the requested data')

        def getUnits(self):
            return None

        def getData(self):
            return None

    assert McpGuiCore._nodeDescription(Unreadable()) == ('', '', '')

    class NotWords:
        def getDocumentation(self):
            return 42

        def getUnits(self):
            return ['m']

        def getData(self):
            return {'lifecycle_status': 'alpha'}

    assert McpGuiCore._nodeDescription(NotWords()) == ('', '', 'alpha')


def test_the_page_asks_the_panel_the_same_three_words():
    """One source for both surfaces.

    ``QVizNodeFacts`` is what the *Node Documentation* panel draws; the report
    takes its three fields off the same node through the same lookups. Pinned
    against the panel's own attributes rather than a copy of them, so the day
    one of the two changes its reading, the other is caught.
    """
    for kwargs in (PSI,
                   dict(documentation='Generic time', units='s',
                        dataType='structure'),
                   dict(documentation='', units='', dataType='structure')):
        node = FakeDocItem(**kwargs)
        facts = QVizNodeFacts(node)
        assert McpGuiCore._nodeDescription(node) == (facts.documentation,
                                                     facts.units,
                                                     facts.status or '')


def test_a_status_is_said_in_its_own_shape_and_a_documentation_escaped():
    """The wording the two report writers share.

    The status is a note about the *name*, not a measurement, so it goes in
    italics; a documentation is free text from the dictionary and is escaped
    like any other word on a self-contained page.
    """
    assert McpGuiCore._descriptionHtml('Poloidal flux', '') == 'Poloidal flux'
    assert McpGuiCore._descriptionHtml('', 'alpha') == \
        '<span class="st">alpha</span>'
    assert McpGuiCore._descriptionHtml('Boundary LCFS', 'obsolescent') == \
        'Boundary LCFS <span class="st">obsolescent</span>'
    assert McpGuiCore._descriptionHtml('', '') == ''
    assert McpGuiCore._descriptionHtml('a < b & c > d', '') == \
        'a &lt; b &amp; c &gt; d'


def _stats():
    """The statistics one drawn curve answers, enough for a row."""
    return {'n': 49, 'x0': 0.0, 'x1': 4.8, 'min': -1.0, 'max': 1.0,
            'mean': 0.0, 'std': 0.5, 'nan': 0, 'inf': 0}


def test_a_curve_row_carries_the_words_under_its_path(tmp_path):
    """``_writeReport``: the units in a column, the sentence under the path.

    The note sits under the path rather than in a column of its own -- the
    sentence is long and the page carries eleven numbers the reader came for.
    A row whose dictionary says nothing prints no note: the blank is not the
    page claiming the quantity is undocumented.
    """
    page = tmp_path / 'curve.html'
    McpGuiCore()._writeReport(
        str(page), 'Curves', 'a case', None,
        [('equilibrium.time_slice[0].profiles_1d.psi', _stats(),
          ('Poloidal flux', 'Wb', 'obsolescent')),
         ('equilibrium.time', _stats(), ('Generic time', 's', '')),
         ('equilibrium.time_slice[0].gap', _stats(), ('', '', ''))])
    with open(str(page), encoding='utf-8') as file:
        html = file.read()

    assert '<th>units</th>' in html, 'the page gives no units column'
    assert ('<td class="q">equilibrium.time<div class="doc">Generic time'
            '</div></td><td class="s">s</td>') in html, \
        'the clock row does not carry its description and its unit'
    assert ('profiles_1d.psi<div class="doc">Poloidal flux '
            '<span class="st">obsolescent</span></div>') in html, \
        'the status of a named quantity is not on the page'
    assert html.count('class="doc"') == 2, \
        'a quantity the dictionary says nothing about printed a note anyway'


def test_the_inventory_names_the_documentation_of_every_signal(tmp_path):
    """``_writeIdsReport``: the same three words beside a listed signal.

    The inventory lists the signals the tree carries as available, and a list
    of names is only readable when it says what each name is. One column, so
    the two pages describe a leaf in the same words.
    """
    page = tmp_path / 'ids.html'
    McpGuiCore()._writeIdsReport(
        str(page), 'The case', 'west 54924',
        [{'name': 'equilibrium', 'held': [0], 'loaded': [0],
          'state': 'loaded'}],
        [{'ids': 'equilibrium', 'occurrence': 0, 'properties': [],
          'propertiesNote': '',
          'signals': [
              {'data_name': 'equilibrium.time_slice[0].profiles_1d.psi',
               'data_type': 'FLT_1D', 'units': 'Wb',
               'documentation': 'Poloidal flux', 'status': 'obsolescent'},
              {'data_name': 'equilibrium.time', 'data_type': 'FLT_1D',
               'units': 's', 'documentation': 'Generic time', 'status': ''},
          ]}])
    with open(str(page), encoding='utf-8') as file:
        html = file.read()

    assert '<th>documentation</th>' in html, 'the list names no description'
    assert ('<td class="q">equilibrium.time_slice[0].profiles_1d.psi</td>'
            '<td>FLT_1D</td><td>Wb</td>'
            '<td>Poloidal flux <span class="st">obsolescent</span></td>') \
        in html, 'a signal is listed without what the dictionary says it is'
    assert '<td>Generic time</td>' in html, \
        'a signal with no status printed one anyway'
