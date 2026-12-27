# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The *Transform curve* sub-menu and the strip that says what a hand left.

``test_181`` pins the affine itself -- kept beside the values a trace read,
composed in the order the hand asked, written to a session and put back. What
it cannot pin is the hand at the window: the right-click sub-menu that asks
for a factor, an offset or a reference, and the strip under the figure that
says which curves a hand dressed and offers the way back off each of them.
Both answer through the same `transformOf` / `setTransform` / `clearTransform`
the agent's tools use, so a gesture asked here is a gesture asked anywhere.
"""

import numpy as np
import pyqtgraph as pg
import pytest
from PySide6.QtWidgets import QDialog, QDoubleSpinBox, QLabel, QWidget

from imasviz.VizDataSource.QVizDataSourceFactory import QVizDataSourceFactory
from imasviz.VizGUI.VizGUICommands.VizDataLoading.QVizLoadOccurrence \
    import QVizLoadOccurrence
from imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotOneNode \
    import QVizPlotOneNode
from imasviz.VizGUI.VizPlot.QVizCurveTransform import (affineText,
                                                       composeAffine,
                                                       normalizeReference,
                                                       touchedTransforms)
from imasviz.VizGUI.VizPlot import QVizTransformUI as transformUI
from imasviz.VizGUI.VizPlot.QVizCurveTransform import replayTransforms
from imasviz.VizGUI.VizPlot.QVizTransformUI import (QVizTransformDialog,
                                                    askTransform)
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizCurvePlot import QVizCurvePlot
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizPanel import QVizPanel
from imasviz.VizUtils import QVizPreferences

from conftest import CASE_DATA_DICTIONARY_VERSION, case_uri_or_skip
from support import ownership

IDS_NAME = 'magnetics'
OCCURRENCE = 0
FIRST = 'magnetics/flux_loop(0)/flux/data'
SECOND = 'magnetics/bpol_probe(0)/field/data'

pytestmark = [pytest.mark.ui]


# ------------------------------------------------------------------ the helpers

def test_composeAffine_scales_the_offset_with_the_factor():
    assert composeAffine((2.0, 3.0), 'scale', 4.0) == (8.0, 12.0)
    assert composeAffine((2.0, 3.0), 'shift', -1.0) == (2.0, 2.0)
    assert composeAffine((2.0, 3.0), 'normalize', 2.0) == (1.0, 1.5)


def test_composeAffine_refuses_an_unknown_operation():
    with pytest.raises(ValueError):
        composeAffine((1.0, 0.0), 'invert', 1.0)


def test_normalizeReference_answers_the_three_modes():
    values = [2.0, 4.0, 8.0]
    assert normalizeReference(values, 'max') == 8.0
    assert normalizeReference(values, 'first') == 2.0
    assert normalizeReference(values, 'mean') == pytest.approx(14.0 / 3.0)


@pytest.mark.parametrize('values,mode', [([0.0, 0.0], 'max'),
                                         ([0.0, 1.0], 'first'),
                                         ([float('nan'), float('nan')], 'max'),
                                         ([], 'max')])
def test_normalizeReference_refuses_a_reference_that_would_divide_by_nothing(
        values, mode):
    with pytest.raises(ValueError):
        normalizeReference(values, mode)


def test_normalizeReference_refuses_an_unknown_mode():
    with pytest.raises(ValueError):
        normalizeReference([1.0], 'median')


def test_affineText_spells_only_what_a_hand_put_on():
    assert affineText((1.0, 0.0)) == 'as drawn'
    assert affineText((2.0, 0.0)) == '× 2'
    assert affineText((1.0, -3.0)) == '− 3'
    assert affineText((2.0, -3.0)) == '× 2 − 3'


# ------------------------------------------------------------- the dialogue itself

def test_the_dialogue_asks_for_a_factor_and_for_a_mode(qapp):
    parent = QWidget()
    scale = QVizTransformDialog('scale', parent)
    scale.valueBox.setValue(2.5)
    assert scale.value() == 2.5
    assert scale.valueBox.value() == 2.5

    normalise = QVizTransformDialog('normalize', parent)
    assert normalise.value() == 'max'
    normalise.modeBox.setCurrentIndex(1)
    assert normalise.value() == 'first'


# ------------------------------------------- a refusal stays in the dialogue

class _FakeSource:
    """A source with one curve, recording what setTransform is asked to lay."""

    def __init__(self, curve):
        self.curve = curve
        self.calls = []

    def transformOf(self, curve):
        return (1.0, 0.0)

    def setTransform(self, curve, factor, offset):
        self.calls.append((factor, offset))
        return True


def fakeDialog(monkeypatch, value, answers):
    """Stand in for QVizTransformDialog: answers `value`, execs per `answers`.

    `answers` is a list of `QDialog.Accepted` / `QDialog.Rejected`; an empty
    list answers Rejected. Every instance is kept on `Fake.instances`, so a
    test can read what `setStatus` was told.
    """
    class Fake:
        instances = []

        def __init__(self, operation, parent=None):
            self.operation = operation
            self.statuses = []
            Fake.instances.append(self)

        def exec(self):
            return answers.pop(0) if answers else QDialog.Rejected

        def value(self):
            return value

        def setStatus(self, text):
            self.statuses.append(text)

    monkeypatch.setattr(transformUI, 'QVizTransformDialog', Fake)
    return Fake


def test_a_normalize_over_a_zero_reference_is_said_and_asked_again(
        monkeypatch, qapp):
    curve = pg.PlotDataItem([0.0, 1.0, 2.0], [0.0, 0.0, 0.0])
    source = _FakeSource(curve)
    Fake = fakeDialog(monkeypatch, 'max',
                      [QDialog.Accepted, QDialog.Rejected])

    askTransform(source, [curve], 'normalize')

    assert source.calls == []
    assert Fake.instances
    assert Fake.instances[0].statuses


# ----------------------------------------------------------------- on the figure

@pytest.fixture(scope='module')
def session(qapp):
    """One shot view of the reference case, with `magnetics` loaded in it."""
    uri = case_uri_or_skip()
    if uri is None:
        pytest.skip('the reference case is not on disk')

    QVizPreferences().build()
    from imasviz.Viz_API import Viz_API

    api = Viz_API()
    source = QVizDataSourceFactory().create(uri)
    source.dd_version = CASE_DATA_DICTIONARY_VERSION
    frame = api.CreateDataTree(source)
    view = frame.dataTreeView
    ownership.keep(api)
    ownership.keep(view)
    ownership.keep(frame)
    QVizLoadOccurrence(dataTreeView=view, idsName=IDS_NAME,
                       occurrence=OCCURRENCE, asynch=False).execute()
    return {'view': view, 'api': api,
            'nodes': {node.getPath(): node for node in view.signalsList}}


def figureOf(session, paths=()):
    """A curve figure holding `paths`, drawn the way the shot view draws them."""
    frame = None
    for path in paths:
        frame = QVizPlotOneNode(dataTreeView=session['view'],
                                treeNode=session['nodes'][path],
                                intoFigureKey=None if frame is None
                                else frame.figureKey,
                                alongTime=True).execute()
        assert type(frame) is QVizCurvePlot
    return ownership.keep(frame)


def legendTexts(frame):
    return [text.text
            for _, text in frame.pgPlotWidget.getPlotItem().legend.items]


def submenusOf(menu):
    """The sub-menus of `menu`, in the order the actions hang them."""
    return [action.menu() for action in menu.actions()
            if action.menu() is not None]


def openTransformMenu(frame):
    """The *Transform curve* sub-menu, refilled the way an opening refills it."""
    frame._transformMenu.aboutToShow.emit()
    return submenusOf(frame._transformMenu)


def operationOf(submenu, label):
    return [action for action in submenu.actions() if action.text() == label][0]


def test_the_submenu_lists_all_curves_then_each_by_its_legend(session):
    frame = figureOf(session, [FIRST, SECOND])

    menus = openTransformMenu(frame)

    assert menus[0].title() == 'All curves'
    assert [menu.title() for menu in menus[1:]] == legendTexts(frame)
    for menu in menus:
        assert [action.text() for action in menu.actions()] == \
            ['Scale…', 'Shift…', 'Normalize…', 'Reset']


def test_scale_then_shift_compose_on_the_affine_the_curve_carries(
        session, monkeypatch):
    frame = figureOf(session, [FIRST])
    curve = frame.curves()[0]
    raw = np.asarray(curve.yData, dtype=float).copy()

    fakeDialog(monkeypatch, 2.0, [QDialog.Accepted])
    operationOf(openTransformMenu(frame)[1], 'Scale…').trigger()
    assert frame.transformOf(curve) == (2.0, 0.0)
    np.testing.assert_allclose(curve.yData, raw * 2.0)

    fakeDialog(monkeypatch, 3.0, [QDialog.Accepted])
    operationOf(openTransformMenu(frame)[1], 'Shift…').trigger()
    assert frame.transformOf(curve) == (2.0, 3.0)
    np.testing.assert_allclose(curve.yData, raw * 2.0 + 3.0)


def test_normalize_by_max_puts_the_peak_at_one(session, monkeypatch):
    frame = figureOf(session, [FIRST])
    curve = frame.curves()[0]
    raw = np.asarray(curve.yData, dtype=float)

    fakeDialog(monkeypatch, 'max', [QDialog.Accepted])
    operationOf(openTransformMenu(frame)[1], 'Normalize…').trigger()

    assert frame.transformOf(curve) == (1.0 / float(raw.max()), 0.0)
    assert np.nanmax(curve.yData) == pytest.approx(1.0)


def test_reset_of_one_curve_leaves_the_other_dressed(session, monkeypatch):
    frame = figureOf(session, [FIRST, SECOND])
    curves = frame.curves()
    raws = [np.asarray(curve.yData, dtype=float).copy() for curve in curves]

    fakeDialog(monkeypatch, 2.0, [QDialog.Accepted])
    operationOf(openTransformMenu(frame)[0], 'Scale…').trigger()
    assert all(frame.transformOf(curve) == (2.0, 0.0) for curve in curves)

    operationOf(openTransformMenu(frame)[1], 'Reset').trigger()

    assert frame.transformOf(curves[0]) == (1.0, 0.0)
    np.testing.assert_allclose(curves[0].yData, raws[0])
    assert frame.transformOf(curves[1]) == (2.0, 0.0)
    np.testing.assert_allclose(curves[1].yData, raws[1] * 2.0)


def spinBoxes(strip):
    """The editable fields of the strip, factor first, offset second."""
    return strip.findChildren(QDoubleSpinBox)


def test_the_strip_says_what_a_hand_left_and_resets_it(session, monkeypatch):
    frame = figureOf(session, [FIRST, SECOND])
    strip = frame.transformStrip
    assert strip.isHidden()

    fakeDialog(monkeypatch, 2.0, [QDialog.Accepted])
    operationOf(openTransformMenu(frame)[1], 'Scale…').trigger()

    assert not strip.isHidden()
    assert strip.summaryLabel.text() == '1 curve transformed'
    labels = [label.text() for label in strip.findChildren(QLabel)]
    assert legendTexts(frame)[0] in labels
    assert [box.value() for box in spinBoxes(strip)] == [2.0, 0.0]

    # Folded, the header stays and the rows go.
    strip.toggleFold()
    assert strip.isFolded()
    assert strip._rowsWidget.isHidden()
    strip.toggleFold()
    assert not strip._rowsWidget.isHidden()

    # The strip's own Reset takes the affine off, like the menu's does.
    strip._resetAll()
    assert frame.transformOf(frame.curves()[0]) == (1.0, 0.0)
    assert strip.isHidden()


def test_taking_a_dressed_curve_off_takes_its_row_with_it(session, monkeypatch):
    frame = figureOf(session, [FIRST, SECOND])
    strip = frame.transformStrip

    fakeDialog(monkeypatch, 2.0, [QDialog.Accepted])
    operationOf(openTransformMenu(frame)[0], 'Scale…').trigger()
    assert not strip.isHidden()
    assert strip.summaryLabel.text() == '2 curves transformed'
    remaining = legendTexts(frame)[1]

    frame._removeMenu.aboutToShow.emit()
    [action for action in frame._removeMenu.actions()
     if action.text()][0].trigger()

    assert frame.curveCount() == 1
    assert not strip.isHidden()
    assert strip.summaryLabel.text() == '1 curve transformed'
    labels = [label.text() for label in strip.findChildren(QLabel)]
    assert remaining in labels
    assert [box.value() for box in spinBoxes(strip)] == [2.0, 0.0]

    frame.removeCurve()
    assert strip.isHidden()


def test_a_gui_transform_survives_the_session_helpers(session, monkeypatch):
    frame = figureOf(session, [FIRST])
    fakeDialog(monkeypatch, 2.0, [QDialog.Accepted])
    operationOf(openTransformMenu(frame)[1], 'Scale…').trigger()

    transforms = touchedTransforms(frame)
    assert [(factor, offset) for _node, _rank, (factor, offset)
            in transforms] == [(2.0, 0.0)]

    fresh = figureOf(session, [FIRST])
    assert replayTransforms(fresh, transforms) == 1
    assert fresh.transformOf(fresh.curves()[0]) == (2.0, 0.0)


# ------------------------------------------------------- editing where it stands

def test_a_row_edits_the_factor_and_the_offset_in_place(session, monkeypatch):
    frame = figureOf(session, [FIRST])
    strip = frame.transformStrip
    curve = frame.curves()[0]
    raw = np.asarray(curve.yData, dtype=float).copy()

    fakeDialog(monkeypatch, 2.0, [QDialog.Accepted])
    operationOf(openTransformMenu(frame)[1], 'Scale…').trigger()
    assert frame.transformOf(curve) == (2.0, 0.0)

    factorBox, _offsetBox = spinBoxes(strip)
    factorBox.setValue(3.5)
    factorBox.editingFinished.emit()
    assert frame.transformOf(curve) == (3.5, 0.0)
    np.testing.assert_allclose(curve.yData, raw * 3.5)

    _factorBox, offsetBox = spinBoxes(strip)
    offsetBox.setValue(-2.0)
    offsetBox.editingFinished.emit()
    assert frame.transformOf(curve) == (3.5, -2.0)
    np.testing.assert_allclose(curve.yData, raw * 3.5 - 2.0)


def test_a_zero_factor_is_refused_and_the_box_put_back(session, monkeypatch):
    frame = figureOf(session, [FIRST])
    strip = frame.transformStrip
    curve = frame.curves()[0]

    fakeDialog(monkeypatch, 2.0, [QDialog.Accepted])
    operationOf(openTransformMenu(frame)[1], 'Scale…').trigger()

    factorBox, _offsetBox = spinBoxes(strip)
    factorBox.setValue(0.0)
    factorBox.editingFinished.emit()

    assert frame.transformOf(curve) == (2.0, 0.0)
    assert factorBox.value() == 2.0


def test_editing_the_factor_back_to_one_takes_the_row_with_it(
        session, monkeypatch):
    frame = figureOf(session, [FIRST])
    strip = frame.transformStrip
    curve = frame.curves()[0]

    fakeDialog(monkeypatch, 2.0, [QDialog.Accepted])
    operationOf(openTransformMenu(frame)[1], 'Scale…').trigger()
    assert not strip.isHidden()

    factorBox, _offsetBox = spinBoxes(strip)
    factorBox.setValue(1.0)
    factorBox.editingFinished.emit()

    assert frame.transformOf(curve) == (1.0, 0.0)
    assert strip.isHidden()


def test_a_panel_row_edits_the_factor_and_the_offset_in_place(qapp):
    panel = QVizPanel(object())
    panel.plotRaw([0.0, 1.0, 2.0], [1.0, 2.0, 3.0], 'test quantity')
    curve = panel.curves()[0]

    assert panel.setTransform(curve, 2.0, 0.0)
    factorBox, _offsetBox = spinBoxes(panel.transformStrip)
    factorBox.setValue(4.0)
    factorBox.editingFinished.emit()
    assert panel.transformOf(curve) == (4.0, 0.0)
    np.testing.assert_allclose(curve.yData, [4.0, 8.0, 12.0])

    _factorBox, offsetBox = spinBoxes(panel.transformStrip)
    offsetBox.setValue(-1.0)
    offsetBox.editingFinished.emit()
    assert panel.transformOf(curve) == (4.0, -1.0)
    np.testing.assert_allclose(curve.yData, [3.0, 7.0, 11.0])


# ------------------------------------------------------------------ on a panel

def test_a_panel_transforms_from_its_own_menu_and_strip(monkeypatch, qapp):
    panel = QVizPanel(object())
    panel.plotRaw([0.0, 1.0, 2.0], [1.0, 2.0, 3.0], 'test quantity')
    curve = panel.curves()[0]
    assert panel.transformStrip.isHidden()

    panel._transformMenu.aboutToShow.emit()
    menus = submenusOf(panel._transformMenu)
    assert menus[0].title() == 'All curves'
    assert menus[1].title() == 'test quantity'

    fakeDialog(monkeypatch, 2.0, [QDialog.Accepted])
    operationOf(menus[1], 'Scale…').trigger()

    assert panel.transformOf(curve) == (2.0, 0.0)
    np.testing.assert_allclose(curve.yData, [2.0, 4.0, 6.0])
    assert not panel.transformStrip.isHidden()

    operationOf(submenusOf(panel._transformMenu)[1], 'Reset').trigger()
    assert panel.transformOf(curve) == (1.0, 0.0)
    np.testing.assert_allclose(curve.yData, [1.0, 2.0, 3.0])
