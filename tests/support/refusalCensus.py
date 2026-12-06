# Copyright holders : Commissariat à l'Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""The census of the refusals a model actually produced -- chantier 6.6.

A refusal is an answer, and the refusal machinery names it well (§6.4 closed
the wording). What was missing is the *measurement*: which refusals a model
really runs into, and which words it gets wrong, so that a chantier to reduce
them is aimed by data and not by guess. §6.4 named the honest scope -- pin the
malformed calls in a test, then measure on that corpus -- and this module is
its first half: the parser, the classifier and the count.

The corpus it reads is real: the `transcript.txt` of the viz_web sessions of
November 2026 (`~/.imasviz/web/shots/NNN_<date>/`), 262 shots, which carry
every refusal the loop emitted -- the gesture refusals (`<- gesture: REFUSAL
-- reason`, the member a call resolved to) and the loop/guard refusals
(`REFUSAL: reason`, no gesture in front). The corpus is *pinned* as a sanitized
snapshot (`tests/fixtures/refusal_census_2026_11.json`), so the census is
reproducible in the suite and does not depend on a user's home; the helper here
also re-extracts from live transcripts, which is how the snapshot was built.

Pure Python -- regex and collections, no imasviz, no Qt -- so the census runs
without the module stack, and the snapshot can be rebuilt from new transcripts
by running these functions over them.
"""

import re
from collections import Counter

# The categories a refusal falls into. `classifyRefusal` maps a reason to one
# of these; a reason that matches none is `other`, and test_208 refuses an
# `other` in the pinned corpus -- the classifier covers every refusal a model
# really produced, so a new refusal shape shows up as `other` and is named.
CATEGORIES = (
    'invented-parameter',       # "coordinate_index" is not a parameter of the tool
    'not-a-leaf',               # "core_profiles...psi" is not a leaf of the case
    'wrong-axis',               # "psi" names no axis of this quantity
    'indices-misuse',           # a family member put in `indices`, not in its path
    'contradictory-parameters',  # along_time/along/indices asked with `time`
    'wrong-figure-key',         # "Plot2" is not an open figure key / no window holds it
    'no-slider-for-index',      # the figure holds no slider for the index asked
    'not-open',                 # the case is not open in this session
    'no-tree',                  # the occurrence has no tree: load it first
    'nothing-to-plot',          # the leaf read, but no values along the axis
    'case-not-found',           # Cannot open ...: HDF5 master file not found
    'unfounded-list',           # a list of names with no tool called to ground it
    'max-tokens',               # the answer was truncated by max_tokens
    'max-turns',                # the loop reached its turn budget
    'other',                    # the classifier matched nothing
)

# (category, phrase) pairs, most specific first; the first phrase found in the
# lower-cased reason wins. The phrases are the load-bearing words of each
# refusal shape, taken from the real corpus -- a refusal is classified by what
# it says, not by which tool said it, so a guard refusal (no gesture) classifies
# on its reason alone.
_PATTERNS = (
    # The loop/guard refusals first -- their phrases are unambiguous.
    ('max-tokens', 'truncated by max_tokens'),
    ('max-turns', 'max_turns reached'),
    ('unfounded-list', 'presents a list of'),
    # The "X is not a ..." refusals, the longest shape first so a refusal is
    # not read as a shorter one that happens to be a substring of it.
    ('invented-parameter', 'is not a parameter of'),
    ('not-a-leaf', 'is not a leaf'),
    ('wrong-figure-key', 'is not an open figure key'),
    ('wrong-figure-key', 'holds no figure window by that key'),
    ('wrong-figure-key', 'no window holds the key'),
    ('not-open', 'is not open in this session'),
    ('not-open', 'open it with open_case first'),
    # The plot_one parameter refusals.
    ('contradictory-parameters', 'contradictory readings'),
    ('contradictory-parameters', 'drop one of the two'),
    ('wrong-axis', 'names no axis'),
    ('wrong-axis', 'cannot run along'),
    ('no-slider-for-index', 'does not hold a slider for'),
    ('indices-misuse', 'already picks'),
    ('indices-misuse', 'not by indices'),
    ('indices-misuse', 'by its own path, not by indices'),
    # The read refusals.
    ('no-tree', 'has no tree'),
    ('no-tree', 'has to be loaded before'),
    ('nothing-to-plot', 'nothing to plot'),
    ('case-not-found', 'cannot open'),
    ('case-not-found', 'master file not found'),
)

# The tool-call refusal line: `  <- gesture: REFUSAL -- reason`. The arrow and
# the dash are the ones the loop emits (agent.py spells them `←` and `—`).
_TOOL_REFUSAL = re.compile(r'\u2190\s*(\w+):\s*REFUSAL\s*\u2014\s*(.+)')
# The guard/loop refusal line: `REFUSAL: reason`, at the start of a line, with
# no gesture in front of it.
_GUARD_REFUSAL = re.compile(r'^REFUSAL:\s*(.+)', re.M)


def classifyRefusal(gesture, reason):
    """The category of one refusal, by the words its reason uses.

    `gesture` is the member a call resolved to (`plot_one`, `open_case`), or
    `None` for a guard/loop refusal; the classification is by the reason, so
    the gesture is context and not a key. Returns `other` when no phrase
    matches -- which test_208 refuses in the pinned corpus.
    """
    low = (reason or '').lower()
    for category, phrase in _PATTERNS:
        if phrase in low:
            return category
    return 'other'


def parseTranscriptText(text):
    """Every refusal in one transcript, as `(gesture, reason)` pairs.

    A tool-call refusal carries the gesture it was asked of; a guard/loop
    refusal (`REFUSAL:` with no gesture in front) carries `None`. The pairs come
    back in the order the refusals appear in the transcript -- the two shapes
    are matched separately and then sorted by where each starts, so an
    interleaved session reads as it was written. The census counts, so order is
    not load-bearing for it; it is kept because a transcript read back is a
    session's refusal sequence, and that sequence is what a later chantier to
    reduce refusals would look at.
    """
    found = []
    for match in _TOOL_REFUSAL.finditer(text):
        found.append((match.start(), match.group(1), match.group(2).strip()))
    for match in _GUARD_REFUSAL.finditer(text):
        found.append((match.start(), None, match.group(1).strip()))
    found.sort(key=lambda item: item[0])
    return [(gesture, reason) for _, gesture, reason in found]


def sanitizeReason(reason):
    """Strip the user-specific parts of a refusal reason, so a corpus built from
    real transcripts can live in the repository.

    The case URI and any AFS path -- well-formed (`/afs/eufus.eu/...`) or the
    malformed one the model keeps writing (`afs/eufus.eu/...`, the leading slash
    missing, which is a whole refusal shape of its own) -- become `<uri>`. The
    IMAS paths (`core_profiles.profiles_1d[0].psi`), the figure keys, the axis
    and parameter names are not user data: they stay, because they are the
    words the census is about.
    """
    out = re.sub(r'imas:hdf5\?path=\S+', '<uri>', reason)
    out = re.sub(r'/?afs/eufus\.eu\S*', '<uri>', out)
    return out


def census(records):
    """The count of a corpus: an iterable of `(gesture, reason)` pairs, counted
    by gesture (`None` for the guard refusals) and by category.

    Returns `{'by_gesture': {...}, 'by_category': {...}, 'total': N}`.
    """
    by_gesture = Counter()
    by_category = Counter()
    for gesture, reason in records:
        by_gesture[gesture] += 1
        by_category[classifyRefusal(gesture, reason)] += 1
    return {'by_gesture': dict(by_gesture),
            'by_category': dict(by_category),
            'total': sum(by_gesture.values())}
