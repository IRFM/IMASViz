# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""What a hand named, as a session records it -- the legend counterpart of the transform.

`QVizCurveTransform` keeps the (factor, offset) a hand laid on a trace's
values, and its helpers answer which traces of a window carry one and put
them back on restore. A legend name is the same shape of state: a hand
asked for it, it is kept on the trace or the panel, and a session writes
it under the `<Quantity>` whose trace was renamed, ranked among that
quantity's traces exactly as `<Style>` and `<Transform>` are.

The identity here is not a value but an absence: a curve nobody renamed
has no name, so a window nobody renamed writes no `<Legend>` and its
curves come back spelled from their paths, as freshly drawn curves are.
"""

from imasviz.VizGUI.VizPlot.QVizPlotStyling import sourcesOf, styleKey


def renameableSources(window):
    """The sources of this window whose traces carry a name a hand can give.

    A picture figure is not one of them: it answers neither
    `tracesForStyling` nor `legendNameOf`, because a picture has no legend
    entry to name. A window a plugin drew is not one either, and a session
    meets it on the way to the four it draws itself.
    """
    return [source for source in sourcesOf(window)
            if all(getattr(source, name, None) is not None
                   for name in ('tracesForStyling', 'legendNameOf',
                                'setLegendName'))]


def drawnLegendNames(source):
    """[(treeNode, rank, name)] for the traces of one source a hand named.

    The rank is `tracesForStyling`'s own: a trace ranked among the traces
    *of that quantity*, never a position in the window. A trace with no
    hand's name is not in the list -- that is the rule every other state
    of a session follows, and it needs no record of *which* traces were
    touched: a name is recognisable by its presence, as an affine is by
    its value.
    """
    entries = []
    for treeNode, rank, curve in source.tracesForStyling():
        name = source.legendNameOf(curve)
        if name is not None:
            entries.append((treeNode, rank, name))
    return entries


def touchedLegendNames(window):
    """[(treeNode, rank, name)] for every trace a hand renamed."""
    return [entry for source in renameableSources(window)
            for entry in drawnLegendNames(source)]


def replayLegendNames(window, names):
    """Put recorded names back on the traces of this window; answers how many landed.

    `names` is [(treeNode, rank, name)], as the session recorded them for
    that window. A trace is found by the identity its quantity writes --
    path and run -- and its rank, through `setLegendName`, which is the one
    place a frame lays a name on a curve: a replayed name is therefore
    kept by the record like a hand's, and a session written again from a
    window that came back keeps it. A trace this window does not draw
    costs its entry and nothing else; the caller knows which quantity
    named it and says so.
    """
    applied = 0
    for source in renameableSources(window):
        drawn = {}
        for treeNode, rank, curve in source.tracesForStyling():
            key = styleKey(treeNode)
            if key is not None:
                drawn[(key, rank)] = curve
        for treeNode, rank, name in names:
            curve = drawn.get((styleKey(treeNode), rank))
            if curve is None:
                continue
            if source.setLegendName(curve, name):
                applied += 1
    return applied
