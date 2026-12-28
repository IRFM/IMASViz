# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The read of one field of one `ggd` slice of an `edge_profiles` occurrence.

The quantities the edge plugin draws (``edgeprofiles.py``), split out of its
matplotlib window the way ``QVizEquilibriumRead`` splits the Equilibrium
chart's reads: a pure function of the lazy IDS handle the registry hands out,
no Qt, no tree, no cache. The tree does not hold what this read needs --
``Ignore_GGD=1`` (the default) skips every ``ggd*`` branch of the walk, and
``QVizTensorDataAccess`` is not asked for a grid at all -- so the read goes
through ``dataSource.get`` directly, the way ``DataGen`` does.

An ``edge_profiles`` is not an equilibrium. It carries no ``time_slice`` and
no ``grids_ggd``: the dynamic array is ``ggd`` itself, one structure per
instant, and the grid lives beside it, one ``grid_ggd`` per instant. A field
of a slice -- ``ggd[0].zeff`` -- is an array of structures, one per
``grid_subset`` of that instant's grid, each carrying a ``grid_subset_index``
and the ``values`` of the field on the objects of that subset. The grid is
not triangular: ``space[0]`` (the poloidal plane) holds points, lines and
quadrangles, and a subset picks its objects by ``(space, dimension, index)``
with the dimension read off ``element[].object[0]``: 1 is a point, 2 a line,
3 a quad. A ``grid_subset_index`` names a subset by its ``identifier.index``
-- not by its position in ``grid_subset``: on ``IDS_1111`` the subset at
position 23 carries ``identifier.index`` 7, and the field's element with
``grid_subset_index`` 7 holds its 18 values on that subset, not on the 864
quads at position 7. The indices 1 to 6 happen to match their positions,
which is what made the positional reading look right for the first elements.
Negative indices name the subsets the dictionary calls implicit (``Core``,
``Scrape-Off Layer``, the divertors, ...); they are present in
``grid_subset`` with their elements, like the rest, and are drawn the same
way. Only a ``grid_subset_index`` no subset answers is refused by name.

A field can also be a vector -- ``j_total`` and its siblings -- whose elements
carry no ``values`` at all, but one flat array per component
(``poloidal``, ``radial``, ...) at the same ``grid_subset_index``; such an
element is read through the component the plugin names, and an empty component
is an element with no value at that instant, like an empty ``values``.

The reads are lazy by construction. The whole occurrence is 38.5 s to read
whole (measured on ``IDS_1111``, DD 3.42.0), against about 2 s for the lazy
handle; this read touches only the slice and the field it is asked for, and
only the geometry of the objects that field stands on. Nothing here is cached:
caching is a property of the window, which keeps the grid of the slice it
draws -- the IDS handle is the registry's, and the entries it hands out live
as long as the case does.

Units are not read from the dictionary: the metadata of a ``values`` array
answers no units (measured, ``coordinate1`` is ``1...N`` and there is no
``units`` entry), so the plugin spells a field's unit from its own table,
``FIELDS``.
"""

import numpy as np


def _refuse(what, message):
    """A named refusal, as the equilibrium read raises them."""
    raise ValueError('edge_profiles: %s: %s' % (what, message))


class QVizEdgeProfilesRead:
    """One occurrence of `edge_profiles`, read one slice and one field at a time.

    `dataSource` is the case's data source (it holds the registry and the URI);
    the occurrence is the one asked. The IDS is read through `dataSource.get`
    (lazy), and every refusal names the slice, the field and the node that
    could not be answered.
    """

    IDS = 'edge_profiles'

    def __init__(self, dataSource, occurrence=0):
        self.dataSource = dataSource
        self.occurrence = occurrence
        # `grid_subset_index` -> (dimension, 0-based object indices) per slice,
        # built on first ask: a field slice walks the whole table once, and
        # the window asks the same slice again on every slider stop.
        self._subsetCache = {}

    # ------------------------------------------------------------------ ids

    def ids(self):
        try:
            ids = self.dataSource.get(self.IDS, self.occurrence)
        except Exception as e:
            _refuse(self.IDS, 'occurrence %d could not be read: %s'
                    % (self.occurrence, str(e).split('\n', 1)[0][:200]))
        if ids is None:
            _refuse(self.IDS, 'occurrence %d is not in the case or could not '
                    'be read: the log of the case holds the reason the Access '
                    'Layer said.' % self.occurrence)
        if len(getattr(ids, 'ggd', [])) == 0:
            _refuse(self.IDS, 'occurrence %d holds no ggd slice, so there is '
                    'no instant to draw.' % self.occurrence)
        return ids

    # --------------------------------------------------------------- times

    def times(self):
        """The clock of the occurrence, one instant per `ggd` slice."""
        values = np.asarray(self.ids().time, dtype=float).ravel()
        if values.size == 0:
            _refuse(self.IDS + '.time', 'holds no time value in the case.')
        return values

    def resolve(self, time):
        """The slice the case answers for an instant.

        (index, the slice's own time, whether the ask was clamped into the
        case's range). The nearest slice is answered, never an interpolated
        grid: a grid is a discrete structure that can differ slice to slice.
        """
        values = self.times()
        asked = float(time)
        clamped = bool(asked < float(values[0]) or asked > float(values[-1]))
        clampedValue = min(max(asked, float(values[0])), float(values[-1]))
        index = int(np.argmin(np.abs(values - clampedValue)))
        return index, float(values[index]), clamped

    # -------------------------------------------------------------- fields

    def fieldArray(self, sliceIndex, field):
        """The array of structures of `field` on the slice, refused by name.

        `field` is a dotted path off the slice: ``zeff`` or
        ``electrons.density``. An empty array is refused, not drawn as an
        empty window: a field the case does not hold at that instant is a
        refusal, not a picture of nothing.
        """
        try:
            node = self.ids().ggd[sliceIndex]
            for part in field.split('.'):
                node = getattr(node, part)
        except Exception as e:
            _refuse('ggd[%d].%s' % (sliceIndex, field),
                    'could not be read: %s' % str(e).split('\n', 1)[0][:160])
        try:
            length = len(node)
        except Exception:
            _refuse('ggd[%d].%s' % (sliceIndex, field),
                    'is not an array of structures, so it holds no field on '
                    'the grid.')
        if length == 0:
            _refuse('ggd[%d].%s' % (sliceIndex, field),
                    'is empty: this slice holds no value of this field on '
                    'the grid.')
        return node

    # --------------------------------------------------------------- grid

    def gridPoints(self, sliceIndex):
        """The (R, Z) of the points of the poloidal grid of one slice.

        Only the points, only the two poloidal coordinates: the other two
        geometry entries are a second coordinate system the window does not
        draw, and reading them would only cost. A point whose coordinates are
        not a finite pair of metres is skipped, not guessed.
        """
        where = 'grid_ggd[%d].space[0]' % sliceIndex
        try:
            space = self.ids().grid_ggd[sliceIndex].space[0]
            objects = space.objects_per_dimension[0].object
        except Exception as e:
            _refuse(where, 'could not be read: %s'
                    % str(e).split('\n', 1)[0][:160])
        if len(objects) == 0:
            _refuse(where + '.objects_per_dimension[0]',
                    'holds no point, so the grid has no place to stand on.')
        points = []
        for obj in objects:
            try:
                geometry = np.asarray(obj.geometry, dtype=float).ravel()
            except Exception:
                continue
            if geometry.size < 2:
                continue
            r, z = float(geometry[0]), float(geometry[1])
            if np.isfinite(r) and np.isfinite(z) and abs(r) < 1e4 and abs(z) < 1e4:
                points.append((r, z))
        if not points:
            _refuse(where + '.objects_per_dimension[0]',
                    'holds no point with a finite (R, Z) in the metres.')
        return np.array(points, dtype=float)

    def gridSubset(self, sliceIndex, gridSubsetIndex):
        """The objects a subset names, with their dimension.

        Returns ``(dimension, indices)``: the dimension every element of the
        subset shares (1 point, 2 line, 3 quad) and the 0-based indices of
        the objects, in the order the field's values are written.

        The subset is found by ``identifier.index``, not by position in
        ``grid_subset``: on ``IDS_1111`` position 23 carries index 7 and
        position 27 carries 13, and a field's ``grid_subset_index`` names
        the index. An index no subset answers is refused by name, and a
        subset that mixes dimensions is refused too: the window draws one
        kind of object per subset, and a mix has no drawing.
        """
        cacheKey = (sliceIndex, gridSubsetIndex)
        if cacheKey in self._subsetCache:
            return self._subsetCache[cacheKey]
        where = 'grid_ggd[%d].grid_subset (identifier.index %d)' % (
            sliceIndex, gridSubsetIndex)
        try:
            subsets = self.ids().grid_ggd[sliceIndex].grid_subset
        except Exception as e:
            _refuse(where, 'could not be read: %s'
                    % str(e).split('\n', 1)[0][:160])
        matched = None
        for subset in subsets:
            try:
                if int(subset.identifier.index) == gridSubsetIndex:
                    matched = subset
                    break
            except Exception:
                continue
        if matched is None:
            _refuse(where, 'no grid_subset of this slice carries '
                    'identifier.index %d, so the field stands on a subset '
                    'the grid does not describe.' % gridSubsetIndex)
        elements = matched.element
        if len(elements) == 0:
            _refuse(where, 'holds no element, so no object stands on it.')
        dimensions = []
        indices = []
        for element in elements:
            try:
                ref = element.object[0]
                dimension = int(ref.dimension)
                index = int(ref.index)
                space = int(ref.space)
            except Exception as e:
                _refuse(where + '.element',
                        'does not answer a (dimension, index, space): %s'
                        % str(e).split('\n', 1)[0][:160])
            if space != 1:
                _refuse(where + '.element',
                        'names space %d: this read draws the poloidal plane '
                        'of space 0 (space index 1), and a subset of another '
                        'space is not drawn.' % space)
            dimensions.append(dimension)
            indices.append(index - 1)
        unique = sorted(set(dimensions))
        if len(unique) != 1:
            _refuse(where, 'mixes dimensions %s: one subset draws one kind '
                    'of object (1 point, 2 line, 3 quad).'
                    % ', '.join(str(d) for d in unique))
        if unique[0] not in (1, 2, 3):
            _refuse(where, 'has dimension %d: only 1 (point), 2 (line) and '
                    '3 (quad) are drawn.' % unique[0])
        answer = (unique[0], indices)
        self._subsetCache[cacheKey] = answer
        return answer

    def objects(self, sliceIndex, dimension, indices):
        """The node indices of the `dimension` objects of the poloidal grid.

        Dimension 1 answers one node per object, dimension 2 a pair and
        dimension 3 a quad, each in the order the subset asked. The indices
        are 0-based; an index the grid does not hold is refused by name.
        """
        where = 'grid_ggd[%d].space[0].objects_per_dimension[%d]' % (
            sliceIndex, dimension - 1)
        try:
            objects = self.ids().grid_ggd[sliceIndex].space[0] \
                .objects_per_dimension[dimension - 1].object
        except Exception as e:
            _refuse(where, 'could not be read: %s'
                    % str(e).split('\n', 1)[0][:160])
        rows = []
        for index in indices:
            if index < 0 or index >= len(objects):
                _refuse(where, 'has no object %d (it holds %d): the subset '
                        'names an object the grid does not carry.'
                        % (index + 1, len(objects)))
            obj = objects[index]
            try:
                nodes = [int(v) for v in
                         np.asarray(obj.nodes, dtype=float).ravel()]
            except Exception as e:
                _refuse(where + '.object[%d].nodes' % index,
                        'does not answer node indices: %s'
                        % str(e).split('\n', 1)[0][:160])
            if not nodes:
                _refuse(where + '.object[%d].nodes' % index,
                        'holds no node, so the object has no place.')
            rows.append(nodes)
        return rows

    # -------------------------------------------------------------- field

    def fieldSlice(self, sliceIndex, field, component=None):
        """The field on one slice, as one drawing per subset it stands on.

        Returns a dict: ``time`` (the slice's own instant), ``points``
        (the (R, Z) of the poloidal grid) and ``drawings`` -- one entry per
        element of the field that holds values: ``dimension``, the
        ``values`` aligned with the subset's objects, and the geometry of
        those objects (node indices for dimension 1, node pairs for 2,
        node quads for 3). An element whose values (or, for a vector
        field, whose ``component``) are empty is skipped, like a field the
        case holds no value for at that instant. A field with no element
        at all is refused by ``fieldArray``.

        ``component`` names the attribute a vector field is read through
        (``j_total`` and its siblings carry no ``values``: one flat array
        per component, ``poloidal`` first among them); a scalar field is
        read through ``values``. A vector field asked with no component is
        refused by name rather than guessed at.

        The dimension is decided by the subset, not by the field name: one
        field can stand on lines in one slice and on quads in another
        (``zeff`` does both on ``IDS_1111``), and the drawing follows the
        slice.
        """
        values = self.fieldArray(sliceIndex, field)
        pointGeometry = self.gridPoints(sliceIndex)
        drawings = []
        for position in range(len(values)):
            element = values[position]
            try:
                subsetIndex = int(element.grid_subset_index)
            except Exception as e:
                _refuse('ggd[%d].%s[%d]' % (sliceIndex, field, position),
                        'does not answer a grid_subset_index: %s'
                        % str(e).split('\n', 1)[0][:160])
            attribute = component if component is not None else 'values'
            try:
                raw = getattr(element, attribute)
            except Exception:
                if component is not None:
                    _refuse('ggd[%d].%s[%d]' % (sliceIndex, field, position),
                            'holds no component %r: the vector field '
                            'answers no such component.' % component)
                _refuse('ggd[%d].%s[%d]' % (sliceIndex, field, position),
                        'holds no `values`: this is a vector field (a '
                        'component array, like `poloidal`), so it must be '
                        'asked through a component, not as a scalar.')
            try:
                rawValues = np.asarray(raw, dtype=float).ravel()
            except Exception as e:
                _refuse('ggd[%d].%s[%d].%s' % (sliceIndex, field, position,
                                               attribute),
                        'does not answer numeric values: %s'
                        % str(e).split('\n', 1)[0][:160])
            if rawValues.size == 0:
                continue
            dimension, indices = self.gridSubset(sliceIndex, subsetIndex)
            if rawValues.size != len(indices):
                _refuse('ggd[%d].%s[%d]' % (sliceIndex, field, position),
                        'holds %d values for a subset of %d objects: the '
                        'field and the grid do not agree.'
                        % (rawValues.size, len(indices)))
            geometry = self.objects(sliceIndex, dimension, indices)
            drawings.append({
                'dimension': dimension,
                'subset': subsetIndex,
                'values': rawValues,
                'geometry': geometry,
            })
        if not drawings:
            _refuse('ggd[%d].%s' % (sliceIndex, field),
                    'holds no element with values: every element is empty '
                    'at this instant.')
        try:
            time = float(self.ids().ggd[sliceIndex].time)
        except Exception as e:
            _refuse('ggd[%d].time' % sliceIndex,
                    'could not be read: %s' % str(e).split('\n', 1)[0][:160])
        return {'time': time, 'points': pointGeometry, 'drawings': drawings}
