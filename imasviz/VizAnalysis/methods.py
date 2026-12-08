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

"""How a number is made: the method cards of the analysis reads.

The registry is the vocabulary the physics tools already speak -- the
actions of `analyze_signal`, the quantity of `derived_quantity`, the asks
of `trend_campaign` and `find_plasma_phases` -- and each of its names
points at the pure function that computes it (or, for `coupling`, at the
module that holds its three reads). A name is offered because a tool
answers it, so the card a user asks for is the read they can call.

The card is **read, never written twice**: it is the target's own
docstring -- its summary, its `Conventions:` and `References:` sections,
the prose between them -- plus the signature and where the function
stands. The formula, the units, the sign of a lag and the alignment a
correlation is taken on are answered by the code that holds them, so the
documentation cannot drift from the read: there is no second account
beside it. A docstring without the sections still answers with its
summary and prose; the sections are what the house style adds where a
convention or a citation is owed.

Pure Python, no Qt and no case beside it: the targets are the same
modules the core gestures import inside the method, resolved here on
ask, so describing a method costs nothing the session has not already
paid.
"""

import importlib
import inspect
import re

# The registry, in the order the faces offer the reads: (name, module,
# attribute). An attribute of None points at the module itself -- the
# card of `coupling` is the module's, which is where its three reads
# are said together.
REGISTRY = (
    ('events', 'imasviz.VizAnalysis.detect', 'detect'),
    ('spectrum', 'imasviz.VizAnalysis.spectra', 'spectrum'),
    ('correlate', 'imasviz.VizAnalysis.spectra', 'cross_correlation'),
    ('align', 'imasviz.VizAnalysis.align', 'align_signals'),
    ('coupling', 'imasviz.VizAnalysis.coupling', None),
    ('derivative', 'imasviz.VizAnalysis.derivatives', 'derivative'),
    ('greenwald', 'imasviz.VizAnalysis.spectra', 'greenwald_fraction'),
    ('trend', 'imasviz.VizAnalysis.trend', 'trend'),
    ('phases', 'imasviz.VizAnalysis.phases', 'segment_phases'),
)

# A section heading: the line says its own word and nothing else, so a
# prose line that merely mentions the word is not mistaken for one.
_SECTION_HEADING = re.compile(r'^(Conventions|References):$')


def names():
    """The method names the registry answers, in the order above."""
    return tuple(name for name, _module, _attr in REGISTRY)


def _resolve(name):
    """The (name, module, attribute) row of one method, or a refusal
    naming the names that are."""
    for row in REGISTRY:
        if row[0] == name:
            return row
    raise ValueError(
        'no method named %r: the session answers %s.'
        % (name, ', '.join(names())))


def _splitSections(doc):
    """A docstring as (summary, detail, {section: text}).

    The summary is the first paragraph; the detail is the prose that
    follows it and precedes the first section heading; a section runs
    from its heading line to the next heading or the end. A docstring
    without headings answers with its summary and detail and empty
    sections -- the shape is owed, the sections are not.
    """
    summary = []
    detail = []
    sections = {}
    current = None
    buf = []

    def flush():
        if current is None:
            if buf and any(line.strip() for line in buf):
                detail.extend(buf)
        else:
            sections[current] = '\n'.join(buf).strip()

    for line in (doc or '').splitlines():
        stripped = line.strip()
        heading = _SECTION_HEADING.match(stripped)
        if heading:
            flush()
            current = heading.group(1)
            buf = []
        elif current is None and not summary and not stripped:
            # The blank line that ends the first paragraph: the detail
            # starts after it, so the summary is the opening paragraph
            # and nothing of the rest.
            if buf:
                summary.extend(buf)
                buf = []
        else:
            buf.append(line)
    flush()

    text = lambda lines: re.sub(r'\s+', ' ', ' '.join(
        line.strip() for line in lines)).strip()
    return text(summary), text(detail), sections


def card(name):
    """One method's card, read off the code that computes it.

    The answer carries the name, the summary, the detail, the
    `conventions` and `references` the docstring holds (each None when
    it holds none), the signature, and where the function stands -- its
    module, its name and the line it is defined at -- so a reader who
    wants the whole read can go to it.
    """
    _name, module_path, attr = _resolve(name)
    module = importlib.import_module(module_path)
    target = module if attr is None else getattr(module, attr)
    doc = inspect.getdoc(target) or ''
    summary, detail, sections = _splitSections(doc)
    answer = {
        'name': name,
        'summary': summary,
        'detail': detail,
        'conventions': sections.get('Conventions'),
        'references': sections.get('References'),
        'module': module_path,
        'function': attr if attr is not None else None,
    }
    if attr is not None:
        try:
            answer['signature'] = str(inspect.signature(target))
        except (TypeError, ValueError):
            answer['signature'] = None
        try:
            answer['line'] = inspect.getsourcelines(target)[1]
        except (OSError, TypeError):
            answer['line'] = None
    else:
        answer['signature'] = None
        answer['line'] = None
        answer['reads'] = sorted(
            name for name in vars(module)
            if not name.startswith('_') and callable(vars(module)[name])
            and vars(module)[name].__module__ == module_path)
    return answer


def describe(name=None):
    """What the surface answers about how a number is made.

    A name, the full card of that method; left out, the list of the
    methods with one line each -- the summary of every card, in the
    order the faces offer them. A name the registry does not hold is
    refused naming the names that are, never answered with a plausible
    card.
    """
    if name is None:
        return {'methods': [{'name': row[0],
                             'summary': card(row[0])['summary']}
                            for row in REGISTRY]}
    if not isinstance(name, str):
        raise ValueError('a method is named by a word, and %r is not one: '
                         'the session answers %s.'
                         % (name, ', '.join(names())))
    return card(name)