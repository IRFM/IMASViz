# Copyright holders : Commissariat à l'Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""The notes of the page, read as rich text.

The two places a note is shown on the page -- the preview line of the
list and the body behind the Read button -- read the same way the agent's
transcript reads the assistant's words: the page's own ``renderRich``, the
one renderer the transcript already wears. The preview is bounded the way
the store bounds it (the snippet, flattened to one line) and the body is
the whole of the note, both through the one renderer, so a note written in
the shape of an assistant's answer reads the same in both.
"""

import os
import re


def _page():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        '..', 'viz_web', 'static', 'index.html')
    with open(path, encoding='utf-8') as f:
        return f.read()


def test_the_preview_and_the_body_are_rendered_by_the_one_reading():
    """Both fields of a note go through ``renderRich`` -- the one renderer
    the transcript wears, the one the agent window answers through the
    same reading: the preview of the list item, bounded by the store's
    snippet, and the body the Read button opens."""
    page = _page()
    assert re.search(r"snippetEl\.innerHTML\s*=\s*renderRich\(", page), \
        'the preview of a note is not read through renderRich: a snippet ' \
        'the user sees is the plain words, and it is the note that reads'
    assert re.search(r"body\.innerHTML\s*=\s*renderRich\(", page), \
        'the body of a note is not read through renderRich: the Read ' \
        'button opens a plain line where the transcript reads markup'
    # both wear the transcript's reading, by class, not by a second style
    assert "'class': 'noteSnippet richText'" in page
    assert "'class': 'noteBody richText'" in page


def test_the_reading_has_no_surface_of_its_own():
    """The rich-text rules stand on the class, not on the transcript: the
    transcript keeps its own label rule, and the bold, the italic, the
    code, the links and the math stand on ``.richText`` whatever
    element carries the class."""
    page = _page()
    assert re.search(r'^\.richText strong ', page, re.M)
    assert re.search(r'^\.richText em ', page, re.M)
    assert re.search(r'^\.richText code ', page, re.M)
    assert re.search(r'^\.richText a ', page, re.M)
    assert re.search(r'^\.mathInline ', page, re.M)
    assert re.search(r'^\.mathDisplay ', page, re.M)
    assert re.search(r'^\.richText \.codeBlock ', page, re.M)
    # the transcript's own label rule is its own -- the one the assistant's
    # line wears, not a general one
    assert re.search(r'\.transcript \.richLabel', page)
    # no rule carries the reading only under the transcript any more
    assert '.transcript .richText' not in page


def test_the_body_keeps_the_line_breaks_the_writer_gave():
    """The body of a note stands on separate lines the way the transcript
    does -- ``white-space: pre-wrap`` on the note body, so the newline
    the writer put in it is a line break, not a space."""
    page = _page()
    assert re.search(r'\.notesReader \.noteBody \{ white-space: pre-wrap', page)
