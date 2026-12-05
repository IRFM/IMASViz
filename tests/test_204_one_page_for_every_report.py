# Copyright holders : Commissariat à l'Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""Eight report gestures, one page.

A report page is a head (the doctype, the viewport, the title, the style), a
subtitle saying what was read and when, a body of tables, and a foot. Until
now every one of the seven writers spelled all of that itself: the same four
head lines seven times, the same ``<table>``/``<tr>`` arithmetic seven times,
the same ``OSError`` refusal spelled three ways. A page that wanted a new
look had to be found seven times before it could be changed once -- and the
drift had already started, two of the seven writing the refusal of a failed
write in lowercase and one naming the report inside the sentence.

So the page lives in ``report_document`` and the reports keep their tables.
What this file pins:

* no module of the package writes an HTML page of its own, nor defines a
  style sheet of its own -- the guard, so a seventh skeleton cannot come
  back by copy-paste;
* what the page promises: one head, one foot, one style, the timestamp only
  when the page belongs to a session rather than to one read;
* what a cell promises: the words it prints are escaped, and a read that
  answered nothing prints the dash, which is not the same word as zero;
* that the seven pages still say what they said: each is written from a stub
  answer and keeps its own heading, its own columns and its own distinguishing
  mark -- the campaign's inline picture, the inventory's documentation column,
  the statistical page's units.
"""

import os

from imasviz.VizAgent import report_document as report
from imasviz.VizAgent.core import McpGuiCore

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The one module allowed to spell a page.
PAGE = os.path.join('imasviz', 'VizAgent', 'report_document.py')

# The four lines every page opens with, up to its own title. Spelled here and
# not read off the builder, so a page that moved its style or dropped the
# viewport is caught rather than matched by whatever the builder does today.
HEAD = ('<!doctype html>\n'
        '<html lang="en"><head><meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<title>')


def _sources():
    for dirpath, _, fileNames in os.walk(os.path.join(REPO, 'imasviz')):
        for name in fileNames:
            if name.endswith('.py'):
                yield os.path.join(dirpath, name)


def _relpath(source):
    return os.path.relpath(source, REPO)


# -- the guard: one page, one sheet ----------------------------------------

def test_no_module_of_the_package_writes_a_page_of_its_own():
    """The seven copies are gone and none may come back by copy-paste.

    Read as a line scan of the sources rather than as a syntax tree: what is
    refused is a literal, and the only prose that spells ``<!doctype html>``
    is the record of the seven inside the one module that is allowed to. The
    scan is case sensitive on purpose -- the session file has an element it
    calls ``<Style>``, and that has nothing to do with a page's sheet.
    """
    offenders = []
    for source in _sources():
        if _relpath(source) == PAGE:
            continue
        with open(source, encoding='utf-8') as handle:
            text = handle.read()
        if '<!doctype html>' in text or '<style>' in text:
            offenders.append(_relpath(source))
    assert offenders == [], \
        'a module writes an HTML page of its own: %s' % ', '.join(offenders)


def test_the_sheet_of_the_pages_is_defined_once():
    """The style moved here, and `core` does not keep a copy of it.

    A second sheet is how a page ends up with the look of another page: the
    classes a cell puts on its ``<td>`` (``q``, ``s``, ``ref``, ``doc``) are
    the classes the sheet styles, so the pair has to stay in one file.
    """
    import ast

    defined = []
    for source in _sources():
        with open(source, encoding='utf-8') as handle:
            tree = ast.parse(handle.read())
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assign):
                continue
            for target in node.targets:
                if isinstance(target, ast.Name) \
                        and target.id.endswith('REPORT_CSS'):
                    defined.append('%s:%d' % (_relpath(source), node.lineno))
    assert len(defined) == 1 and defined[0].startswith(PAGE + ':'), \
        'a style sheet for a report page outside %s: %s' \
        % (PAGE, ', '.join(defined))


# -- what the page promises ------------------------------------------------

def test_a_page_has_one_head_one_body_and_one_foot(tmp_path):
    """The shape, whatever the body holds.

    A page with two heads is what a merged writer produces; a page without
    the viewport meta is a page that opens at 800 pixels on a tablet.
    """
    document = report.ReportDocument('the title', 'the case · 49 samples')
    document.section('A table')
    document.table(['quantity', 'n'],
                   [[report.quantity('equilibrium.time'), report.value(49)]])
    path = str(tmp_path / 'shape.html')
    document.write(path)
    with open(path, encoding='utf-8') as handle:
        text = handle.read()

    assert text.startswith(HEAD), 'the page does not open the shared way'
    assert text.count('<!doctype html>') == 1
    assert text.count('<style>') == 1, 'the sheet is inlined more than once'
    assert report.REPORT_CSS in text, 'the page wears another sheet'
    assert '</style></head><body>' in text
    assert text.count('<h1>') == 1
    assert text.endswith('</body></html>'), 'the page is left unclosed'


def test_a_page_of_a_session_says_when_it_was_written(tmp_path):
    """The stamp, and why it is not on every page.

    A page of statistics belongs to the session that read the values, so it
    says when; a page of one analysis belongs to the read, and a time that
    did not produce the numbers is a time the reader has to discount.
    """
    def sub(stamp):
        path = str(tmp_path / ('stamp-%s.html' % stamp))
        document = report.ReportDocument('t', 'the case', stamp=stamp)
        document.write(path)
        with open(path, encoding='utf-8') as handle:
            return handle.read()

    assert 'the case — ' in sub(True), 'the stamped page says no time'
    assert 'the case —' not in sub(False), \
        'a page of one read carries a time it did not happen at'


def test_the_words_a_cell_prints_are_escaped():
    """A path or a documentation with a `<` in it may not end the table.

    `rich` is the one cell that does not escape, and it takes only markup the
    application built -- the dictionary description, with its status span
    already escaped inside it.
    """
    assert report.quantity('a<b & "c"') == \
        '<td class="q">a&lt;b &amp; &quot;c&quot;</td>'
    assert report.quantity('equilibrium.time', '<div class="doc">x</div>') == \
        '<td class="q">equilibrium.time<div class="doc">x</div></td>'
    assert report.plain('FLT_1D') == '<td>FLT_1D</td>'
    assert report.flag('the case holds no data for it') == \
        '<td class="ref">the case holds no data for it</td>'
    assert report.rich('<span class="st">alpha</span>') == \
        '<td><span class="st">alpha</span></td>'
    assert report.escape('a & b') == 'a &amp; b'


def test_a_number_the_read_did_not_answer_is_a_dash(tmp_path):
    """The dash is not a zero and not a blank.

    The analysis answers `None` for a period a series has no rhythm in, and a
    page that printed `None` there would be a page claiming a number it does
    not have. `McpGuiCore._num` is the same call, because the gestures and the
    page may not spell one measurement two ways.
    """
    for given in (None, 0, 49, 1.5, '9e+40'):
        assert McpGuiCore._num(given) == report.shown(given)
    assert report.shown(None) == '—'
    assert report.value(None) == '<td class="s">—</td>'
    assert report.shown(0.0) == '0'


def test_a_part_of_a_page_that_is_missing_keeps_its_heading(tmp_path):
    """The heading stays and the reason goes under it, in red.

    Dropping the section is the silent failure: a report with no signal table
    reads as a case holding no signal, which is a different statement, and a
    wrong one.
    """
    document = report.ReportDocument('t', 'sub')
    document.section('Available signals — 0', level=3)
    document.refusal('the tree carries it in no blue leaf & says so')
    path = str(tmp_path / 'refusal.html')
    document.write(path)
    with open(path, encoding='utf-8') as handle:
        text = handle.read()

    assert '<h3>Available signals — 0</h3>' in text
    assert ('<p class="ref">the tree carries it in no blue leaf &amp; says '
            'so</p>') in text


def test_a_page_that_cannot_be_written_refuses_by_naming_the_file(tmp_path):
    """The write is a system call, and its failure is a named refusal."""
    missing = str(tmp_path / 'no-such-folder' / 'report.html')
    try:
        report.ReportDocument('t', 'sub').write(missing)
    except ValueError as error:
        assert missing in str(error), \
            'the refusal does not name the file it could not write: %s' % error
    else:
        raise AssertionError('writing into no folder did not refuse')


# -- and what each of the seven pages still says ---------------------------

def _pages(tmp_path):
    """The seven pages, each written from a stub answer of its own.

    Stubbed rather than read off a case on purpose: what is pinned here is the
    page, and a page must keep its shape whatever the case under it. The
    numbers are the ones a stub answers, never a measurement.
    """
    core = McpGuiCore()
    written = {}

    def write(name, call):
        path = str(tmp_path / (name + '.html'))
        call(path)
        with open(path, encoding='utf-8') as handle:
            written[name] = handle.read()

    stats = {'n': 49, 'x0': 0.0, 'x1': 4.8, 'min': -1.0, 'max': 1.0,
             'mean': 0.0, 'std': 0.5, 'nan': 0, 'inf': 0}
    write('plot', lambda path: core._writeReport(
        path, 'Curves', 'a case', None,
        [('equilibrium.time', stats, ('Generic time', 's', '')),
         ('equilibrium.time_slice[0].gap', stats, ('', '', ''))]))
    write('case_ids', lambda path: core._writeIdsReport(
        path, 'The case', 'west 54924',
        [{'name': 'equilibrium', 'held': [0], 'loaded': [0],
          'state': 'loaded'},
         {'name': 'wall', 'held': [0], 'loaded': [0], 'state': 'loaded'},
         {'name': 'interferometer', 'held': [], 'loaded': [],
          'state': 'the case holds no data for it'}],
        [{'ids': 'equilibrium', 'occurrence': 0,
          'properties': [('version_put', 'TXT', '3.35.0', True),
                         ('homogeneous_time', 'INT', '0', False)],
          'propertiesNote': '',
          'signals': [{'data_name': 'global_quantities.ip',
                       'data_type': 'FLT_0D', 'units': 'A',
                       'documentation': 'Plasma current',
                       'status': 'obsolescent'}]},
         {'ids': 'wall', 'occurrence': 0, 'properties': None,
          'propertiesNote': 'the header of that occurrence was never read',
          'signals': []}]))
    write('phases', lambda path: core._writePhasesReport(
        path, 'imas:hdf5?path=/case', {
            'window': (0.0, 5.0),
            'segments': [{'t0': 0.0, 't1': 2.0, 'duration': 2.0,
                          'labels': ['current start']},
                         {'t0': 2.0, 't1': 5.0, 'duration': 3.0,
                          'labels': []}],
            'signals': [{'name': 'ip',
                         'plateaus': [{'t0': 2.0, 't1': 5.0, 'value': 1.0,
                                       'duration': 3.0}]},
                        {'name': 'n_e', 'plateaus': []}],
        }, [{'name': 'ip'}], None))
    write('events', lambda path: core._writeEventReport(
        path, 'lh', 'imas:hdf5?path=/case', 'magnetics/ip', {
            'count': 1, 'kind': 'lh',
            'events': [{'t': 1.2, 'value': 0.4, 'direction': 'rise'}],
            'period': {'span': 4.0, 'period_mean': None, 'period_min': None,
                       'period_max': None, 'mean_rate_hz': 0.25},
        }, None))
    write('coupling', lambda path: core._writeCouplingReport(
        path, 'imas:hdf5?path=/case', {
            'valid_fraction': 0.9, 'max': 1.0, 'min': -0.2,
            'window_samples': 100,
        }, 'rolling', 'magnetics/ip', 'core_profiles/n_e', 80.0, None))
    write('spectrum', lambda path: core._writeSpectrumReport(
        path, 'imas:hdf5?path=/case', 'magnetics/bpol', {
            'dominant': {'frequency': 12.5, 'period': 0.08},
            'samples': 1024,
            'peaks': [{'frequency': 12.5, 'period': 0.08, 'power': 3.0,
                       'fraction': 0.5},
                      {'frequency': 25.0, 'period': 0.04, 'power': 1.0,
                       'fraction': None}],
            'total_power': 6.0,
        }, {'band': (10.0, 30.0), 'fraction': 0.75}, None, None))
    write('campaign', lambda path: core._writeCampaignReport(
        path, 'core_profiles/n_e', [
            {'value': 1.0, 'uri': 'imas:hdf5?path=/case/1'},
            {'value': 2.0, 'uri': 'imas:hdf5?path=/case/2'},
        ], {'min': 1.0, 'max': 2.0, 'change': 1.0, 'slope': 1.0,
            'direction': 'rising', 'argmin': 0, 'argmax': 1}))
    return written


def test_every_page_wears_the_same_head(tmp_path):
    """The seven pages, one head.

    The head is compared as the four lines before the title, so a page whose
    head drifted is a page that stopped being the same artifact. The drift is
    not hypothetical: before the page was shared, three of the seven writers
    spelled the refusal of a failed write differently from the other four --
    two in lowercase, one naming its own report inside the sentence -- and
    that is exactly the kind of drift nobody notices until a reader quotes it.
    """
    for name, text in _pages(tmp_path).items():
        assert text.startswith(HEAD), '%s opens another way: %r' \
                                      % (name, text[:120])
        assert report.REPORT_CSS in text, '%s wears another sheet' % name
        assert text.endswith('</body></html>'), '%s is left unclosed' % name


def test_each_page_keeps_what_it_is_there_to_say(tmp_path):
    """The refactor moved the page, not the answer.

    One distinguishing mark per page: the eleven statistics columns and the
    dictionary note, the inventory's documentation column and its red
    no-data state, the phases' plateau sections, the events' spacing line with
    its dash for a period the series has none of, the coupling's one label per
    row, the spectrum's three-decimal share, the campaign's inline picture.
    """
    pages = _pages(tmp_path)

    plot = pages['plot']
    assert '<th>units</th>' in plot and '<th>std</th>' in plot
    assert ('<td class="q">equilibrium.time<div class="doc">Generic time'
            '</div></td><td class="s">s</td>') in plot
    assert plot.count('class="doc"') == 1, \
        'a quantity the dictionary says nothing about printed a note'

    inventory = pages['case_ids']
    assert '<th>documentation</th>' in inventory
    assert ('<td class="q">global_quantities.ip</td><td>FLT_0D</td><td>A'
            '</td><td>Plasma current <span class="st">obsolescent'
            '</span></td>') in inventory
    assert ('<td class="q">version_put</td><td>TXT</td><td>3.35.0</td>'
            in inventory), 'a header field that was read is marked as missing'
    assert ('<td class="q">homogeneous_time</td><td>INT</td>'
            '<td class="ref">0</td>') in inventory, \
        'a header the case left empty prints as a value it is not'
    assert '<td class="s">none</td>' in inventory, \
        'an IDS the case holds no occurrence of is listed with a blank'
    assert ('<td class="ref">the case holds no data for it</td>'
            in inventory), 'an empty IDS is not marked as one'
    assert ('<h3>Available signals — 0</h3>' in inventory
            and 'holds no signal it carries as available' in inventory), \
        'a part of the page with nothing to show dropped its heading'
    assert ('<p class="ref">the header of that occurrence was never read'
            '</p>') in inventory, 'an unread header is not said in words'

    phases = pages['phases']
    assert '<h1>Phases of the shot</h1>' in phases
    assert '<h2>Plateaus of ip</h2>' in phases
    assert '<h2>Plateaus of n_e</h2>' not in phases, \
        'a signal with no plateau got a section'
    assert '<td class="q">—</td>' in phases, \
        'a segment with no phase name printed nothing instead'

    events = pages['events']
    assert '<h1>lh events read off magnetics/ip</h1>' in events
    assert '<th>direction</th>' in events
    assert 'mean spacing — s' in events, \
        'a spacing the read did not answer printed something else'

    coupling = pages['coupling']
    assert ('<tr><th>valid fraction</th><td class="s">0.9</td></tr>'
            in coupling), 'the coupling numbers are no longer one per row'

    spectrum = pages['spectrum']
    assert '<td class="s">0.500</td>' in spectrum, \
        'the share of the power lost the digits it is compared with'
    assert '<td class="s">—</td>' in spectrum, \
        'a peak with no share printed a number'
    assert 'holds 75.0% of it' in spectrum

    campaign = pages['campaign']
    assert '<svg ' in campaign and '<polyline ' in campaign
    assert ('<td class="q">imas:hdf5?path=/case/1</td>' in campaign)
