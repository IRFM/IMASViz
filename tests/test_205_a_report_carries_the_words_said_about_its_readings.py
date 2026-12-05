# Copyright holders : Commissariat à l'Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""The words said about the readings, printed beside them.

A report page used to hold one kind of sentence: what a read answered this
run. That is the grounding rule of every page of this application, and it is
what makes a page worth keeping -- and it is also why a page of numbers alone
answers half of what a user asks for. So a report can now carry the other
half: the caller's own words about the readings it just asked for, given as
the ``comment`` of the call that writes the page, printed under the title and
above every table.

What this file pins, because each half can break on its own:

* the place: under the title, before the tables. Not a method of the
  builder but an argument of it, so a writer cannot put the prose among its
  numbers and a page cannot grow a second block;
* the attribution: the block is labelled as what was *said*, not what was
  measured. Without that label the page's prose wears the dress of its
  tables and the grounding rule is quietly gone;
* the reading: ``rich.noteToHtml``, the one the transcript already uses --
  emphasis, code, a fence, the math carried to unicode, the line breaks kept
  -- and the links gated to the schemes a reader can open, because these
  words arrive from outside the page;
* the silence: no comment, an empty one, a blank one, and the page has no
  block and no label. An empty answer prints nothing here as everywhere;
* the refusal: a comment that is not one text is named by its type, not
  stringified -- the block is the one place a page shows words nobody read
  off a case;
* the plumbing: the eight gestures that write a page take it, the seven
  writers pass it on, and the merged groups carry it through the one seam
  ``resolveCall`` is. Two of the seven pages are reachable under a group
  name only, so a row that declares the word and a seam that drops it look
  identical from the tool listing.
"""

import inspect
import os
import re

from imasviz.VizAgent import report_document as report
from imasviz.VizAgent.core import McpGuiCore
from imasviz.VizAgent.tools import (ACTION_PARAMETERS, REPORT_COMMENT_NOTE,
                                    TOOLS, missingParameters, resolveCall,
                                    unknownParameters)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANUAL_SHEET = os.path.join(REPO, 'doc', 'source', '_static', 'imasviz.css')

# The eight gestures that put a page on disk, and the seven writers those
# gestures hand their tables to. Spelled here because the pair is what has
# to stay whole: a gesture that takes the word and a writer that forgets to
# pass it on answers a page with no block and no complaint.
GESTURES = ('plot_report', 'case_report', 'case_ids_report',
            'find_plasma_phases', 'events_report', 'windowed_coupling',
            'spectrum_report', 'campaign_report')
WRITERS = ('_writeReport', '_writeIdsReport', '_writePhasesReport',
           '_writeEventReport', '_writeCouplingReport', '_writeSpectrumReport',
           '_writeCampaignReport')


def _page(tmp_path, name, document):
    """The written page, as one text."""
    path = str(tmp_path / (name + '.html'))
    document.write(path)
    with open(path, encoding='utf-8') as handle:
        return handle.read()


def _body(text):
    """The page without its sheet, so a rule of the sheet cannot answer a
    question about what is on the page."""
    return text.split('</style></head><body>', 1)[1]


def _document(comment=None):
    """A page with one table, so "before the tables" has a table in front of
    it."""
    document = report.ReportDocument('the shot', 'west 54924 · run 0',
                                     comment=comment)
    document.section('Numbers')
    document.table(['quantity', 'n'],
                   [[report.quantity('equilibrium.time'), report.value(49)]])
    return document


# -- the place and the label ----------------------------------------------

def test_the_words_go_under_the_title_and_above_every_table(tmp_path):
    """The block sits where a reader meets it before the numbers.

    The order is the whole of the placement promise: a page that puts the
    prose after the tables puts it where the reader has already stopped
    reading, and a page that puts it under the subtitle puts it where it
    reads as part of what was read.
    """
    text = _page(tmp_path, 'place',
                 _document('the current holds flat from 2 s on'))
    body = _body(text)
    assert '<div class="cmt">' in body, 'the page carries no comment block'
    assert body.index('<h1>') < body.index('class="sub"') \
        < body.index('class="cmt"') < body.index('<table>'), \
        'the words are not between the title and the tables'
    assert ('<p class="lbl">what was said about these readings'
            ' — not a measurement</p>' in body), 'the block says nothing'
    assert 'the current holds flat from 2 s on' in body


def test_the_block_says_it_was_said_and_not_measured(tmp_path):
    """The label is not decoration.

    A sentence on this page sits a hand's width from a table of values read
    off a case. Unless the page says which of the two was measured, the prose
    borrows the authority of the numbers -- and the grounding rule every
    report is built on ("only what a read answered this run") stops being
    true of the page as a whole.

    The label says who did *not* answer for the words, not who did: the same
    box is now filled by a hand at a menu line as by a prompt, so naming the
    assistant would attribute to the model words a person typed.
    """
    assert 'not a measurement' in report.COMMENT_LABEL
    assert 'assistant' not in report.COMMENT_LABEL.lower() and \
        'agent' not in report.COMMENT_LABEL.lower(), \
        'the label puts the words in a mouth that did not speak them'
    text = _page(tmp_path, 'label', _document('a plausible looking number'))
    body = _body(text)
    assert 'class="lbl"' in body
    assert body.index('class="lbl"') < body.index('a plausible looking number'), \
        'the label stands after the words it is there to qualify'


def test_a_page_nobody_commented_on_carries_no_block(tmp_path):
    """No comment, an empty one, blanks only: nothing is printed.

    The house rule for an empty answer, on the one block of the page that is
    prose: a label with nothing under it is the page claiming a comment it
    was not given, and it costs every report of a session that asked none.
    """
    for given in (None, '', '   ', '\n \n'):
        text = _body(_page(tmp_path, 'silent-%r' % given, _document(given)))
        assert 'class="cmt"' not in text, '%r printed a block' % given
        assert report.COMMENT_LABEL not in text, \
            '%r printed the label with nothing to label' % given


# -- the reading ------------------------------------------------------------

def test_the_words_are_read_the_way_the_transcript_reads_its_own(tmp_path):
    """One reading, not a second one invented for a page.

    The agent's window already reads these words (``rich.toHtml``); the page
    reads them through ``noteToHtml``, the same rules with no ``LLM:``
    lead-in. Two readings is two sets of surprises -- and the math has to be
    carried to unicode here as it is in the panel, because a page of case
    data is opened offline as often as on a browser that composes it.
    """
    text = _body(_page(tmp_path, 'markup', _document(
        'the **flat top** lasts 3 s\n'
        'asked on `core_profiles/n_e`, plateaux above $10^{6}$ A\n'
        '```\nip: 1.0 MA from 2.0 to 5.0 s\n```')))
    assert '<b>flat top</b>' in text, 'the emphasis was not read'
    assert '<code>core_profiles/n_e</code>' in text, 'the path is not code'
    assert '<pre>ip: 1.0 MA from 2.0 to 5.0 s</pre>' in text, 'no fence'
    assert '<br>' in text, 'the line breaks were flattened'
    assert '^' in text and '$' not in text, 'the math was left spelled'
    assert '**' not in text, 'the markup reached the page as typed'


def test_a_link_stands_only_when_a_reader_can_open_it(tmp_path):
    """The page is a file a reader opens; a scheme it cannot open keeps the
    words and loses the click.

    Same gate as the transcript: the caller's words come from outside the
    page, and a report of case data is not a place to run anything.
    """
    text = _body(_page(tmp_path, 'links', _document(
        'see [the manual](https://imas.readthedocs.io) and '
        '[the mail](mailto:a@b.c) and [the trap](javascript:alert(1)) and '
        '[the hole](data:text/html,<b>x</b>)')))
    assert '<a href="https://imas.readthedocs.io">the manual</a>' in text
    assert '<a href="mailto:a@b.c">the mail</a>' in text
    assert '<a href="javascript' not in text and 'alert(1)' not in text
    assert '<a href="data' not in text
    assert 'the trap' in text and 'the hole' in text, \
        'a refused scheme took the words with it'


def test_the_words_cannot_open_a_tag_of_their_own(tmp_path):
    """A comment full of tags costs the page nothing.

    The block is the one place a page writes markup it did not build, so this
    is the assertion that keeps the rest of the promise honest: the page has
    one title, one table, and its foot, whatever the words hold.
    """
    text = _page(tmp_path, 'tags', _document(
        '</div></h1><script>alert(1)</script> <img src=x onerror=1> '
        "it's a quote & an apostrophe"))
    assert '&lt;script&gt;' in text, 'the words reached the page as tags'
    assert '<script>' not in text and '<img' not in text
    assert text.count('<h1>') == 1
    assert text.count('<table>') == 1
    assert text.endswith('</body></html>'), 'the page was left open'
    assert '&amp;' in text and '&#39;' in text


# -- the dress -------------------------------------------------------------

def _commentRules():
    """The part of the sheet that dresses the block -- the tail of REPORT_CSS.

    Sliced rather than matched: the rules above it dress the tables, and the
    question asked here is which rules were added for the prose.
    """
    return report.REPORT_CSS[report.REPORT_CSS.index('.cmt'):]


def test_the_page_styles_the_block_without_restyling_the_tables():
    """``code`` and ``pre`` are styled inside the block and nowhere else.

    A bare ``code { ... }`` rule is a rule that matches nothing today and
    silently changes the size of a path the day someone puts one in a table
    cell with a ``<code>`` in it. The prose is the only place a page writes
    those tags.
    """
    rules = _commentRules()
    for selector in ('.cmt {', '.cmt .lbl {', '.say {', '.say code {',
                     '.say pre {', '.say a {'):
        assert selector in rules, 'the block has no rule for %s' % selector
    bare = re.findall(r'(?m)^[ \t]*(?:code|pre|a)[ \t]*\{', report.REPORT_CSS)
    assert bare == [], 'the sheet styles %s outside the block' % bare


def test_the_block_wears_the_manuals_colours_and_no_other():
    """No new colour for a new block.

    The report sheet and the manual's sheet are the same house palette
    (``test_77`` keeps the application's copy from drifting from the manual's
    token block); a block that invents a value is the start of a third
    palette nobody maintains.
    """
    with open(MANUAL_SHEET, encoding='utf-8') as handle:
        manual = handle.read()
    used = set(re.findall(r'#[0-9a-fA-F]{6}', _commentRules()))
    assert used, 'the block rules name no colour'
    missing = [colour for colour in used if colour.lower() not in manual.lower()]
    assert missing == [], \
        'the block dresses itself in colours the manual does not carry: %s' \
        % ', '.join(missing)


# -- the refusal -----------------------------------------------------------

def test_words_that_are_not_one_text_are_refused_by_naming_them():
    """A list is not a sentence, and ``str()`` would make it look like one.

    The block is the one place a page shows words nobody read off a case, so
    it is the worst place to print brackets and quotes the caller never
    typed. And it is refused at the page, where the shape is known, not at
    the tool surface, where a schema would only say "string".
    """
    for given, word in ((['a', 'list'], 'list'), (7, 'int'),
                        ({'a': 1}, 'dict'), ((1, 2), 'tuple')):
        try:
            report.ReportDocument('t', 'sub', comment=given)
        except ValueError as error:
            assert word in str(error), \
                'the refusal for a %s does not name it: %s' % (word, error)
        else:
            raise AssertionError('a comment given as a %s was accepted' % word)


# -- the plumbing ----------------------------------------------------------

def test_every_page_of_the_application_can_carry_the_words(tmp_path):
    """The seven writers, each given its own words.

    Written from stub answers, like the pages themselves are tested
    elsewhere: what is pinned here is that the words reach the page, for each
    of the seven shapes -- and two of those seven had the plumbing broken in
    opposite directions while this was written. The spectrum writer took the
    word in its body and not in its signature, which answers ``NameError``
    only when the page is actually asked for; the campaign writer took it,
    passed it nowhere, and answered a page with no block and no complaint.
    """
    core = McpGuiCore()

    def write(name, call):
        words = 'the words said about the %s page' % name
        path = str(tmp_path / (name + '.html'))
        call(path, words)
        with open(path, encoding='utf-8') as handle:
            text = handle.read()
        assert '<div class="cmt">' in text, '%s page carries no block' % name
        assert words in text, '%s page lost the words' % name
        assert report.COMMENT_LABEL in text, '%s page hides the label' % name
        assert (text.index('<h1>') < text.index('class="cmt"')
                < text.index('<table>')), \
            '%s page puts the words after its tables' % name

    stats = {'n': 49, 'x0': 0.0, 'x1': 4.8, 'min': -1.0, 'max': 1.0,
             'mean': 0.0, 'std': 0.5, 'nan': 0, 'inf': 0}
    write('plot', lambda path, words: core._writeReport(
        path, 'Curves', 'a case', None,
        [('equilibrium.time', stats, ('Generic time', 's', ''))],
        comment=words))
    write('case_ids', lambda path, words: core._writeIdsReport(
        path, 'The case', 'west 54924',
        [{'name': 'equilibrium', 'held': [0], 'loaded': [0],
          'state': 'loaded'}],
        [{'ids': 'equilibrium', 'occurrence': 0,
          'properties': [('version_put', 'TXT', '3.35.0', True)],
          'propertiesNote': '',
          'signals': [{'data_name': 'global_quantities.ip',
                       'data_type': 'FLT_0D', 'units': 'A',
                       'documentation': 'Plasma current',
                       'status': 'obsolescent'}]}],
        comment=words))
    write('phases', lambda path, words: core._writePhasesReport(
        path, 'imas:hdf5?path=/case', {
            'window': (0.0, 5.0),
            'segments': [{'t0': 0.0, 't1': 5.0, 'duration': 5.0,
                          'labels': ['flat top']}],
            'signals': [{'name': 'ip',
                         'plateaus': [{'t0': 2.0, 't1': 5.0, 'value': 1.0,
                                       'duration': 3.0}]}],
        }, [{'name': 'ip'}], None, comment=words))
    write('events', lambda path, words: core._writeEventReport(
        path, 'lh', 'imas:hdf5?path=/case', 'magnetics/ip', {
            'count': 1, 'kind': 'lh',
            'events': [{'t': 1.2, 'value': 0.4, 'direction': 'rise'}],
            'period': {'span': 4.0, 'period_mean': None, 'period_min': None,
                       'period_max': None, 'mean_rate_hz': 0.25},
        }, None, comment=words))
    write('coupling', lambda path, words: core._writeCouplingReport(
        path, 'imas:hdf5?path=/case', {
            'valid_fraction': 0.9, 'max': 1.0, 'min': -0.2,
            'window_samples': 100,
        }, 'rolling', 'magnetics/ip', 'core_profiles/n_e', 80.0, None,
        comment=words))
    write('spectrum', lambda path, words: core._writeSpectrumReport(
        path, 'imas:hdf5?path=/case', 'magnetics/bpol', {
            'dominant': {'frequency': 12.5, 'period': 0.08},
            'samples': 1024,
            'peaks': [{'frequency': 12.5, 'period': 0.08, 'power': 3.0,
                       'fraction': 0.5}],
            'total_power': 6.0,
        }, {'band': (10.0, 30.0), 'fraction': 0.75}, None, None,
        comment=words))
    write('campaign', lambda path, words: core._writeCampaignReport(
        path, 'core_profiles/n_e', [
            {'value': 1.0, 'uri': 'imas:hdf5?path=/case/1'},
            {'value': 2.0, 'uri': 'imas:hdf5?path=/case/2'},
        ], {'min': 1.0, 'max': 2.0, 'change': 1.0, 'slope': 1.0,
            'direction': 'rising', 'argmin': 0, 'argmax': 1},
        comment=words))


def test_the_eight_gestures_that_write_a_page_take_the_word():
    """The signature, not the wish.

    A gesture that never got the argument is a page with no block and no
    error, which is the failure mode this feature can produce silently --
    and the tool surface would keep offering the word, because the surface
    is generated from the table, not from the core.
    """
    offenders = []
    for name in GESTURES + WRITERS:
        method = getattr(McpGuiCore, name, None)
        if method is None:
            offenders.append('%s is no longer a gesture' % name)
            continue
        if 'comment' not in inspect.signature(method).parameters:
            offenders.append('%s takes no comment' % name)
    assert offenders == [], ', '.join(offenders)


def test_the_four_offers_that_write_a_page_offer_the_word_once():
    """One wording on all four offers, and none of the others.

    The wording is one constant: four schemas spelling the same promise in
    their own words is four promises that drift. And a ``comment`` beside an
    ask that writes no page is refused, not ignored -- the same word names a
    field of an IDS header (``ids_properties.comment``), so a stray has to be
    told where the comment it means is the caller's own.
    """
    offers = {tool['function']['name']
              for tool in TOOLS if 'comment' in
              tool['function']['parameters'].get('properties', {})}
    assert offers == {'generate_report', 'analyze_signal', 'find_plasma_phases',
                      'trend_campaign'}, \
        'the offers that take a comment are %s' % ', '.join(sorted(offers))
    for tool in TOOLS:
        block = tool['function']['parameters'].get('properties', {}).get(
            'comment')
        if block is not None:
            assert block['description'] == REPORT_COMMENT_NOTE, \
                '%s spells the comment another way' \
                % tool['function']['name']
        assert 'comment' not in tool['function']['parameters'].get(
            'required', ()), 'a comment is now obligatory'

    without = [name for name in ('plot_one', 'detect_events', 'spectrogram',
                                 'trend_values', 'inspect_tree')
               if 'comment' in ACTION_PARAMETERS.get(name, ({}, ())[0])]
    assert without == [], 'an action that writes no page took the word: %s' \
                          % ', '.join(without)


def test_the_rows_of_the_seven_actions_declare_the_word():
    """The row is what says a call is incomplete or a parameter went to the
    wrong action.

    An offer can only declare what every member of its group needs, so for a
    merged group it is the member's row that carries ``comment`` -- and a row
    that leaves it out makes the loop refuse as unknown a call that was
    perfectly aimed.
    """
    for action in ('plot_report', 'case_report', 'case_ids_report',
                   'events_report', 'windowed_coupling', 'spectrum_report',
                   'campaign_report'):
        row, required = ACTION_PARAMETERS[action]
        assert 'comment' in row, '%s has no row entry' % action
        assert row['comment']['type'] == ['string', 'null'], \
            '%s asks the comment as a value that cannot be left out' % action
        assert 'comment' not in required, '%s requires the comment' % action


def test_a_group_call_carries_the_word_across_the_seam():
    """The merged groups hand the comment to the gesture they resolve to.

    ``resolveCall`` is the one seam between what is offered and what is run,
    and it takes the discriminator out of the arguments on the way. If it
    took the comment out too, the tool listing would still offer the word and
    every page of the two groups would come back without a block -- the same
    silence as a writer that forgets to pass it on.
    """
    calls = [('generate_report', {'scope': 'plot', 'figure_key': 'SlicesPlot1',
                                  'comment': 'the traces'},
              'plot_report'),
             ('generate_report', {'scope': 'case_ids',
                                  'uri': 'imas:hdf5?path=/case',
                                  'comment': 'the case'},
              'case_ids_report'),
             ('analyze_signal', {'action': 'spectrum_report',
                                 'uri': 'imas:hdf5?path=/case',
                                 'path': 'magnetics/bpol',
                                 'comment': 'the peaks'},
              'spectrum_report'),
             ('find_plasma_phases', {'uri': 'imas:hdf5?path=/case',
                                     'signals': ['ip'], 'comment': 'the cut'},
              'find_plasma_phases'),
             ('trend_campaign', {'action': 'report', 'cases': ['a', 'b'],
                                 'path': 'core_profiles/n_e',
                                 'comment': 'the campaign'},
              'campaign_report')]
    for group, args, member in calls:
        name, spelled = resolveCall(group, dict(args))
        assert name == member, '%s answers %s, not %s' % (group, name, member)
        assert spelled.get('comment') == args['comment'], \
            '%s lost the comment on the way to %s' % (group, member)
        assert unknownParameters(member, spelled) == [], \
            '%s refuses the comment the offer of %s just made' % (member,
                                                                  group)
        assert missingParameters(member, spelled) == [], \
            '%s asks for something its own row does not offer' % member
