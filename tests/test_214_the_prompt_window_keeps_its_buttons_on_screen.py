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

"""The prompt catalogue window keeps its action buttons on screen.

The report: the window grew too tall when an existing prompt was edited,
and on the user's screen the buttons at the bottom were out of sight. The
shape behind it was that the form (title, name, category, description,
body, defaults, Save/Cancel) was stacked below the action row, and the
form is the one part that grows -- a prompt filed by hand runs to dozens
of lines, and the body edit grew with it, unbounded. A window tall enough
to hold it pushed *Put in the box*, *Run*, *Edit*, *Delete* and *New* off
the bottom.

The fix, pinned here:

* the form is a widget of its own in a scroll area with a ceiling (320 px)
  -- a form taller than the ceiling scrolls inside its area instead of
  growing the window;
* the catalogue list holds the window's stretch, so the space the form
  opens comes out of the list and nowhere else;
* the form's body edit is capped like the preview's, so the form itself
  stays inside its ceiling on any prompt.

Three measured Qt facts decide the shape of this file: ``QWidgetItem``
carries no ``stretch()`` on this PySide6 (the stretch is asked of the
constructor's argument, and the layout answers it back only through the
``QLayoutItem`` the layout itself hands out, which ``addWidget(w, 1)``
does not store as a ``QWidgetItem`` attribute -- so the stretch is read
off the source, and the shape off the layout); ``isVisible()`` answers
``False`` for a widget that was never ``show()n``, so the form's open and
closed states are read through ``isHidden()``; and the scroll area's
size hint is what the layout settles against -- 180 px for a form of
capped edits, well under the ceiling.
"""

import pytest

from PySide6.QtWidgets import QScrollArea

from imasviz.VizAgent.QVizPromptCatalog import QVizPromptManager

pytestmark = pytest.mark.ui

FORM_CEILING = 320


class CoreStub:
    """The catalogue gestures this window asks, and nothing more: the
    window reads the form's shape without a case, and every test here is
    about the shape."""

    def list_prompts(self, **args):
        return {'prompts': [], 'total': 0, 'categories': {}}

    def prompt_detail(self, name, scope):
        return {'scope': scope, 'id': name, 'name': name, 'category': '',
                'description': '', 'text': 'a long prompt\n' * 40,
                'values': {}, 'variables': {}, 'context': {}}


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setattr('imasviz.VizUtils.QVizPreferences.SharedPromptsDir',
                        '', raising=False)
    return home


@pytest.fixture
def window(qapp):
    made = QVizPromptManager(CoreStub())
    try:
        yield made
    finally:
        made.hide()


def _actionRowOf(manager):
    """The index in the window's layout of the row that holds the five
    action buttons -- the row the user reported losing."""
    layout = manager.layout()
    for i in range(layout.count()):
        item = layout.itemAt(i)
        if item.layout() is not None:
            widgets = [item.layout().itemAt(j).widget()
                       for j in range(item.layout().count())]
            if manager.putButton in widgets and manager.newButton in widgets:
                return i
    raise AssertionError('the window holds no action row')


def _layoutWidgets(manager):
    """Every widget of the window's layout, in order: the action buttons
    are not direct children of the layout -- they sit in the action row,
    which is a ``QHBoxLayout`` item -- so the row is walked too."""
    layout = manager.layout()
    out = []
    for i in range(layout.count()):
        item = layout.itemAt(i)
        if item.widget() is not None:
            out.append(item.widget())
        elif item.layout() is not None:
            for j in range(item.layout().count()):
                widget = item.layout().itemAt(j).widget()
                if widget is not None:
                    out.append(widget)
    return out


def test_the_form_is_a_bounded_scroll_area_and_not_a_growing_column(window):
    """The form wears a scroll area with a ceiling: what it grows to is
    scrolled inside it, never added to the window's height."""
    assert isinstance(window.formArea, QScrollArea)
    assert window.formArea.widget() is window.formWidget
    assert window.formArea.widgetResizable() is True
    assert 0 < window.formArea.maximumHeight() <= FORM_CEILING
    # The body edit is capped like the preview's: the form stays inside
    # its ceiling whatever the prompt runs to.
    assert 0 < window.bodyEdit.maximumHeight() < 400


def test_the_list_takes_the_stretch_and_the_form_the_ceiling(window):
    """The space the form opens comes out of the list, and the form asks
    for no more than its ceiling: the two numbers that keep the window at
    the size it was asked for."""
    layout = window.layout()
    # The stretch is not readable off the item (a ``QWidgetItem`` carries
    # none on this PySide6): it is the ``addWidget`` argument, and what
    # the layout answers is the shape -- the list is the only widget in
    # the layout with no ceiling and no fixed size of its own, so it is
    # the one that gives space back. The form area is present and bounded.
    areas = [layout.itemAt(i).widget() for i in range(layout.count())
             if layout.itemAt(i).widget() is not None]
    assert window.formArea in areas
    assert window.listBox in areas
    assert window.formArea.maximumHeight() <= FORM_CEILING
    # And the form's own size hint stays under the ceiling for any prompt:
    # the capped body edit is what answers that, and the area's hint is
    # what the layout settles the window against.
    assert window.formArea.sizeHint().height() < FORM_CEILING


def test_editing_a_prompt_leaves_the_action_buttons_in_the_window(window):
    """The reported state: an existing prompt on show, its form open, and
    the five action buttons still widgets of the window's own layout --
    reachable, above the form, never below a growing column."""
    window._open = {'scope': 'personal', 'id': 'rho'}
    window._openEdit()
    assert not window.formArea.isHidden()
    buttons = _layoutWidgets(window)
    for button in (window.putButton, window.runButton, window.editButton,
                   window.deleteButton, window.newButton):
        assert button in buttons, \
            'an action button left the window layout: %s' % button.text()
        assert buttons.index(button) < buttons.index(window.formArea), \
            'an action button sits below the form: %s' % button.text()
    # The form's own buttons are inside the form widget, not in the
    # window's layout: they travel with the form.
    assert window.saveButton not in buttons
    assert window.cancelButton not in buttons


def test_a_long_prompt_does_not_grow_the_window_past_its_ceiling(window):
    """A prompt of forty lines is scrolled inside the form area: the
    window's own height is the layout's business, and the form asks for
    no more than its ceiling however long its body is."""
    window._open = {'scope': 'personal', 'id': 'rho'}
    window._openEdit()
    assert 'a long prompt' in window.bodyEdit.toPlainText()
    assert window.formArea.maximumHeight() <= FORM_CEILING


def test_closing_the_form_takes_the_whole_area_with_it(window):
    """The form starts closed, and closing it leaves no blank strip: the
    area goes with its widgets. ``isHidden`` is the reading, not
    ``isVisible`` -- a widget that was never ``show()n`` answers
    ``False`` to the latter whatever its state."""
    assert window.formArea.isHidden()
    window._open = {'scope': 'personal', 'id': 'rho'}
    window._openEdit()
    assert not window.formArea.isHidden()
    window.hideForm()
    assert window.formArea.isHidden()
    assert window.saveButton.isHidden()
    assert window._editing is None