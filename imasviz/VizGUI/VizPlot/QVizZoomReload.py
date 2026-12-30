# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""Re-reading a dynamic curve when the view zooms onto it.

A curve drawn from `QVizTensorDataAccess.GetSignal` holds at most one
sample per pixel of the viewport, over the whole history: zooming in
does not add samples, it only spreads the ones the LTTB cap kept, and
the curve thins. The fix is to re-read, on the window the view is
actually showing, through `DBEntry.get_sample` (see
`QVizTensorDataAccess._windowedExtractor`).

Two questions are answered here, and only here, so the curve figure
and the panels of a table or stacked window cannot drift apart:

* `zoomDecision` -- *what* to re-read, from the span visible
  against the cover the read on screen was taken on: nothing
  when the view still shows most of it, a window when it
  shows a fraction of it, and the whole quantity again when a
  windowed read is zoomed back out past the window it was
  taken on. A density is only a safety net for a whole read
  that has narrowed past the cover it was drawn for. What
  the decision must not do is mistake opening a figure for
  a zoom: the first draw is capped at the hidden geometry,
  and showing and resizing the figure re-fits the view onto
  the same history. That is a `refit` -- the viewport
  width changed -- and it is a `noop`: the curve keeps the
  draw it was made with, and the frame adopts the view as
  its new cover, so the first zoom after opening is judged
  against the view the curve is actually shown in. A view
  that fits the samples drawn edge to edge, with only the
  padding an auto-range adds, is the auto-range button: the
  hand asked to see everything, which after a windowed read
  is the window alone -- so the whole history goes back on
  screen, capped, and the frame re-fits the view onto it.
* `ZoomReload` -- *when*: `sigRangeChanged` fires on every pan,
  wheel tick and programmatic `setRange` (a session restore, the
  agent's `set_axis_range`), so the decision is taken only after
  the range has stood still for `DEBOUNCE` milliseconds, the same
  debounce the plugin watcher answers with.

A re-read never goes through here: the frame owns its traces and
their transforms, and the read itself is the access's. What this
module refuses to do is re-read a curve that is not on the screen
yet, or re-enter while a re-read is running.
"""

import weakref

import numpy as np
from PySide6.QtCore import QTimer

# The fraction of the drawn span the visible span must fall below
# before a re-read is worth its cost.
ZOOM_THRESHOLD = 0.7
# How long the range must stand still before the decision is taken.
DEBOUNCE = 300
# The padding, as a fraction of the drawn span, that a view fitted
# to the samples drawn carries on each side when it is an
# auto-range: measured on PyQtGraph 0.13.7, `suggestPadding` answers
# between 0,02 and 0,1 of the range per side (2,9 % .. 11,9 % on a
# bare PlotWidget, by viewport width). A fit tighter than the lower
# bound is a view that has not moved; a fit wider than the upper
# bound is a zoom back out, which re-reads a wider window instead.
FIT_MIN_PAD = 0.015
FIT_MAX_PAD = 0.15


def viewportWidth(plotWidget):
    """The pixel width of a plot widget's viewport, or None when unlaid out.

    The density a zoom decision is judged on (see `zoomDecision`),
    and the width whose change marks a refit rather than a zoom.
    None -- rather than a guessed width -- when the widget has no
    geometry yet: a guessed width would judge the first draw of a
    figure against a viewport it has not got, and re-read it whole
    before the LTTB cap had a chance to work.
    """
    try:
        width = plotWidget.viewport().width()
    except Exception:
        return None
    return width if width > 0 else None


def zoomDecision(drawn_x, view_range, was_windowed, cover=None,
                 viewport_width=None, refit=False, historyCover=None):
    """What a zoom asks for, from the samples drawn inside the view.

    Answers `('noop', None)`, `('window', (x0, x1))`,
    `('whole', None)` or `('whole_refit', None)`. `drawn_x` is
    the abscissa of the curve as drawn; `view_range` is the
    ViewBox's x range; `cover` is the (x0, x1) the read now on
    screen was taken on -- the window for a windowed read, the
    view range at the last whole read. The
    decision is a span against the cover, never against the span
    drawn: the native samples inside a window stop short of its
    edges, and the view a whole read is drawn into is padded past
    the first and last sample, so a 0,6 zoom measured 0,709
    against the drawn span in both cases and the curve stayed on
    the old read. A visible span narrower than `ZOOM_THRESHOLD`
    of the cover is a window read on exactly that span, and a
    windowed read whose view has grown back past the whole
    history's cover (`historyCover`) is a whole read again,
    keeping the window would leave the rest of the history
    empty; a view grown past the window but not past the
    history is a wider window read, not a whole one -- a
    window read on the full history would return every native
    sample, uncapped. A view panned off the samples drawn is a
    window too, whatever its span.

    A density is only a safety net, and only for a whole read
    that has narrowed past the cover it was drawn for: a view
    holding fewer than `ZOOM_THRESHOLD` drawn samples per
    pixel of viewport is a zoom the span threshold has not
    caught yet -- one wheel tick narrows the span by only
    3,6 %. A windowed read holds every native sample of its
    window already, so a zoom inside it has nothing to add and
    the density says nothing, and a view that still spans the
    cover is the opening state, not a zoom, however sparse the
    pixels hold. `refit` -- the viewport width changed since
    the last decision -- means the figure was shown or resized,
    and it is a `noop` whatever the density or the span: the
    curve keeps the draw it was made with and the frame
    adopts the view as its new cover, so opening a figure
    never densifies it before any zoom. Without a
    `viewport_width` (a widget not laid out yet, or a caller
    that only knows spans) the density net is simply not
    there.

    A windowed read whose view fits the drawn samples edge
    to edge, with only the padding an auto-range adds on each
    side (`FIT_MIN_PAD` .. `FIT_MAX_PAD` of the drawn span),
    answers `('whole_refit', None)`: the hand pressed the
    auto-range button, asking to see everything, and what is
    drawn is the window alone. The whole history is read
    again, capped as at opening, and the frame re-fits the
    view onto it -- re-reading a wider window would only
    show the same window denser, and keeping the whole draw
    under the fitted view would leave the window flat on the
    global maximum. A view wider than the fit band is a zoom
    back out and takes the window branch below; a view that
    still spans the drawn samples exactly is a pan, not a fit.
    """
    drawn = np.asarray(drawn_x, dtype=float).reshape(-1)
    if drawn.size < 2:
        return ('noop', None)
    span_drawn = float(drawn[-1] - drawn[0])
    if not span_drawn > 0:
        return ('noop', None)
    x0, x1 = float(view_range[0]), float(view_range[1])
    if not x0 < x1:
        return ('noop', None)
    span_visible = x1 - x0
    if cover is None or not float(cover[1]) > float(cover[0]):
        cover = (float(drawn[0]), float(drawn[-1]))
    cover_span = float(cover[1]) - float(cover[0])
    # `historyCover` is the view range at the last whole read; the
    # `whole` rule is judged against it, not against `cover`, which
    # is the last *window* for a windowed read. A view that has
    # grown past the window but not past the history is a wider
    # window read, not a whole one: a window read on the full
    # history would return every native sample, uncapped, and the
    # curve would come back at full resolution instead of LTTB.
    # Without a `historyCover` the return to the whole history
    # cannot be judged, so the rule does not fire.
    if historyCover is not None and float(historyCover[1]) > float(historyCover[0]) \
            and was_windowed \
            and span_visible >= float(historyCover[1]) - float(historyCover[0]) \
            and x0 <= float(historyCover[0]) and x1 >= float(historyCover[1]):
        return ('whole', None)
    if refit:
        # The figure was shown or resized: the curve keeps the
        # draw it was made with, and the frame adopts the view
        # as its new cover. A re-read here would densify every
        # opening, before any zoom, however the hand got there.
        return ('noop', None)
    if was_windowed and x0 < drawn[0] and x1 > drawn[-1] \
            and FIT_MIN_PAD * span_drawn <= drawn[0] - x0 \
            and drawn[0] - x0 <= FIT_MAX_PAD * span_drawn \
            and FIT_MIN_PAD * span_drawn <= x1 - drawn[-1] \
            and x1 - drawn[-1] <= FIT_MAX_PAD * span_drawn:
        # The view fits the samples drawn, edge to edge, with
        # only the padding an auto-range adds: the hand asked
        # to see everything, and what is drawn is the window
        # alone. The whole history goes back on screen, capped,
        # and the frame re-fits the view onto it.
        return ('whole_refit', None)
    if span_visible < ZOOM_THRESHOLD * cover_span:
        return ('window', (x0, x1))
    if was_windowed and (drawn[0] > x0 + 0.05 * span_visible
                         or drawn[-1] < x1 - 0.05 * span_visible):
        return ('window', (x0, x1))
    if not was_windowed and viewport_width is not None \
            and viewport_width > 0 and span_visible < cover_span:
        # A whole read is LTTB-capped, so a view narrowed past
        # the cover it was drawn for and holding fewer than
        # ZOOM_THRESHOLD drawn samples per pixel is a zoom the
        # span threshold has not caught yet -- one wheel tick
        # narrows the span by only 3,6 %. A windowed read holds
        # every native sample of its window already, so a zoom
        # inside it has nothing to add and the density says
        # nothing. The narrowing is required: a view that
        # still spans the cover is the opening state, not a
        # zoom, however sparse the pixels hold.
        inside = int(np.count_nonzero((drawn >= x0) & (drawn <= x1)))
        if inside < ZOOM_THRESHOLD * viewport_width:
            return ('window', (x0, x1))
    return ('noop', None)


class ZoomReload:
    """A debounce over one ViewBox, answering a re-read when the zoom stands.

    `on_zoom` is the frame's re-read, called once per settled range.
    The timer is parented to the frame, so it dies with it; the
    signal is connected once, at construction, and `schedule` is
    what a range change calls. A re-read already running is not
    re-entered: the range that settled while it ran is taken up by
    the next `schedule` the signal sends.
    """

    def __init__(self, frame, on_zoom):
        # A weak reference, as a helper owned by a Qt widget must not
        # keep its owner alive: a bound method held strongly makes one
        # cycle, and a frame freed by the cyclic collector instead of
        # at its refcount is freed while Qt still owes it a paint
        # event. The timer is parented to the frame in C++, so it
        # dies with it.
        self._on_zoom = weakref.WeakMethod(on_zoom)
        self._running = False
        self._pending = False
        self._timer = QTimer(frame)
        self._timer.setSingleShot(True)
        self._timer.setInterval(DEBOUNCE)
        self._timer.timeout.connect(self._fire)
        frame.pgPlotWidget.getViewBox().sigRangeChanged.connect(
            self.schedule)

    def schedule(self):
        """A range changed: wait for it to stand still before deciding."""
        if self._running:
            # A re-read is running: remember the range moved, and let
            # `_fire` take it up as soon as it is done, rather than
            # dropping a zoom the hand just made.
            self._pending = True
            return
        self._timer.start()

    def _fire(self):
        on_zoom = self._on_zoom()
        if on_zoom is None or self._running:
            return
        self._pending = False
        self._running = True
        try:
            on_zoom()
        finally:
            self._running = False
        if self._pending:
            self._timer.start()
