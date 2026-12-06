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
"""The census of the refusals a model actually produced -- chantier 6.6.

§6.4 closed the *wording* of a refusal (a refusal names the stray parameter,
the allowed ones and the neighbour that takes it). What it left open was the
*measurement*: which refusals a model really runs into, so that a chantier to
reduce them is aimed by data and not by guess. The corpus it needs exists -- the
`transcript.txt` of the 262 viz_web sessions of November 2026 carry every
refusal the loop emitted -- but it lives in a user's home, so it is pinned here
as a sanitized snapshot (`fixtures/refusal_census_2026_11.json`) and the census
is computed from that: reproducible in the suite, off the network, and off the
case.

The census is pure Python (`support/refusalCensus.py`: regex and collections,
no imasviz, no Qt), so this file drives no widget and needs no case.

What is pinned:

* the parser reads both refusal shapes -- the gesture refusal
  (`← gesture: REFUSAL — reason`) and the loop/guard refusal (`REFUSAL:
  reason`, no gesture in front) -- and returns them in transcript order;
* the sanitizer strips the case URI, both the well-formed one and the malformed
  leading-slash-missing shape the model keeps writing, and keeps the IMAS paths,
  figure keys and axis/parameter names, which are the vocabulary the census is
  about;
* the classifier names every shape the corpus holds, and names an unknown
  reason `other`;
* **no refusal in the pinned corpus is `other`** -- the classifier covers every
  refusal a model really produced in November 2026, so a new shape shows up as
  `other` and is named here rather than silently counted;
* the census equals the measured baseline: 98 refusals over 262 shots,
  `plot_one` on top (35), `unfounded-list` the largest category (33). The counts
  are pinned so a drift in the classifier, or a corpus rebuilt from later
  transcripts, is visible here and not discovered in a report.
"""

import json
import os

from support.refusalCensus import (
    census,
    classifyRefusal,
    parseTranscriptText,
    sanitizeReason,
)

#: The pinned corpus: the sanitized refusals of the November 2026 viz_web
#: sessions. Its `source` field records where it came from and how it was built.
FIXTURE = os.path.join(os.path.dirname(__file__), 'fixtures',
                       'refusal_census_2026_11.json')

#: The census measured on that corpus (2026-12-05), pinned so a drift in the
#: classifier or in the corpus shows up here. `None` is the guard/loop refusal,
#: which carries no gesture.
EXPECTED_TOTAL = 98

EXPECTED_BY_GESTURE = {
    'plot_one': 35,
    None: 34,
    'open_case': 8,
    'focus_window': 8,
    'list_quantities': 4,
    'show_window': 4,
    'describe_node': 2,
    'load_ids': 2,
    'plot_slice': 1,
}

EXPECTED_BY_CATEGORY = {
    'unfounded-list': 33,
    'no-slider-for-index': 11,
    'wrong-figure-key': 11,
    'not-a-leaf': 10,
    'case-not-found': 8,
    'indices-misuse': 6,
    'contradictory-parameters': 6,
    'no-tree': 4,
    'not-open': 3,
    'wrong-axis': 3,
    'max-tokens': 1,
    'invented-parameter': 1,
    'nothing-to-plot': 1,
}


def _pinnedRecords():
    """The corpus as `(gesture, reason)` pairs, in the order pinned."""
    with open(FIXTURE, encoding='utf-8') as handle:
        fixture = json.load(handle)
    return [(record['gesture'], record['reason'])
            for record in fixture['records']]


def test_the_parser_reads_both_refusal_shapes_in_transcript_order():
    """A gesture refusal and a guard refusal, interleaved, come back as written.

    The gesture refusal carries the member the call resolved to; the guard
    refusal (`REFUSAL:` with no gesture in front) carries `None`. They are
    matched by two different patterns and sorted back into transcript order, so
    a session reads as the loop wrote it.
    """
    text = (
        'assistant: I will open the case.\n'
        '  \u2190 open_case: REFUSAL \u2014 Cannot open /afs/eufus.eu/x: '
        'HDF5 master file not found\n'
        'assistant: let me list them for you.\n'
        'REFUSAL: your answer presents a list of names, but no case tool was '
        'called this request\n'
        '  \u2190 plot_one: REFUSAL \u2014 "coordinate_index" is not a '
        'parameter of the tool\n'
    )
    assert parseTranscriptText(text) == [
        ('open_case', 'Cannot open /afs/eufus.eu/x: HDF5 master file not found'),
        (None, 'your answer presents a list of names, but no case tool was '
               'called this request'),
        ('plot_one', '"coordinate_index" is not a parameter of the tool'),
    ]


def test_the_sanitizer_strips_the_case_uri_and_keeps_the_vocabulary():
    """The URI goes, the words the census is about stay.

    Both the well-formed URI and the malformed one the model keeps writing
    (leading slash missing) are stripped; the IMAS path, which names a quantity
    the model got wrong, is the vocabulary and is kept.
    """
    wellFormed = ('Cannot open imas:hdf5?path=/afs/eufus.eu/g2itmdev/user/x/'
                  'west/3/54924/0 for magnetics.flux_loop[2].flux.data')
    out = sanitizeReason(wellFormed)
    assert 'afs/eufus.eu' not in out
    assert 'imas:hdf5?path=' not in out
    assert '<uri>' in out
    assert 'magnetics.flux_loop[2].flux.data' in out, (
        'the sanitizer took the IMAS path, which is the vocabulary')

    # The malformed shape -- the leading slash missing, which is a whole refusal
    # shape of its own in the corpus -- is stripped too.
    malformed = ('Cannot open afs/eufus.eu/g2itmdev/user/x/west/3/54924/0/'
                 'master.h5')
    out2 = sanitizeReason(malformed)
    assert 'afs/eufus.eu' not in out2
    assert '<uri>' in out2


def test_the_classifier_names_each_shape_and_refuses_an_unknown():
    """One representative of each shape the corpus holds, plus the `other` gate.

    A reason no phrase matches is named `other` -- which the pinned corpus must
    not contain (the next test), so an unknown shape is a named failure here
    rather than a silent count.
    """
    assert classifyRefusal(
        'plot_one', '"coordinate_index" is not a parameter of the tool') == (
        'invented-parameter')
    assert classifyRefusal(
        'plot_one',
        'core_profiles.profiles_1d[0].psi is not a leaf of the case') == (
        'not-a-leaf')
    assert classifyRefusal(
        None, 'your answer presents a list of names, but no tool was called') == (
        'unfounded-list')
    assert classifyRefusal(
        'show_window', 'No window holds the key "Plot7" any more') == (
        'wrong-figure-key')
    assert classifyRefusal(
        'plot_one',
        'the figure does not hold a slider for flux_loop = 2') == (
        'no-slider-for-index')
    assert classifyRefusal(
        'plot_one',
        'Nothing to plot for "x": no values along the plotted axis') == (
        'nothing-to-plot')
    assert classifyRefusal('plot_one', 'something never seen before') == 'other'


def test_every_pinned_refusal_lands_in_a_known_category():
    """No refusal in the corpus is `other` -- the classifier covers them all.

    This is the coverage gate: a refusal shape the classifier does not know is
    named here, with its reason, rather than counted as `other` and lost in a
    report. It passed on the November 2026 corpus (98 of 98 classified); a
    future transcript holding a shape nobody has seen will fail it.
    """
    unclassified = [(gesture, reason)
                    for gesture, reason in _pinnedRecords()
                    if classifyRefusal(gesture, reason) == 'other']
    assert not unclassified, (
        '%d of %d refusals matched no category -- a shape the classifier does '
        'not know yet: %s'
        % (len(unclassified), len(_pinnedRecords()), unclassified[:2]))


def test_the_census_equals_the_pinned_baseline():
    """The count of the corpus is the count measured on 2026-12-05.

    Pinned by gesture and by category, so a change to the classifier (a refusal
    moving category) or a corpus rebuilt from later transcripts is a visible
    failure here -- the census is the deliverable of chantier 6.6, and this is
    where its number stands still.
    """
    result = census(_pinnedRecords())
    assert result['total'] == EXPECTED_TOTAL, result
    assert result['by_gesture'] == EXPECTED_BY_GESTURE, result
    assert result['by_category'] == EXPECTED_BY_CATEGORY, result