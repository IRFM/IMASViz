# Copyright holders : Commissariat à l'Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""The page a report is, written once for every report of the application.

A report is a self-contained HTML file under ``~/.imasviz/reports``: its own
style inline, its picture of a window as a base64 PNG, nothing to fetch, and
it opens the same offline as it does on the node. Eight gestures write one
(``generate_report`` with its three scopes, ``find_plasma_phases``,
``events_report``, ``coupling_report``, the spectrum page and the campaign
trend), and each of them had been writing the whole page itself: the same
``<!doctype html>``, the same four head lines, the same title and timestamped
subtitle, the same ``<table>``/``<tr>`` arithmetic, the same ``OSError``
refusal, seven times over. A page that wanted a new column found the column;
a page that wanted the *look* to change had to be found seven times first.

So the page is here and the reports keep their tables. What is shared: the
head and the foot, the sheet, the title, the subtitle (and its stamp), the
picture, a section heading, a table, a two-column table of one value per
label, a note, a refusal, the cells and their escaping, and the write. What
stays with each report: which tables it holds, what its columns are called,
and the sentence under each heading -- what a report *says* is not what a
report *looks like*.

One rule the cells carry: a cell takes the words it prints and escapes them,
so a path or a documentation with a ``&`` or a ``<`` in it cannot end the
table. The two places that hand over markup the application built itself --
a header label with its ``x&nbsp;min``, a dictionary description with its
status span -- say so in the name (``table``/``rich``), and those two are
written by the code, never read off a case.

The one block of a page that is not a read is the caller's ``comment``: the
words said about the readings while the page was asked for. It is the reason
that block carries a label naming it as what was *said*, not what was
measured -- a page whose prose wears the same dress as its tables reads as a
page of measurements, and the grounding rule of every report ("only what a
read answered this run") would be quietly gone. It is read by ``rich``, the
one reading the transcript and the notes window already share, so the words
arrive with the same markup as the assistant's own answer, links gated to the
schemes a reader can open, and nothing of them reaching a tag.
"""

import base64
import html
import time

from imasviz.VizAgent.rich import noteToHtml

# The little style every report wears: self-contained, no fetch, the same
# ground on every page. `.ref` is the word for what the read refused or
# found empty, so the page says so in the same colour a refusal does. It is
# here rather than in `core` because the cells below are what put those
# classes on their `<td>`: the sheet and the cells are one pair, and a page
# that changes its look changes them together.
#
# The three `.cmt`/`.say` rules at the end are the dress of the comment
# block, and they are scoped to it on purpose: a page writes no `<code>`,
# no `<pre>` and no link anywhere else, so a bare `code { ... }` rule would
# be a rule matching nothing until the day someone puts a path in a table
# cell and wonders why it changed size. The five values are the manual's
# **light** tokens (`--accent` #0b7285, `--surface-alt` #f7f9fa, `--field`
# #f4f7f8, `--line-soft` #eaeff1, `--ink-soft` #4a5560), not new colours --
# and the light set is the right one: a report page is a white page, whatever
# theme the application that wrote it wears.
REPORT_CSS = """
body { font-family: Cantarell, 'Open Sans', 'DejaVu Sans', sans-serif;
       margin: 2rem; color: #182430; background: #ffffff; }
table { border-collapse: collapse; width: 100%; }
th, td { border: 1px solid #dde3e7; padding: .35rem .6rem;
         text-align: left; font-size: .95rem; }
th { background: #f0f4f5; }
h2 { margin-top: 1.8rem; border-bottom: 1px solid #dde3e7; padding-bottom: .2rem; }
.q  { font-family: 'DejaVu Sans Mono', monospace; font-size: .85rem; }
.s  { font-variant-numeric: tabular-nums; }
.doc { font-family: Cantarell, 'Open Sans', 'DejaVu Sans', sans-serif;
       font-size: .85rem; color: #4a5560; margin-top: .2rem; }
.st { font-style: italic; }
img { max-width: 90%; border: 1px solid #dde3e7; margin-bottom: 1.2rem; }
.sub { color: #5a6672; margin-top: .1rem; }
.ref { color: #a03030; }
.cmt { border-left: 3px solid #0b7285; background: #f7f9fa;
       padding: .6rem .9rem; margin: 1.1rem 0 1.5rem; }
.cmt .lbl { margin: 0; font-size: .78rem; letter-spacing: .05em;
            text-transform: uppercase; color: #4a5560; }
.say { margin-top: .45rem; line-height: 1.5; }
.say code { font-family: 'DejaVu Sans Mono', monospace; font-size: .86em;
            background: #f4f7f8; border: 1px solid #eaeff1;
            border-radius: 3px; padding: 0 .32em; word-break: break-word; }
.say pre { font-family: 'DejaVu Sans Mono', monospace; font-size: .84rem;
           background: #f4f7f8; border: 1px solid #eaeff1; border-radius: 4px;
           padding: .5rem .7rem; margin: .5rem 0; overflow-x: auto; }
.say a { color: #0b7285; }
"""

# The label of the caller's own words. It is not decoration: a sentence on a
# report page sits next to a table of numbers read off a case, and unless the
# page says which of the two was measured, the prose reads as one.
#
# It names no writer, and that is deliberate: those words reach the box from
# the agent -- the answer that says what the readings show -- and from the
# application, where the same box is filled by the hand that asked for the
# report. A label claiming the assistant wrote what a user typed would be the
# page lying about the one block that is not a measurement.
COMMENT_LABEL = "what was said about these readings — not a measurement"


def reportFolder():
    """The folder every report of the application is written to and read from.

    One function names it, because two readers must agree on it: the gesture
    that writes a page, and the window that lists what is on disk. A folder
    computed twice is a browser showing an empty list beside a folder full of
    pages -- and the guard against a missing ``HOME`` is then the same one,
    said the same way.
    """
    import os

    home = os.environ.get('HOME')
    if not home:
        raise ValueError(
            'No HOME in the environment: the reports folder under '
            'it cannot be named.')
    folder = os.path.join(home, '.imasviz', 'reports')
    if not os.path.isdir(folder):
        os.makedirs(folder)
    return folder


def shown(value):
    """A number as the page prints it, or the dash when the read answered none.

    The dash, not a zero and not a blank: an analysis that found nothing for
    one of its numbers says so, and the reader must not read a gap in the
    page as a measurement of nothing.
    """
    if value is None:
        return '—'
    return ('%g' % float(value)) if isinstance(value, float) else str(value)


def quantity(value, note=''):
    """A cell naming a quantity -- a path, an IDS, a signal.

    Monospaced, because it is read character by character, and broken anywhere
    so a long path stays on the page. `note` is markup the application built
    (the dictionary description of chantier A), printed under the path.
    """
    return '<td class="q">%s%s</td>' % (html.escape(str(value)), note)


def value(value):
    """A cell holding what a read answered: a number, a unit, a count."""
    return '<td class="s">%s</td>' % html.escape(shown(value))


def plain(value):
    """A cell holding a word the page chose, with no class of its own."""
    return '<td>%s</td>' % html.escape(str(value))


def flag(value):
    """A cell the page refuses to draw normally: no data, no value, no state.

    Red because it is the answer the reader has to notice, not a value they
    have to read.
    """
    return '<td class="ref">%s</td>' % html.escape(str(value))


def rich(markup):
    """A cell holding markup the application built and escaped itself.

    The one cell that does not escape: it is given what ``description`` and
    friends returned, never what a case holds.
    """
    return '<td>%s</td>' % markup


def escape(text):
    """The standard escaping, for the one page that writes markup by hand.

    That is the campaign page and its inline ``<svg>``, which needs a leaf's
    path inside an attribute. Every other word of a page goes through a cell
    or a line above, which escapes it; naming the call here keeps the escaping
    of a page in one module.
    """
    return html.escape(str(text))


def description(documentation, status):
    """What the data dictionary says a quantity is, as markup.

    The documentation as the dictionary spells it, and -- only when the
    dictionary names one -- the lifecycle status in italics, because
    ``obsolescent`` and ``alpha`` are a note about the name, not a
    measurement. Nothing is returned when the dictionary says nothing: an
    empty answer is not a claim that a quantity is undocumented, and a blank
    status on the 7109 of 7203 elements that carry none would read as the
    dictionary vouching for the quantity.
    """
    words = []
    if documentation:
        words.append(html.escape(documentation))
    if status:
        words.append('<span class="st">%s</span>' % html.escape(status))
    return ' '.join(words)


def descriptionNote(documentation, status):
    """The same two words as a block under a path -- or nothing at all."""
    words = description(documentation, status)
    return '<div class="doc">%s</div>' % words if words else ''


class ReportDocument:
    """One report page, built part by part and written once.

    ``title`` heads the window and the page; ``heading`` is what the page
    says at its top when that is spelled other than the title. ``sub`` is the
    line the reader scans first -- the case, the moment, how many things were
    read -- and ``stamp`` puts the writing time behind it, which is what a
    page of statistics needs (the numbers belong to the session that read
    them) and a page of one analysis's result does not (it belongs to the
    read).

    ``comment`` is the caller's own words about these readings, and it is a
    constructor argument rather than a method because its place is the page's
    structure: under the title, above every table. A writer cannot put it in
    the wrong place, and a page cannot grow a second one. Nothing is written
    when it says nothing, which is the house rule for an empty answer: a
    label with no words under it would be the page claiming a comment it was
    not given.
    """

    def __init__(self, title, sub='', heading=None, stamp=False,
                 comment=None):
        line = html.escape(sub)
        if stamp:
            line += ' — %s' % time.strftime('%Y-%m-%d %H:%M:%S')
        self._parts = [
            '<!doctype html>',
            '<html lang="en"><head><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, '
            'initial-scale=1">',
            '<title>%s</title><style>%s</style></head><body>'
            % (html.escape(title), REPORT_CSS),
            '<h1>%s</h1>' % html.escape(heading if heading is not None
                                        else title),
            '<p class="sub">%s</p>' % line,
        ]
        words = self._spoken(comment)
        if words:
            self._parts.append('<div class="cmt"><p class="lbl">%s</p>'
                               '<div class="say">%s</div></div>'
                               % (html.escape(COMMENT_LABEL), words))

    @staticmethod
    def _spoken(comment):
        """The caller's words, read as the transcript reads its own, or an
        empty string when there are none to say.

        The reading is ``rich.noteToHtml``, the one the agent's window and the
        notes window already use: ``**bold**``, `code`, a fence, a link -- and
        the links gated to the schemes a reader can actually open, because
        these words are given to the page from outside it and a page of case
        data is not a place to run anything. The text arrives as it was typed
        and is never escaped twice, so a ``<`` in it cannot end the block.

        A comment that is not text is refused rather than turned into one:
        ``str(<list>)`` would print brackets and quotes the caller never
        typed, and the block is the one place a page shows words nobody read
        off a case.
        """
        if comment is None:
            return ''
        if not isinstance(comment, str):
            raise ValueError(
                'The comment a report carries is the words said about these '
                'readings, as one text; it was given as a %s.'
                % type(comment).__name__)
        if not comment.strip():
            return ''
        return noteToHtml(comment)

    def image(self, png, alt=None):
        """The picture of a window, inside the file rather than next to it.

        A report whose figure is a sidecar PNG is one moved file away from a
        page of grey boxes, and a report mailed or opened from a notebook has
        no folder to find its picture in.
        """
        self._parts.append(
            '<img alt="%s" src="data:image/png;base64,%s">' % (
                html.escape(alt if alt is not None else ''),
                base64.b64encode(png).decode('ascii')))

    def section(self, text, level=2):
        """A heading, so a page of several tables says which is which."""
        self._parts.append('<h%d>%s</h%d>'
                           % (level, html.escape(str(text)), level))

    def table(self, header, rows):
        """A table: one row of labels, then one row per record.

        `header` is the labels themselves, unescaped: they are spelled in the
        code, which is why one of them may say ``x&nbsp;min``. Each row is a
        list of the cells above, so which column is a path and which is a
        number stays said where the record is built.
        """
        self._parts.append('<table>')
        self._parts.append('<tr>%s</tr>'
                           % ''.join('<th>%s</th>' % label
                                     for label in header))
        for row in rows:
            self._parts.append('<tr>%s</tr>' % ''.join(row))
        self._parts.append('</table>')

    def keyTable(self, rows):
        """A table of one value per label -- what an analysis measured.

        The label is a row header rather than a column, because there is one
        number per line and no reader scans a table sideways to find the
        three numbers they came for.
        """
        self._parts.append('<table>')
        for label, cell in rows:
            self._parts.append('<tr><th>%s</th>%s</tr>'
                               % (html.escape(str(label)), cell))
        self._parts.append('</table>')

    def note(self, text):
        """A line of prose the page adds beside its tables."""
        self._parts.append('<p class="sub">%s</p>' % html.escape(str(text)))

    def refusal(self, text):
        """A line saying that a part of the page has nothing to show.

        The page keeps the heading and says why the table is missing rather
        than dropping it: a report that silently has no section reads as a
        case that holds no such thing.
        """
        self._parts.append('<p class="ref">%s</p>' % html.escape(str(text)))

    def raw(self, markup):
        """Markup only the page itself writes -- the trend's inline ``<svg>``.

        Nothing on this path is read off a case; that is what makes it raw.
        """
        self._parts.append(markup)

    def write(self, path):
        """The file, or a refusal naming the file and why it failed.

        The page is closed here rather than by the last part: a writer that
        adds a section never has to remember that the document ends, and a
        page that does not is a page a browser finishes by guessing.
        """
        try:
            with open(path, 'w', encoding='utf-8') as file:
                file.write('\n'.join(self._parts + ['</body></html>']))
        except OSError as error:
            raise ValueError('The report could not be written to %s: %s'
                             % (path, error))
