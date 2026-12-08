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
"""The method cards are documentation available at runtime.

The user's ask that stands behind this file: "how was the Greenwald
fraction computed", "what alignment is taken on the signals to compute a
correlation". The answer is not a page beside the code -- it is the code's
own docstring, read at runtime by ``VizAnalysis/methods.py`` and offered
through one gesture, ``describe_method``, that the in-app loop, the MCP
endpoint, ``viz_cli`` and ``viz_web`` all reach through the same core.

What is pinned here, and what the other guards already carry:

* the registry is live -- every name points at a function that stands,
  and the two asks above carry the sections that answer them
  (``Conventions:``, ``References:``);
* a card is read, never written twice -- it carries the summary, the
  sections, the signature and where the function stands;
* the refusal names the names that are, the way the package refuses;
* the core answers the gesture with no case open -- the card needs no
  case, no window and no signal (``test_116`` pins that the name on the
  wire is a method of the core; this file pins what it answers);
* the tool's offered vocabulary is the registry's, exactly -- a name the
  schema does not offer is a name the card would answer and the model
  could not ask for, and the reverse is a call the schema blesses and the
  core refuses.
"""

import pytest

from imasviz.VizAnalysis import methods
from imasviz.VizAgent.tools import (
    offeredNames, parametersOf, resolveCall)


# --- the registry is live -------------------------------------------------

def test_every_registered_name_points_at_a_function_that_stands():
    """A card is read off its target, so a target that does not stand is a
    refusal at the first ask -- and a registry that names a function the
    module no longer holds is the drift the single-source design exists to
    prevent."""
    import importlib
    for name, module_path, attr in methods.REGISTRY:
        module = importlib.import_module(module_path)
        if attr is None:
            continue
        assert callable(getattr(module, attr, None)), \
            '%s points at %s.%s, which does not stand' % (name,
                                                          module_path, attr)


def test_the_two_asks_the_feature_stands_for_carry_their_sections():
    """The Greenwald fraction and the correlation are the two asks the
    feature was built for, and they are the two cards that must carry the
    sections that answer them: the formula and the units for one, the
    alignment and the sign of the lag for the other."""
    greenwald = methods.card('greenwald')
    assert greenwald['conventions'], 'the greenwald card carries no conventions'
    assert '1e20' in greenwald['conventions'] \
        or 'I_pl' in greenwald['conventions'], \
        'the greenwald conventions do not name the formula'
    assert 'Greenwald' in (greenwald['references'] or ''), \
        'the greenwald card carries no reference'

    correlate = methods.card('correlate')
    assert correlate['conventions'], \
        'the correlate card carries no conventions'
    assert 'lag' in correlate['conventions'], \
        'the correlate conventions do not say which alignment is taken'
    assert 'conj' in correlate['conventions'], \
        'the conventions do not name the product the sign comes from'


# --- the card is read, never written twice --------------------------------

def test_a_card_carries_the_summary_the_sections_and_where_it_stands():
    card = methods.card('spectrum')
    assert card['summary'], 'the card carries no summary'
    assert card['conventions'], 'the spectrum card carries no conventions'
    assert card['module'] == 'imasviz.VizAnalysis.spectra'
    assert card['function'] == 'spectrum'
    assert isinstance(card['line'], int) and card['line'] > 0
    assert 'n_peaks' in card['signature']


def test_the_module_target_carries_its_reads():
    """`coupling` has no one function: its card is the module's, and the
    answer names the three reads it holds."""
    card = methods.card('coupling')
    assert card['function'] is None
    assert set(card['reads']) >= {'rolling_correlation', 'windowed_lag',
                                  'wavelet_coherence'}


def test_a_docstring_without_the_sections_still_answers():
    """The sections are what the house style adds where a convention or a
    citation is owed; a target without them answers with its summary and
    prose, and the shape of the card is the same."""
    card = methods.card('events')
    assert card['summary']
    assert isinstance(card['conventions'], (str, type(None)))


# --- the refusals name what is --------------------------------------------

def test_an_unknown_name_is_refused_naming_the_names_that_are():
    with pytest.raises(ValueError) as refused:
        methods.describe('no_such_method')
    text = str(refused.value)
    assert 'no_such_method' in text
    for name in methods.names():
        assert name in text


def test_a_name_that_is_not_a_word_is_refused_as_such():
    with pytest.raises(ValueError):
        methods.describe(7)


# --- the list answers with one line each -----------------------------------

def test_the_list_answers_in_the_registrys_order():
    answer = methods.describe()
    assert [one['name'] for one in answer['methods']] == list(methods.names())
    for one in answer['methods']:
        assert one['summary'], '%s answers no line' % one['name']


# --- the core answers the gesture with no case open ------------------------

def test_the_core_answers_the_card(qapp):
    """`describe_method` needs no case, no window and no signal: the card
    is read off the code, and a bare core answers it."""
    from imasviz.VizAgent.core import McpGuiCore
    core = McpGuiCore.__new__(McpGuiCore)
    card = core.describe_method('greenwald')
    assert card['name'] == 'greenwald'
    assert card['conventions']
    listed = core.describe_method()
    assert [one['name'] for one in listed['methods']] == list(methods.names())


# --- the offered vocabulary is the registry's -------------------------------

def test_the_tool_is_offered_and_answers_its_own_name():
    assert 'describe_method' in offeredNames()
    member, args = resolveCall('describe_method', {'name': 'greenwald'})
    assert member == 'describe_method'
    assert args == {'name': 'greenwald'}
    member, args = resolveCall('describe_method', {})
    assert member == 'describe_method'
    assert args == {}


def test_the_schema_offers_exactly_the_registrys_names():
    schema = parametersOf('describe_method')
    offered = set(schema['properties']['name']['enum'])
    assert offered == set(methods.names()), \
        'the schema offers %s, the registry answers %s' \
        % (sorted(offered), sorted(methods.names()))
    assert schema.get('required', []) == [], \
        'the list is an ask of its own: no parameter is required'