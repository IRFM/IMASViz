# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""What a session file is, and what it may say.

A session is the set of windows the user had on screen: which case was open,
which occurrences of which IDS had been loaded -- and with which choice of time
slices --, which branches of the tree were unfolded, which quantities were
selected, and which figures were drawn with which quantities in them. This file
says all of that, and nothing about a widget.

It says nothing about a widget because that is what the previous attempt at
saving state did, and it is why nothing came back: the plot-configuration writer
read 23 keys off ``PlotDataItem.opts`` by name and called ``QPen`` methods on
whatever the pen had become. Measured on this pyqtgraph, its button wrote no
file at all (``KeyError: 'name'``, and with that key supplied by hand
``AttributeError: 'tuple' object has no attribute 'brush'``), and of what it did
write the reader kept two attributes per panel. So the session file records the
*questions* the application asked -- a case URI, an IDS name, an occurrence, a
slice choice, a node path, a figure key -- and whoever restores it replays the
gestures that answer them. A restored window is then a window the drawing code
built, not a screenshot of one: it responds to every gesture because it *is* one
of the frames, with its sliders, its abscissa and its legend.

The figure key is in the file on purpose. A key is the identity of a window:
the *Windows* menu lines, the *Delete* sub-menu and the "add this quantity to that
figure" entries all read ``Viz_API.figureframes`` by that key, and
``GetNextKeyForFigure`` answers max+1. Replaying the gestures without the keys
would renumber the windows -- measured on a session of two curve figures and one
image, ``SlicesPlot1`` came back as ``SlicesPlot2`` and ``SlicesImage1`` as
``SlicesImage2`` -- so a file naming the windows it had would no longer describe
the ones on screen. The restore therefore honours the keys it reads, and refuses
a key that is already in use by a live window rather than drawing under it.

Version 2, and what it adds
--------------------------

Version 1 says which windows were open and what they drew. It does not say what
the user had *set* on them, so a session came back with its windows and without
the reason they were drawn: a curve zoomed onto one bump came back zoomed out,
a tensor walked to element 12 came back on the element the tree stood on, the
error bars a click had put on a curve were gone. So version 2 adds four elements
per ``<Figure>``, each one a thing the frame already answers rather than a
picture of a widget:

* ``<Cursors folded="0|1">`` with one ``<Cursor key index/>`` per slider of the
  band -- the choice of element for every array of structures the figure fixes
  rather than draws. The key is ``QVizAxis.key()`` spelled out, because two
  quantities of one figure can sit at the same nesting level in different
  arrays, and a control keyed by the level moves one and is read back for the
  other;
* ``<View x0 x1 y0 y1 autoX autoY xInverted yInverted/>`` -- pyqtgraph's own
  view state, read off ``viewRange()`` and ``state['autoRange']``. Measured on
  the reference case: a range set by hand **survives a re-read of the curves**
  (``[[-0.0416, 1.0416], [-0.0526, 1.0526]]`` before a ``refresh`` and the same
  after), and putting it back costs **0,0007 s**;
* ``<Errors bars bands/>`` -- the three lines of the right-click menu, read as
  the frame keeps them: how many bars, how many bands, and the slicing step.
  Measured on ``magnetics/flux_loop(0)/flux/data``: putting the bars back costs
  **0,012 s** over 17 344 samples and the band **0,051 s**;
* ``<Window x y w h maximized hidden/>`` -- where the window sat in the MDI
  area, in its own geometry rather than a ``QMdiArea`` state: this PySide6
  answers no ``saveState`` on a ``QMdiArea`` (measured with ``hasattr`` at run
  time, and in ``QtWidgets.pyi``: 43 methods, none of them one), unlike
  ``QMainWindow``.

The numbers are small because the restore replays them, it does not replay the
drawing: one ``refresh`` for all the sliders of a band costs **0,001 s** where
one per slider costs **0,003 s**, and the whole of version 2 adds about **400
bytes** to the 944-byte file of a two-figure session.

Version 3, and what it adds
---------------------------

A version 2 file says nothing about a window a plugin drew. Measured on a probe
that had opened both registered plugins twice: the save took **0,013 s**, wrote a
**432 byte** file holding **0** ``<Figure>``, and put the same warning in the log
four times. So those windows were not merely unstated, they were named as
unsavable -- and a user who opens the Profiles panel every morning pays its
question again for it: that question is a modal ``QInputDialog``, and a probe
left to answer it sat in ``askForOccurrence`` for **240 s**.

So version 3 adds one element per ``<Case>``:

* ``<PluginWindow key plugin entry ids occurrence/>`` -- the gesture, not the
  window: which entry of which plugin, on which IDS of which case, with which
  occurrence answered. It sits under its ``<Case>`` because the entry is a line of
  that view's Plugins menu, and replaying it means asking that view's catalog. It
  carries no ``<Quantity>`` (the plugin chose its own), no ``<View>`` and no
  ``<Window>`` (measured: ``mdiWindowOf`` answers None for both registered
  windows -- the Profiles panel is a top-level window, the Equilibrium chart is
  parented to the shot view), and its key is honoured like a figure key, because
  ``figureframes`` is how the *Windows* menu and its *Delete* sub-menu reach it.

What a plugin entry settled on is nowhere else: measured, neither window answers
its own key (no ``figureKey``, no ``key`` attribute), so the plugin stamps a
``QVizPluginWindow`` on the frame it registers and this file writes what the
stamp says. The occurrence is written even when it is 0, and required on reading,
because the restore must answer the entry's question in the user's place rather
than open the dialog again.

What version 3 does not keep: the time index the plugin's own slider stands at,
and the tabs a user added inside the Profiles panel. The restore replays the
entry, so the window comes back as that entry draws it.

Version 4, and what it adds
---------------------------

A session of version 3 came back with its windows, its sliders and its zoom, and
without the one thing a user reaches for on a plot twice a day: a trace a hand
coloured and a label a hand bolded were both gone. The dialogue exists and the
frames answer it -- what was missing was a writer. And it could not simply write
every pen: since T33 every trace carries one, so a file describing all of them
would freeze the palette into the session, and a case opened a month later would
draw the colours of the day it was saved instead of the colours of its own traces.

So version 4 writes the traces a hand actually touched, with the values read back
off the live curves when the file is written:

* ``<Style trace color style width symbol size fill outline/>`` under a
  ``<Quantity>``, one per hand-styled trace of that quantity. ``trace`` ranks a
  trace among the traces *of that quantity* -- it is not a position in the figure,
  because a quantity read at several rows draws several traces, and the order the
  figure holds them in is the order they were drawn, not an identity;
* ``<TextStyle side text bold italic size/>`` -- under its ``<Figure>`` for the
  title and the four axes of a figure of curves, under its ``<Quantity>`` for the
  labels of one panel of a Table or a Stacked window. The two places are not one
  because a panel owns its plot item: the window opened on a panel styles that
  panel and no neighbour.

``side`` is what pyqtgraph calls the labels of a plot item: ``title``, ``bottom``,
``left``, ``top``, ``right``. ``text`` is written along with the font because a
title a hand cleared is itself a style, and a file holding only fonts would put
the default title back over it.

An untouched window writes neither element, which is the whole reason a record of
what was touched is kept on the frame: values are read live at save time, so a
session does not have to know what a pen looked like the day it was written.

Version 5, and what it adds
---------------------------

A picture window kept its quantity, its window of pictures and its slice lines,
and lost the one thing that makes a picture readable: the colours it was drawn
with and the range of values those colours span. Two pictures of the same
quantity on two days, one opened from a session and one drawn by hand, came back
in different greys and said nothing about it.

So version 5 writes, under the ``<Figure kind="image">`` it belongs to:

* ``<ColourScale map low high/>`` -- the colour map every picture of the window
  draws with, and the level range those colours span. One element per figure,
  because one scale answers for every picture of a window: a map chosen for one
  picture would make the colour mean two things on one screen.

Both halves are written only when a hand was on them, and either alone is a
complete answer: a session that changed the colours keeps the span the pictures
settle on, and a session that dragged the handles keeps whatever map this node
draws with. A window nobody touched writes nothing, for the reason version 4
gives for a pen: the answer a drawing gives itself has to stay free to be given
again -- and a level range is a statement about *this* case's values, which a
file has no business pinning.

Version 6, and what it adds
---------------------------

A session of version 5 came back with its pens, its labels, its colours and its
zoom -- and with every curve at the scale the case holds. A probe multiplied so
it could be seen beside another one, or divided by its own peak so two probes
could be compared, came back un-multiplied under axes and pens that had both come
back: the affine a hand asks for is the state of a *trace*, and no element said
which trace carried one.

So version 6 writes, under the ``<Quantity>`` whose trace was dressed:

* ``<Transform trace="N" factor="a" offset="b"/>`` -- the affine on the values as
  they were last read, ``displayed = read * a + b``. ``trace`` ranks a trace among
  the traces *of that quantity*, exactly as ``<Style>`` does and for the same
  reason: a quantity read at several rows draws several traces, and the order the
  window holds them in is the order they were drawn, not an identity.

The two numbers are the **composition** of whatever the hand asked -- scale,
shift, divide by a reference -- because the reference a normalisation settles is
settled when the hand asks and stays: the file does not re-derive it from the
values the case answers the next month, and a curve the window re-reads under a
slider is divided by the same reference again. Neither number is asked again either:
``normalize_curve`` is not replayed, which would divide a second time.

The identity ``(1, 0)`` is not written, and a file that names it is refused. This
is the rule every other state follows -- what a freshly drawn curve answers needs
no saying -- and unlike a pen, an affine *can* be recognised by its value: a pen
is never absent (the palette hands one out), an affine is. So a window nobody
dressed writes no ``<Transform>``, and its curves come back at the scale the case
holds.

Version 7, and what it adds
---------------------------

A session of version 6 came back with its pens, its labels, its colours, its
zoom and its scales -- and with every legend spelled from the path again. A
curve a hand had renamed for the comparison at hand, say ``Flux loop 3``, came
back as ``magnetics/flux_loop[3]/flux/data`` under axes and pens that had both
come back: the name a hand gives a curve is the state of a *trace*, and no
element said which trace carried one.

So version 7 writes, under the ``<Quantity>`` whose trace was renamed:

* ``<Legend trace="N" text="..."/>`` -- the name the hand gave the trace,
  ``trace`` ranking it among the traces *of that quantity*, exactly as
  ``<Style>`` and ``<Transform>`` do and for the same reason: a quantity
  read at several rows draws several traces, and the order the window
  holds them in is the order they were drawn, not an identity.

The name is the whole legend: the path, the indices, the case prefix and
the time at a time-based array all go, and the file does not re-spell any
of them on restore -- the name the hand chose is what the screen held, and
a slider moved after the restore re-spells the *other* curves, not this
one. A curve nobody renamed writes no ``<Legend>``, and a file that names
an empty one is refused: a legend that says nothing is not a name.

Version 8, and what it adds
---------------------------

A session of version 7 came back with its windows, its scales and its
renamed legends -- and with the baskets gone. A basket is the shortlist a
user built by searching the tree, and it belongs to the *case*, not to a
window: it stands in the dock of the shot view, and it is restored only
once the occurrences its entries name are loaded. So version 8 writes, under
the ``<Case>`` the basket belongs to:

* ``<Basket name="..."/>`` -- one per basket, in the order the dock held
  them, each holding one ``<Node path="..." occurrence="N"/>`` per entry,
  in the order the user took them in.

An entry is an identity, not a copy of a node: the restore resolves it
against the view as it stands, so a basket comes back only as far as the
case holds the nodes it names, and a node missing under another data
dictionary is said by name and left out, not guessed at. A case with no
basket writes no ``<Basket>``, and a file that names an empty name is
refused: a basket that says nothing is not a basket.

Versions 1 to 8 are all read, and writing produces 8. A version 1 file simply
has no state element, which is the same as the user having set nothing; a version
2 file has no ``<PluginWindow>``, which is the same as having no plugin window
open; a version 3 file has no ``<Style>``, which is the same as nobody having
styled anything; a version 4 file has no ``<ColourScale>``, which is the same as
a picture drawn with the colours it opens with; a version 5 file has no
``<Transform>``, which is the same as a curve nobody scaled; a version 6 file
has no ``<Legend>``, which is the same as a legend nobody renamed; a version 7
file has no ``<Basket>``, which is the same as a shot view with no basket.

One version, and a refusal rather than a guess: ``version`` is checked, and an
element this module does not know is named in a ``ValueError``. Ignoring what it
does not read is how a file silently stops describing the session it was written
for -- the configuration reader did exactly that for a file whose extension it
did not recognise, answering "no quantities" without a word.
"""

import os
import xml.etree.ElementTree as ET
from collections import namedtuple

from imasviz.VizGUI.VizConfigurations.QVizConfigurationFile import (
    QVizConfigurationFile, SESSION)

QVizSessionLoad = namedtuple('QVizSessionLoad', 'ids occurrence slices')
QVizSessionExpanded = namedtuple('QVizSessionExpanded', 'ids occurrence')
QVizSessionSelection = namedtuple('QVizSessionSelection', 'path occurrence')
QVizSessionQuantity = namedtuple('QVizSessionQuantity',
                                 'path occurrence uri row column styles text '
                                 'transforms legendNames',
                                 # A quantity of a version 3 file names no style
                                 # at all, which is the same answer as a trace
                                 # nobody touched: the palette colours it again. A
                                 # quantity of a version 5 file names no
                                 # transform, which is the same answer as a curve
                                 # at the scale the case holds. A quantity of a
                                 # version 6 file names no legend name, which is
                                 # the same answer as a legend spelled from
                                 # its path.
                                 defaults=((), (), (), ()))
# One trace a hand renamed, and the name it gave it. `trace` ranks it among
# the traces of its own quantity, exactly as `QVizSessionTransform` does;
# `text` is the whole legend the screen held, and the restore puts it back
# through the frame's own `setLegendName`, so a name replayed is kept by
# the record like a hand's.
QVizSessionLegendName = namedtuple('QVizSessionLegendName', 'trace text')
# One trace whose values a hand moved, and the affine on the values as they were
# last read. `trace` ranks it among the traces of its own quantity, exactly as
# `QVizSessionCurveStyle` does; the two numbers are what
# `QVizCurveTransform.affine()` answers, in that order, and they are the
# *composition* of every gesture the hand asked -- so putting them back draws the
# curve the screen held without asking a normalisation to divide a second time.
QVizSessionTransform = namedtuple('QVizSessionTransform', 'trace factor offset')
# One trace a hand was on, and what the hand left on it. The values are read off
# the live curve when the file is written and put back on the curve it lands on,
# so this holds no copy of a pen -- only the attributes the user actually changed
# are here, and an attribute this dict leaves out is left to the drawing.
QVizSessionCurveStyle = namedtuple('QVizSessionCurveStyle', 'trace attributes')
# One line of text a hand was on: the figure's title, one of its four axes, or
# the labels of one panel. `side` is pyqtgraph's own name for it.
QVizSessionTextStyle = namedtuple('QVizSessionTextStyle', 'side attributes')
# One picture window's colour scale: the map every picture of the window draws
# with and the two ends of the range those colours span. `map` is a name this node
# resolves with `mapNamed`, and any of the three can be None -- a hand that only
# changed the colours left the span the pictures settle on, and one that only
# dragged the handles left the map this node answers by default.
QVizSessionColourScale = namedtuple('QVizSessionColourScale', 'map low high')
QVizSessionCursor = namedtuple('QVizSessionCursor', 'key index')
QVizSessionCursors = namedtuple('QVizSessionCursors', 'folded cursors')
QVizSessionView = namedtuple('QVizSessionView',
                             'x0 x1 y0 y1 autoX autoY xInverted yInverted')
QVizSessionErrors = namedtuple('QVizSessionErrors', 'bars bands')
QVizSessionWindow = namedtuple('QVizSessionWindow',
                               'x y w h maximized hidden')
QVizSessionFigure = namedtuple(
    'QVizSessionFigure',
    'key kind quantities axis tensor cursors view errors window text scale',
    # A figure written before version 2 has no state to carry, and the four
    # fields being absent is exactly that: nothing was set. Version 3 adds no
    # `<Style>` nor `<TextStyle>`, which is a figure nobody coloured; version 4
    # adds no `<ColourScale>`, which is a picture drawn with the colours it opens
    # with.
    defaults=(None, None, None, None, (), None))

# One basket of one shot view, and the entries it held, in the order the
# user took them in. The basket belongs to its `<Case>` because it stands in
# that view's dock and its entries resolve against that view's tree. An
# entry is an identity -- path and occurrence -- and nothing more: the
# restore resolves it against the view as it stands, so a basket comes
# back only as far as the case holds the nodes it names.
QVizSessionBasket = namedtuple('QVizSessionBasket', 'name nodes')
QVizSessionBasketNode = namedtuple('QVizSessionBasketNode', 'path occurrence')

QVizSessionCase = namedtuple('QVizSessionCase',
                             'uri dd_version label loads expanded selection '
                             'pluginWindows baskets',
                             # A case of a version 2 file names no plugin window,
                             # and that is the same answer as a screen with none
                             # open -- so the field is absent rather than empty
                             # by hand at every call site. A case of a version 7
                             # file names no basket, which is the same answer
                             # as a shot view with no basket.
                             defaults=((), ()))
# The window a plugin drew, and the gesture that drew it: which entry of which
# plugin, clicked on which IDS of which case, with which occurrence answered.
# Not a `<Figure>`: it holds no quantity this session chose -- the plugin chose
# its own -- and it stands outside the MDI area (measured: `mdiWindowOf` answers
# None for both registered plugin windows), so none of version 2's four states
# applies to it. It belongs to its `<Case>` because the gesture was a menu line
# of that view, and the restore needs that view to ask its plugin catalog.
# `time` is the instant one entry answered -- `equilibriumsurfaces` entry 1
# draws a single time and the restore must put it back without asking again;
# absent (`None`) for an entry that asks no time, and for every file written
# before the field existed.
QVizSessionPluginWindow = namedtuple('QVizSessionPluginWindow',
                                     'key plugin entry ids occurrence time',
                                     defaults=(None,))

ROOT = 'IMASVizSession'
VERSION = '8'
# All eight are read. A version 1 file holds no `<Cursors>`, `<View>`, `<Errors>`
# or `<Window>`, which is the same answer as a user who set nothing on those
# windows; a version 2 file holds no `<PluginWindow>`, which is the same answer
# as a screen with no plugin window open; a version 3 file holds no `<Style>`,
# which is the same answer as a figure nobody coloured; a version 4 file holds no
# `<ColourScale>`, which is the same answer as a picture drawn with the colours it
# opens with; a version 5 file holds no `<Transform>`, which is the same answer as
# a curve at the scale the case holds; a version 6 file holds no `<Legend>`,
# which is the same answer as a legend nobody renamed; a version 7 file holds no
# `<Basket>`, which is the same answer as a shot view with no basket. None is
# guessed at: what a version does not name comes back as the drawing leaves it.
READABLE_VERSIONS = ('1', '2', '3', '4', '5', '6', '7', '8')

# The name of the session the application writes when it closes and offers when
# it starts. A name, not a path: where it lives is the folder's business, and the
# guard that keeps a name inside that folder is the one the typed names go
# through. `last_session` rather than something the user would type over, because
# it is the one session that is never asked for by hand.
LAST_SESSION = 'last_session'

# The four windows this application draws itself, from a selection of this
# session. A plugin window is not one of them and carries none of these kinds: it
# is built by a plugin entry, from a question that entry asks, and it holds no
# quantity this session chose -- so it is a `<PluginWindow>` under the `<Case>`
# whose Plugins menu offered it, not a `<Figure>`. Measured, both registered
# windows stand outside the MDI area (`mdiWindowOf` answers None for each), so
# none of version 2's four states applies to either.
CURVE = 'curve'
IMAGE = 'image'
TABLE = 'table'
STACKED = 'stacked'
KINDS = (CURVE, IMAGE, TABLE, STACKED)

# The attributes of a hand-styled trace, and the sides a label can be on. This is
# the file's vocabulary: `QVizPlotStyling` keeps the same words on its side of the
# seam, and `tests/test_72_...` pins the two lists against each other, because a
# name either side renames alone is a style that silently stops being written.
CURVE_STYLE_ATTRIBUTES = ('color', 'style', 'width', 'symbol', 'size', 'fill',
                          'outline')
TEXT_SIDES = ('title', 'bottom', 'left', 'top', 'right')
TEXT_STYLE_ATTRIBUTES = ('text', 'bold', 'italic', 'size')

# The two numbers of the affine a hand laid on one trace. `trace` says *which*
# trace and is not part of the answer, exactly as it is for a `<Style>`.
# `QVizCurveTransform.affine()` answers a factor and then an offset: the same two
# words in the same order, and `tests/test_66_...` pins the pair against the
# record's fields, because a name either side renames alone is a transform that
# silently stops being put back.
TRANSFORM_ATTRIBUTES = ('factor', 'offset')

# What a picture window's colour scale is made of: the map every picture draws
# with and the two ends of the range those colours span. One element per figure
# because one scale answers for a whole window -- and `low` and `high` are the
# file's spelling of the handles on the colour bar, not of a data extent: a hand
# sets them, and the drawing does not.
COLOUR_SCALE_ATTRIBUTES = ('map', 'low', 'high')

# How many elements of a dynamic array of structures a view keeps. Spelled as a
# word here because an integer would be a promise about the case: the reference
# `equilibrium` occurrence 0 holds 49 slices, and an index is only valid inside
# the array of the shot the file was written for. `index=N` is the exception the
# manual documents as the fourth choice; it is restored for the case the file
# names, and refused by name if that case does not hold that many. The words are
# named short because the commands that write them import the four *objects* they
# stand for, and two similar names for one choice in one file is how a word and
# an object get mixed up.
ALL = 'all'
ONE_IN_TEN = 'one_in_ten'
FIRST = 'first'
INDEX_PREFIX = 'index='
SLICE_WORDS = (ALL, ONE_IN_TEN, FIRST)

# The error bars, spelled the way the menu asks for them. *Show/Hide error bars*
# draws one per sample and *Show error bars (with slicing)* asks a step, so the
# file says which of the two the user clicked and what step was answered; an
# integer alone would not tell them apart, and re-asking a question the user
# already answered is what a restore must not do.
BARS_ALL = 'all'
BARS_STEP = 'step='

# A cursor key is the tuple `QVizAxis.key()` answers -- (origin, IDS, name) --
# spelled with a slash between the parts. No part carries one: the coordinate is
# normalised to dots by `key()` itself, an IDS name has none, and an origin is
# `AOS` or `LEAF`. The third part is the array name, the coordinate, or -- when
# neither is known -- the nesting level, which comes back as a number.
CURSOR_KEY_SEPARATOR = '/'


def cursorKeyText(key):
    """The file's spelling of one slider's axis."""
    return CURSOR_KEY_SEPARATOR.join(str(part) for part in key)


def cursorKeyOf(text, path):
    """The tuple a spelled key stands for, refused by naming what it said."""
    parts = text.split(CURSOR_KEY_SEPARATOR)
    if len(parts) != 3:
        raise ValueError('"%s" spells a cursor key "%s": a key names the origin, '
                         'the IDS and the array or coordinate, separated by "%s".'
                         % (path, text, CURSOR_KEY_SEPARATOR))
    origin, idsName, third = parts
    if origin == 'AOS' and third.isdigit():
        # The level spelling, which is what `key()` falls back on when the array
        # has neither a name nor a loop letter. Left as text it would never match
        # the axis it names, and the restore would report a slider that does not
        # exist for a key that does.
        third = int(third)
    return (origin, idsName, third)


class QVizSessionFile:
    """A session: the cases it names, the windows it drew, and its file."""

    def __init__(self, cases=(), figures=(), path=None):
        """
        Arguments:
            cases   (list) : [QVizSessionCase], in the order the user opened them.
            figures (list) : [QVizSessionFigure], in the order the api handed out
                             their keys. They are beside the cases, not inside
                             one: one curve figure can hold quantities read from
                             two shot views -- that is what *Plot the selection
                             in a figure* with *all databases* does -- so a
                             figure belongs to the session, and each of its
                             quantities names the case it came from.
            path    (str)  : the file it was read from, or the one it is written
                             to.
        """
        self.cases = list(cases)
        self.figures = list(figures)
        self.path = path

    # ---------------------------------------------------------------- names
    @staticmethod
    def named(name):
        """The path of the session a user just named.

        The name comes from a text field, so the same guard that protects a
        configuration name applies: a session lives in the configuration folder,
        and a name naming a directory is refused there for the same reason.
        """
        return QVizConfigurationFile.named(name, SESSION)

    @staticmethod
    def listing():
        """The sessions the folder holds, as the dialog lists them."""
        return QVizConfigurationFile.listing(SESSION)

    # ------------------------------------------------------------ last session
    @staticmethod
    def lastSession():
        """The file the application writes when it closes, and offers at start-up.

        One name nobody chose, in the folder the manual already tells the user
        about, and written through the same guard as a named session -- so the
        file the close writes is a session the *Load session* menu lists like any
        other. `listing()` will show it under this name, which is the point: a
        session that cannot be found by hand is a file, not a feature.
        """
        return QVizConfigurationFile.named(LAST_SESSION, SESSION)

    @staticmethod
    def hasLastSession():
        """Whether such a file is there -- answered without ever raising.

        Asked before a dialog is opened: a session that is not there must not ask
        a question, and a `HOME` this application cannot read is not a reason to
        lose the window the user is opening.
        """
        try:
            path = QVizSessionFile.lastSession()
        except ValueError:
            return False
        return os.path.isfile(path)

    # --------------------------------------------------------------- reading
    @staticmethod
    def read(path):
        """The session a ``.vsess`` file holds."""
        try:
            root = ET.parse(path).getroot()
        except OSError as e:
            raise ValueError('Cannot read the session "%s": %s' % (path, e))
        except ET.ParseError as e:
            raise ValueError('"%s" is not a session file: it is not well-formed '
                             'XML (%s).' % (path, e))
        if root.tag != ROOT:
            raise ValueError('"%s" holds a <%s>: a session written by this '
                             'application has a <%s> root.'
                             % (path, root.tag, ROOT))
        version = root.get('version')
        if version not in READABLE_VERSIONS:
            raise ValueError('"%s" declares session version "%s", which this '
                             'application cannot read: it reads %s and writes '
                             'version %s.'
                             % (path, version, ' and '.join(READABLE_VERSIONS),
                                VERSION))
        _knownChildren(root, ('Case', 'Figure'), path)
        return QVizSessionFile(
            cases=[_caseOf(element, path) for element in root.findall('Case')],
            figures=[_figureOf(element, path)
                     for element in root.findall('Figure')],
            path=path)

    # -------------------------------------------------------------- writing
    def write(self, path=None):
        """Write the file: one element per thing the session held."""
        path = path if path is not None else self.path
        if path is None:
            raise ValueError('No file was named to write the session to.')
        root = ET.Element(ROOT)
        root.set('version', VERSION)
        for case in self.cases:
            element = ET.SubElement(root, 'Case')
            element.set('uri', case.uri)
            if case.dd_version:
                element.set('dd_version', case.dd_version)
            if case.label:
                element.set('label', case.label)
            for load in case.loads:
                child = ET.SubElement(element, 'Load')
                child.set('ids', load.ids)
                child.set('occurrence', str(load.occurrence))
                child.set('slices', load.slices)
            for expanded in case.expanded:
                child = ET.SubElement(element, 'Expanded')
                child.set('ids', expanded.ids)
                if expanded.occurrence is not None:
                    child.set('occurrence', str(expanded.occurrence))
            for selection in case.selection:
                child = ET.SubElement(element, 'Selection')
                child.set('path', selection.path)
                child.set('occurrence', str(selection.occurrence))
            for window in case.pluginWindows:
                child = ET.SubElement(element, 'PluginWindow')
                child.set('key', window.key)
                child.set('plugin', window.plugin)
                child.set('entry', str(window.entry))
                child.set('ids', window.ids)
                # Written even when it is 0, which is what the Equilibrium plugin
                # reads and never asks: an absent occurrence would be a case the
                # restore is free to plot on another one.
                child.set('occurrence', str(window.occurrence))
                # Written only when an entry answered a time, the way the other
                # optional attributes are: `equilibriumsurfaces` entry 1 draws
                # one instant and the restore must put that one back without
                # re-asking it, while entry 0 and every plugin that asks no time
                # leave it out.
                if window.time is not None:
                    child.set('time', str(window.time))
            for basket in case.baskets:
                child = ET.SubElement(element, 'Basket')
                child.set('name', basket.name)
                for node in basket.nodes:
                    entry = ET.SubElement(child, 'Node')
                    entry.set('path', node.path)
                    entry.set('occurrence', str(node.occurrence))
        for figure in self.figures:
            element = ET.SubElement(root, 'Figure')
            element.set('key', figure.key)
            element.set('kind', figure.kind)
            if figure.axis:
                element.set('axis', figure.axis)
            if figure.tensor:
                element.set('tensor', '1')
            for quantity in figure.quantities:
                leaf = ET.SubElement(element, 'Quantity')
                leaf.set('path', quantity.path)
                leaf.set('occurrence', str(quantity.occurrence))
                if quantity.uri:
                    leaf.set('uri', quantity.uri)
                # A place in a table grid is written only when there is one:
                # `str(None)` is what an absent place used to become, and the
                # reader of that file answered `invalid literal for int()
                # with base 10: 'None'`, which cost the entry its panel.
                if quantity.row is not None and quantity.column is not None:
                    leaf.set('row', str(quantity.row))
                    leaf.set('column', str(quantity.column))
                self._writeStyles(leaf, quantity.styles)
                self._writeTransforms(leaf, quantity.transforms)
                self._writeLegendNames(leaf, quantity.legendNames)
                self._writeTextStyles(leaf, quantity.text)
            self._writeTextStyles(element, figure.text)
            self._writeColourScale(element, figure.scale)
            self._writeCursors(element, figure.cursors)
            self._writeView(element, figure.view)
            self._writeErrors(element, figure.errors)
            self._writeWindow(element, figure.window)
        _indent(root)
        ET.ElementTree(root).write(path, encoding='utf-8', xml_declaration=True)
        self.path = path
        return path

    # ------------------------------------------------- what was set on a window
    # Each of the elements below is written only when there is something to
    # say, and an attribute inside one only when it is not what a freshly drawn
    # window answers. A file that repeats the default of every window pins what
    # the drawing would have chosen anyway -- and a stale range is worse than no
    # range at all.

    @staticmethod
    def _writeStyles(element, styles):
        """One `<Style>` per trace of this quantity a hand was on.

        Nothing is written for the traces nobody touched: they carry a pen all the
        same (the palette gives them one), and writing it would pin the colours of
        the day the file was written onto a case opened a month later.
        """
        for style in styles or ():
            child = ET.SubElement(element, 'Style')
            child.set('trace', str(style.trace))
            for name in CURVE_STYLE_ATTRIBUTES:
                value = style.attributes.get(name)
                if value is not None:
                    child.set(name, str(value))

    @staticmethod
    def _writeTransforms(element, transforms):
        """One `<Transform>` per trace of this quantity whose values a hand moved.

        Nothing is written for a trace at (1, 0). That is what a freshly drawn
        curve answers, so saying it would pin nothing and buy nothing -- and a
        transform, unlike a pen, is recognisable by its value: no palette hands one
        out, so there is no hand to mistake for the drawing and no record of *which*
        traces were touched needed to tell them apart.
        """
        for transform in transforms or ():
            child = ET.SubElement(element, 'Transform')
            child.set('trace', str(transform.trace))
            for name, value in zip(TRANSFORM_ATTRIBUTES,
                                   (transform.factor, transform.offset)):
                # `repr(float)`, as a `<View>` range and a `<ColourScale>` do: the
                # factor of a normalisation is the quotient of two readings off the
                # case, and a rounded one would not come back as the height the
                # screen held -- a save and a restore would move the curve.
                child.set(name, repr(float(value)))

    @staticmethod
    def _writeLegendNames(element, names):
        """One `<Legend>` per trace of this quantity a hand renamed.

        Nothing is written for a trace whose legend is spelled from its
        path: that is what a freshly drawn curve answers, so saying it
        would pin nothing and buy nothing -- and a name, unlike a pen, is
        recognisable by its presence, so there is no record of *which*
        traces were touched needed to tell a hand from the drawing.
        """
        for name in names or ():
            child = ET.SubElement(element, 'Legend')
            child.set('trace', str(name.trace))
            child.set('text', name.text)

    @staticmethod
    def _writeTextStyles(element, styles):
        """One `<TextStyle>` per label of this element a hand was on."""
        for style in styles or ():
            child = ET.SubElement(element, 'TextStyle')
            child.set('side', style.side)
            for name in TEXT_STYLE_ATTRIBUTES:
                value = style.attributes.get(name)
                # `text` is written even when it is empty: a title a hand cleared
                # is a style, and a file holding only its font would put the
                # default title back over it.
                if value is not None:
                    child.set(name, str(value))

    @staticmethod
    def _writeColourScale(element, scale):
        """The colours a picture window was drawn with, and the range they span.

        Written only when a hand was on one of them, and either half on its own is
        a complete answer. The reason is the same one that keeps a pen nobody chose
        out of a `<Style>`: a level range is a statement about the values of *this*
        case, and the map is what this node answers by default -- pinning either
        for a window nobody touched would redraw a case at a scale picked for the
        one the file was saved from.
        """
        if scale is None or (scale.map is None and scale.low is None
                             and scale.high is None):
            # A record naming nothing is written as nothing, not as an empty
            # element: the reader refuses a `<ColourScale>` that says neither a
            # map nor a range, and a writer must not hand out a file its own
            # reader turns down.
            return
        child = ET.SubElement(element, 'ColourScale')
        if scale.map is not None:
            child.set('map', scale.map)
        for name, value in (('low', scale.low), ('high', scale.high)):
            if value is not None:
                # `repr(float)`, as a `<View>` range does: the number comes off the
                # screen, and a rounded one would not come back as the range the
                # user left -- a save and a restore would move the handles.
                child.set(name, repr(float(value)))

    @staticmethod
    def _writeCursors(element, cursors):
        """One `<Cursor>` per slider of the band, and how the band stands."""
        if cursors is None or not cursors.cursors:
            return
        child = ET.SubElement(element, 'Cursors')
        if cursors.folded is not None:
            child.set('folded', '1' if cursors.folded else '0')
        for cursor in cursors.cursors:
            leaf = ET.SubElement(child, 'Cursor')
            leaf.set('key', cursorKeyText(cursor.key))
            leaf.set('index', str(cursor.index))

    @staticmethod
    def _writeView(element, view):
        """The range the window was looking at, and which axes fit themselves."""
        if view is None:
            return
        child = ET.SubElement(element, 'View')
        for name, value in [('x0', view.x0), ('x1', view.x1),
                            ('y0', view.y0), ('y1', view.y1)]:
            child.set(name, repr(float(value)))
        # Both axes fitting their curves is what the restore's own drawing does,
        # so there is nothing to put back. What is written is the axes the user
        # took off that rule: `autoX="0"` says this range was set by hand.
        if not view.autoX:
            child.set('autoX', '0')
        if not view.autoY:
            child.set('autoY', '0')
        if view.xInverted:
            child.set('xInverted', '1')
        if view.yInverted:
            child.set('yInverted', '1')

    @staticmethod
    def _writeErrors(element, errors):
        """Which of the three right-click lines were on."""
        if errors is None:
            return
        child = ET.SubElement(element, 'Errors')
        if errors.bars is not None:
            child.set('bars', BARS_ALL if int(errors.bars) == 1
                      else '%s%d' % (BARS_STEP, int(errors.bars)))
        if errors.bands:
            child.set('bands', '1')

    @staticmethod
    def _writeWindow(element, window):
        """Where the window sat in the MDI area.

        A geometry of its own rather than a `QMdiArea` state, because this
        PySide6 has no `saveState` on a `QMdiArea`. The four numbers are what
        `QMdiSubWindow.geometry()` answers and what `setGeometry` takes back:
        measured off screen, (120, 90, 640, 420) round-trips unchanged.
        """
        if window is None:
            return
        child = ET.SubElement(element, 'Window')
        for name, value in [('x', window.x), ('y', window.y),
                            ('w', window.w), ('h', window.h)]:
            child.set(name, str(int(value)))
        if window.maximized:
            child.set('maximized', '1')
        if window.hidden:
            child.set('hidden', '1')

    # ------------------------------------------------------------ questions
    def quantities(self):
        """Every quantity every figure of the session names."""
        return [quantity for figure in self.figures
                for quantity in figure.quantities]

    def __str__(self):
        return '<QVizSessionFile %s: %d case(s), %d figure(s)>' % (
            self.path, len(self.cases), len(self.figures))


def _caseOf(element, path):
    _knownChildren(element,
                   ('Load', 'Expanded', 'Selection', 'PluginWindow', 'Basket'),
                   path)
    uri = _attribute(element, 'uri', path, 'Case')
    return QVizSessionCase(
        uri=uri,
        dd_version=element.get('dd_version'),
        label=element.get('label'),
        loads=[_loadOf(child, path) for child in element.findall('Load')],
        expanded=[_expandedOf(child, path)
                  for child in element.findall('Expanded')],
        selection=[_selectionOf(child, path)
                   for child in element.findall('Selection')],
        pluginWindows=[_pluginWindowOf(child, path)
                       for child in element.findall('PluginWindow')],
        baskets=[_basketOf(child, path) for child in element.findall('Basket')])


def _basketOf(element, path):
    """One basket of a case, and the entries it held.

    A basket with no name is refused, the way an empty `<Legend>` is: it is
    the only word the user has for the list, and a file that does not name
    it cannot put it back as the same basket. Unknown children are refused
    for the reason every other element is: a `<Basket>` holding something
    this reader does not know is a file that silently stops describing the
    session it was written for.
    """
    name = element.get('name')
    if name is None or not name.strip():
        raise ValueError('"%s" holds a <Basket> naming no name: a basket '
                         'says what it is called, and an unnamed one is not '
                         'a basket.' % path)
    _knownChildren(element, ('Node',), path)
    return QVizSessionBasket(
        name=name,
        nodes=[_basketNodeOf(child, path) for child in element.findall('Node')])


def _basketNodeOf(element, path):
    """One entry of a basket: a path and an occurrence.

    Both are required, the occurrence even when it is 0: a path alone
    names a quantity in every occurrence of its IDS, and the restore has
    no way to know which one the user took in.
    """
    _attribute(element, 'path', path, 'Node')
    occurrence = _integer(element, 'occurrence', None, path)
    if occurrence is None:
        raise ValueError('"%s" holds a <Node path="%s"> naming no occurrence: '
                         'a basket entry says which occurrence it names.'
                         % (path, element.get('path')))
    return QVizSessionBasketNode(path=element.get('path'),
                                 occurrence=occurrence)


def _loadOf(element, path):
    return QVizSessionLoad(
        ids=_attribute(element, 'ids', path, 'Load'),
        occurrence=_integer(element, 'occurrence', 0, path),
        slices=_slices(element, path))


def _expandedOf(element, path):
    # No occurrence means the branch of the IDS itself is open, occurrence 0
    # means the node under it is: an absent attribute cannot default to 0, or
    # the two stop being distinguishable and every IDS branch would come back
    # with its first occurrence unfolded.
    return QVizSessionExpanded(
        ids=_attribute(element, 'ids', path, 'Expanded'),
        occurrence=_integer(element, 'occurrence', None, path))


def _selectionOf(element, path):
    return QVizSessionSelection(
        path=_attribute(element, 'path', path, 'Selection'),
        occurrence=_integer(element, 'occurrence', 0, path))


def _pluginWindowOf(element, path):
    """One plugin window, with the two answers its entry would have asked.

    All five parts are required, the occurrence even when it is 0. A plugin entry
    asks its question at run time, so a `<PluginWindow>` that leaves the
    occurrence out cannot be replayed without asking it again -- and the Profiles
    plugin asks it through a modal `QInputDialog` that costs 240 s with no one to
    answer it. Defaulting `entry` to 0 would be worse than refusing: a plugin
    offering two entries draws the other window, and the key in the file would
    then name a window that is not the one that was saved.
    """
    for name in ('key', 'plugin', 'entry', 'ids', 'occurrence'):
        _attribute(element, name, path, 'PluginWindow')
    # `time` is the one attribute that may be absent: an entry that asks no
    # time (entry 0 of `equilibriumsurfaces`, `equilibriumcharts`, the
    # Profiles panel) never writes it, and every file written before the field
    # existed does not hold it either. It is an instant in the case clock, so
    # it is read as a number -- and a value that is not one is named.
    time = element.get('time')
    if time is not None:
        try:
            time = float(time)
        except ValueError:
            raise ValueError('"%s" holds a <PluginWindow time="%s">: the instant '
                             'is a number in the case clock, and that is not one.'
                             % (path, time))
    return QVizSessionPluginWindow(
        key=element.get('key'),
        plugin=element.get('plugin'),
        entry=_integer(element, 'entry', 0, path),
        ids=element.get('ids'),
        occurrence=_integer(element, 'occurrence', 0, path),
        time=time)


def _normalizeKey(key):
    """Old session files carry the former ``Slices*`` prefixes: map them to
    the current key so the rest of the application sees one spelling.
    ``SlicesPlot3`` → ``Plot3``, ``SlicesImage1`` → ``Image1``.
    """
    if key.startswith('SlicesPlot'):
        return 'Plot' + key[len('SlicesPlot'):]
    if key.startswith('SlicesImage'):
        return 'Image' + key[len('SlicesImage'):]
    return key


def _figureOf(element, path):
    kind = _attribute(element, 'kind', path, 'Figure')
    if kind not in KINDS:
        raise ValueError('"%s" holds a <Figure kind="%s">: this application '
                         'draws %s.' % (path, kind, ' / '.join(KINDS)))
    _knownChildren(element,
                   ('Quantity', 'TextStyle', 'ColourScale', 'Cursors', 'View',
                    'Errors', 'Window'), path)
    return QVizSessionFigure(
        key=_normalizeKey(_attribute(element, 'key', path, 'Figure')),
        kind=kind,
        quantities=[_quantityOf(child, path)
                    for child in element.findall('Quantity')],
        axis=element.get('axis'),
        tensor=element.get('tensor') == '1',
        cursors=_cursorsOf(element.find('Cursors'), path),
        view=_viewOf(element.find('View'), path),
        errors=_errorsOf(element.find('Errors'), path),
        window=_windowOf(element.find('Window'), path),
        text=tuple(_textStyleOf(child, path)
                   for child in element.findall('TextStyle')),
        scale=_colourScaleOf(element.find('ColourScale'), path))


def _quantityOf(element, path):
    row = _integer(element, 'row', None, path)
    column = _integer(element, 'column', None, path)
    if (row is None) != (column is None):
        raise ValueError('"%s" gives a <Quantity> half a place in the table: it '
                         'names %s without %s.'
                         % (path, 'row' if row is not None else 'column',
                            'column' if row is not None else 'row'))
    _knownChildren(element, ('Style', 'Transform', 'TextStyle', 'Legend'), path)
    return QVizSessionQuantity(
        path=_attribute(element, 'path', path, 'Quantity'),
        occurrence=_integer(element, 'occurrence', 0, path),
        uri=element.get('uri'), row=row, column=column,
        styles=tuple(_styleOf(child, path) for child in element.findall('Style')),
        text=tuple(_textStyleOf(child, path)
                   for child in element.findall('TextStyle')),
        transforms=tuple(_transformOf(child, path)
                         for child in element.findall('Transform')),
        legendNames=tuple(_legendNameOf(child, path)
                          for child in element.findall('Legend')))


def _styleOf(element, path):
    """One trace of one quantity, and what a hand left on it.

    `trace` is required: a style that does not say which trace it dresses would
    have to be applied to all of them, which is how a figure of three rows of one
    quantity comes back with two of them coloured by a click that was on one.
    """
    trace = _integer(element, 'trace', None, path)
    if trace is None:
        raise ValueError('"%s" holds a <Style> with no trace: a style says which '
                         'trace of its quantity it dresses.' % path)
    if trace < 0:
        raise ValueError('"%s" gives a <Style trace="%d">: a trace is ranked from '
                         '0.' % (path, trace))
    attributes = _styleAttributes(element, CURVE_STYLE_ATTRIBUTES, path,
                                  'Style', 'trace')
    if not attributes:
        raise ValueError('"%s" holds a <Style trace="%d"> naming none of %s: it '
                         'styles nothing, and a session that cannot say what was '
                         'set says nothing at all.'
                         % (path, trace, ' '.join(CURVE_STYLE_ATTRIBUTES)))
    return QVizSessionCurveStyle(trace=trace, attributes=attributes)


def _transformOf(element, path):
    """One trace of one quantity, and the affine a hand left on its values.

    `trace` is required for the reason `<Style>` gives: an affine that does not say
    which trace it dresses would have to go on all of them, and a quantity read at
    three rows comes back with three curves scaled by a gesture made on one.

    An element naming neither number is refused as an empty `<Style>` is -- it
    transforms nothing, and a writer that changed its mind is not a file the reader
    should pretend to understand. So is the identity: `(1, 0)` is what a curve the
    drawing left alone answers, and a file that names it for a trace says the curve
    was dressed when nothing was. `factor="0"` is *not* refused: the tool set
    refuses to be *asked* to multiply by nothing, but a flat line is a legitimate
    affine for a window to draw, and a hand correcting a file by hand is entitled to
    the picture it wrote.
    """
    trace = _integer(element, 'trace', None, path)
    if trace is None:
        raise ValueError('"%s" holds a <Transform> with no trace: an affine says '
                         'which trace of its quantity it dresses.' % path)
    if trace < 0:
        raise ValueError('"%s" gives a <Transform trace="%d">: a trace is ranked '
                         'from 0.' % (path, trace))
    for name in element.keys():
        if name not in TRANSFORM_ATTRIBUTES and name != 'trace':
            raise ValueError('"%s" gives a <Transform %s="...">: a transform '
                             'names %s.' % (path, name,
                                            ' '.join(TRANSFORM_ATTRIBUTES)))
    if not any(element.get(name) is not None
               for name in TRANSFORM_ATTRIBUTES):
        raise ValueError('"%s" holds a <Transform trace="%d"> naming none of %s: '
                         'it transforms nothing, and a session that cannot say '
                         'what was set says nothing at all.'
                         % (path, trace, ' '.join(TRANSFORM_ATTRIBUTES)))
    factor = (_number(element, 'factor', path)
              if element.get('factor') is not None else 1.0)
    offset = (_number(element, 'offset', path)
              if element.get('offset') is not None else 0.0)
    if factor == 1.0 and offset == 0.0:
        raise ValueError('"%s" gives a <Transform trace="%d"> whose affine is '
                         '(1, 0): that is the scale a curve the hand left alone '
                         'is drawn at, and a file says what was set.'
                         % (path, trace))
    return QVizSessionTransform(trace=trace, factor=factor, offset=offset)


def _legendNameOf(element, path):
    """One trace of one quantity, and the name a hand gave its legend.

    `trace` is required for the reason `<Style>` gives: a name that does
    not say which trace it dresses would have to go on all of them, and a
    quantity read at three rows comes back with three curves renamed by a
    gesture made on one. An element naming no text, or a blank one, is
    refused as an empty `<Transform>` is: it renames nothing, and a legend
    that says nothing is not a name. Unknown attributes are refused, as
    they are for a transform.
    """
    trace = _integer(element, 'trace', None, path)
    if trace is None:
        raise ValueError('"%s" holds a <Legend> with no trace: a name says '
                         'which trace of its quantity it dresses.' % path)
    if trace < 0:
        raise ValueError('"%s" gives a <Legend trace="%d">: a trace is ranked '
                         'from 0.' % (path, trace))
    for name in element.keys():
        if name not in ('trace', 'text'):
            raise ValueError('"%s" gives a <Legend %s="...">: a legend name '
                             'names trace and text.' % (path, name))
    text = element.get('text')
    if text is None or not text.strip():
        raise ValueError('"%s" holds a <Legend trace="%d"> naming no text: it '
                         'renames nothing, and a legend that says nothing is '
                         'not a name.' % (path, trace))
    return QVizSessionLegendName(trace=trace, text=text)


def _textStyleOf(element, path):
    """One label of a figure or a panel, and the text and font a hand left on it."""
    side = _attribute(element, 'side', path, 'TextStyle')
    if side not in TEXT_SIDES:
        raise ValueError('"%s" styles the text of a side named "%s": a plot item '
                         'labels %s.' % (path, side, ' / '.join(TEXT_SIDES)))
    attributes = _styleAttributes(element, TEXT_STYLE_ATTRIBUTES, path,
                                  'TextStyle', 'side')
    if not attributes:
        raise ValueError('"%s" holds a <TextStyle side="%s"> naming none of %s: '
                         'it styles nothing.'
                         % (path, side, ' '.join(TEXT_STYLE_ATTRIBUTES)))
    return QVizSessionTextStyle(side=side, attributes=attributes)


def _colourScaleOf(element, path):
    """The colours of a picture window and the range they span, or nothing.

    Either half on its own is a whole answer, and a file that names neither is a
    writer that changed its mind -- so it is refused, as an empty `<Style>` is.
    A `map` left empty is the same case in another spelling: `mapNamed('')` would
    refuse it later, with a sentence about a name, over a file that never wrote
    one. `low > high` is refused here rather than handed to pyqtgraph, which
    answers the midpoint of the two -- a range nobody wrote.
    """
    if element is None:
        return None
    _knownChildren(element, (), path)
    for name in element.keys():
        if name not in COLOUR_SCALE_ATTRIBUTES:
            raise ValueError('"%s" gives a <ColourScale %s="...">: a colour scale '
                             'names %s.'
                             % (path, name, ' '.join(COLOUR_SCALE_ATTRIBUTES)))
    colorMap = element.get('map')
    if 'map' in element.keys() and not (colorMap or '').strip():
        raise ValueError('"%s" gives a <ColourScale map="">: a map is named, or '
                         'the level range is, or the element says nothing.' % path)
    low = (_number(element, 'low', path)
           if element.get('low') is not None else None)
    high = (_number(element, 'high', path)
            if element.get('high') is not None else None)
    if low is None and high is None and colorMap is None:
        raise ValueError('"%s" holds a <ColourScale> naming none of %s: it says '
                         'nothing about how a picture is drawn.'
                         % (path, ' '.join(COLOUR_SCALE_ATTRIBUTES)))
    if low is not None and high is not None and low > high:
        raise ValueError('"%s" gives a <ColourScale low="%r" high="%r">: a range '
                         'runs from its low end to its high one.'
                         % (path, low, high))
    return QVizSessionColourScale(map=colorMap, low=low, high=high)


def _styleAttributes(element, allowed, path, tag, identifier):
    """The attributes of a style element, refusing one the format does not know.

    An unknown attribute is a name misspelled by a writer, and dropping it is a
    style that silently stops being put back -- which is the same failure this
    module refuses for an unknown *element*, one level deeper. `identifier` is the
    one attribute that says *which* thing is styled (`trace`, `side`) and is not
    part of the answer.
    """
    for name in element.keys():
        if name not in allowed and name != identifier:
            raise ValueError('"%s" gives a <%s %s="...">: a style names %s.'
                             % (path, tag, name, ' '.join(allowed)))
    return dict((name, element.get(name))
                for name in allowed if element.get(name) is not None)


def _cursorsOf(element, path):
    """The band of sliders a figure had, and where each stood.

    An absent `<Cursor index>` is refused rather than defaulted: a slider whose
    index nobody set is the silent assumption this element exists to remove, and
    the index the tree stands on is not what the user left on screen.
    """
    if element is None:
        return None
    _knownChildren(element, ('Cursor',), path)
    cursors = []
    for child in element.findall('Cursor'):
        key = cursorKeyOf(_attribute(child, 'key', path, 'Cursor'), path)
        index = _integer(child, 'index', None, path)
        if index is None:
            raise ValueError('"%s" holds a <Cursor key="%s"> with no index: the '
                             'file says which axis to move and not where.'
                             % (path, cursorKeyText(key)))
        cursors.append(QVizSessionCursor(key=key, index=index))
    return QVizSessionCursors(folded=_flag(element, 'folded', path, 'Cursors'),
                              cursors=cursors)


def _viewOf(element, path):
    """The range a window was looking at.

    The four numbers go together or the element is refused: half a range is a
    range along one axis only, and pyqtgraph would then answer for the other one
    whatever the drawing chose -- which is the guess this file does not make.
    """
    if element is None:
        return None
    _knownChildren(element, (), path)
    numbers = {}
    for name in ('x0', 'x1', 'y0', 'y1'):
        if element.get(name) is None:
            raise ValueError('"%s" gives a <View> with no %s: a range names the '
                             'two ends of both axes.' % (path, name))
        numbers[name] = _number(element, name, path)
    return QVizSessionView(
        autoX=_flag(element, 'autoX', path, 'View', default=True),
        autoY=_flag(element, 'autoY', path, 'View', default=True),
        xInverted=_flag(element, 'xInverted', path, 'View'),
        yInverted=_flag(element, 'yInverted', path, 'View'), **numbers)


def _errorsOf(element, path):
    """Which of the three right-click lines the user had switched on."""
    if element is None:
        return None
    _knownChildren(element, (), path)
    word = element.get('bars')
    bars = None
    if word is not None:
        if word == BARS_ALL:
            bars = 1
        elif word.startswith(BARS_STEP):
            bars = _integer(element, 'bars', path=path, prefix=BARS_STEP)
            if bars < 1:
                raise ValueError('"%s" asks for %s%d: a slicing step of less '
                                 'than one sample is the whole curve, which '
                                 '%s already says.'
                                 % (path, BARS_STEP, bars, BARS_ALL))
        else:
            raise ValueError('"%s" asks for bars="%s": a session names %s, or '
                             '%sN with N the step between two bars.'
                             % (path, word, BARS_ALL, BARS_STEP))
    return QVizSessionErrors(bars=bars,
                             bands=_flag(element, 'bands', path, 'Errors'))


def _windowOf(element, path):
    """Where the window sat, maximized, hidden.

    The four numbers go together: three of them and `setGeometry` is asked for a
    size of none, which is what a `<Window>` missing its height would become --
    and that refusal would land in the restore, far from the line of the file
    that caused it.
    """
    if element is None:
        return None
    _knownChildren(element, (), path)
    place = {}
    for name in ('x', 'y', 'w', 'h'):
        if element.get(name) is None:
            raise ValueError('"%s" gives a <Window> with no %s: a place names '
                             'where the window sits and how big it is.'
                             % (path, name))
        place[name] = _integer(element, name, path=path)
    return QVizSessionWindow(
        maximized=_flag(element, 'maximized', path, 'Window'),
        hidden=_flag(element, 'hidden', path, 'Window'), **place)


def _slices(element, path):
    word = element.get('slices', FIRST)
    if word in SLICE_WORDS:
        return word
    if word.startswith(INDEX_PREFIX):
        _integer(element, 'slices', path=path, prefix=INDEX_PREFIX)
        return word
    raise ValueError('"%s" asks for slices "%s": a session names %s, or %sN with '
                     'N the index of the slice to keep.'
                     % (path, word, ' / '.join(SLICE_WORDS), INDEX_PREFIX))


def _knownChildren(element, allowed, path):
    """Refuse an element this format does not know, by name.

    A misspelled `<Selections>` used to be read as "no selection at all", which
    is how a session file comes back describing less than it says.
    """
    for child in element:
        if child.tag not in allowed:
            raise ValueError('"%s" holds a <%s> where this application expects '
                             '%s.' % (path, child.tag,
                                      ' / '.join('<%s>' % name
                                                 for name in allowed)))


def _attribute(element, name, path, tag):
    value = element.get(name)
    if value is None:
        raise ValueError('"%s" holds a <%s> with no %s: the session cannot be '
                         'restored without it.' % (path, tag, name))
    return value


def _integer(element, name, default=0, path=None, prefix=''):
    """An integer attribute, refused by naming the file and what it said."""
    text = element.get(name)
    if text is None:
        return default
    try:
        return int(text[len(prefix):] if prefix else text)
    except ValueError:
        raise ValueError('"%s" gives %s="%s", which is not a number.'
                         % (path, name, text))


def _number(element, name, path):
    """A float attribute -- an end of a range -- refused the same way."""
    text = element.get(name)
    try:
        return float(text)
    except (TypeError, ValueError):
        raise ValueError('"%s" gives %s="%s", which is not a number.'
                         % (path, name, text))


def _flag(element, name, path, tag, default=False):
    """A `0`/`1` attribute.

    A word is refused rather than read as truthy: `autoX="no"` answered True for
    any non-empty string, which is how a file that means "leave this axis alone"
    ends up pinning a range nobody asked for.
    """
    text = element.get(name)
    if text is None:
        return default
    if text == '1':
        return True
    if text == '0':
        return False
    raise ValueError('"%s" gives %s="%s" on a <%s>: this file writes 0 or 1 for '
                     'a yes or a no.' % (path, name, text, tag))


def _indent(element, level=0):
    """Line breaks and indentation, so a session stays readable by hand."""
    padding = '\n' + level * '  '
    if len(element):
        if not element.text or not element.text.strip():
            element.text = padding + '  '
        if not element.tail or not element.tail.strip():
            element.tail = padding
        for child in element:
            _indent(child, level + 1)
        if not element.tail or not element.tail.strip():
            element.tail = padding
    elif level and (not element.tail or not element.tail.strip()):
        element.tail = padding
