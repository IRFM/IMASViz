# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The read of one occurrence of `equilibrium` as a profile heatmap.

Where `QVizEquilibriumRead` answers the geometry of one slice (the grid, the
psi of it, the eight radial profiles), this read answers the same occurrence as
a quantity that depends on both the normalised flux and the clock: the
per-time-slice radial profile of one quantity, stacked into the
``[times, flux]`` matrix a heatmap draws, and -- for the one instant the
equilibrium is overlaid at -- the slice's surface with each flux-surface level
coloured by the quantity at that level.

The quantity is read **per time slice** so the clock is one of its axes: a
quantity the case keeps only as a single snapshot cannot stand for a
``(flux, time)`` field, and it is refused by name rather than drawn as one
repeated row. `j_tor` is read from the equilibrium's own `profiles_1d`, which
every slice of the reference case carries on the same abscissa; `te` and `ne`
are read from the case's per-slice core profile (`core_transport`), falling
back to the one-shot `core_profiles`, and the reference case holds no value for
either on any slice, so they are the two named refusals the case answers.

The abscissa is the equilibrium's own normalised radius -- `rho_tor` over its
value at the boundary, `0..1` -- which is the coordinate the overlay maps the
quantity onto and the axis the heatmap runs along, so the two panels of the
window cannot disagree on where a value sits. A profile read on its own
abscissa is resampled onto that one, and a slice that holds no value for the
quantity keeps a row of the matrix that says so rather than an interpolated one.
"""

import numpy as np

from imasviz.VizDataAccess.QVizEquilibriumRead import QVizEquilibriumRead


# The quantities the window offers, and how each is read. `factor` is what the
# value is multiplied by and `units` what that spells (the plugin's own,
# unchanged) -- applied by `profilesAt` for an `equilibrium` source, by this
# read to the raw values for a `core` source; `source` says which IDS carries
# it per slice. The order is the order the plugin's lines offer them.
QUANTITIES = {
    'j_tor': {'label': 'J_tor', 'units': 'MA/m^2', 'factor': 1e-6,
              'source': 'equilibrium'},
    'te':    {'label': 'T_e',   'units': 'eV',     'factor': 1.0,
              'source': 'core'},
    'ne':    {'label': 'n_e',   'units': 'm^-3',   'factor': 1.0,
              'source': 'core'},
}


def _refuse(what, message):
    """A named refusal, the way the equilibrium read raises its own."""
    raise ValueError('equilibrium-profile: %s: %s' % (what, message))


class QVizEquilibriumProfileRead:
    """One occurrence of `equilibrium`, read as a quantity over flux and time.

    `dataSource` is the case's data source (it holds the registry and the URI);
    the occurrence is the one asked. The geometry, the abscissa and the marks
    are the `QVizEquilibriumRead` of the same occurrence, so the surface this
    window overlays and the row the Equilibrium plugin draws stand on the same
    read. Everything refused says which occurrence, which slice and which node.
    """

    IDS = 'equilibrium'

    def __init__(self, dataSource, occurrence=0):
        self.dataSource = dataSource
        self.occurrence = occurrence
        self._base = QVizEquilibriumRead(dataSource, occurrence)

    def base(self):
        """The shared geometry/abscissa read, for the surface the window overlays."""
        return self._base

    # --------------------------------------------------------------- quantity

    def quantity(self, name):
        """The one quantity by the name a line or a call spells, refused by name."""
        if name not in QUANTITIES:
            _refuse('quantity', '"%s" is not one of %s.'
                    % (name, ', '.join(sorted(QUANTITIES))))
        return QUANTITIES[name]

    def availableQuantities(self):
        """The names the case holds a value for on at least one slice.

        Answered by reading one slice per quantity rather than by the data
        dictionary: a name the dictionary lists but the case keeps empty is the
        exact shape the reference case answers for `te` and `ne`, and the user
        reading a blank window cannot tell the two apart.
        """
        times = self._base.timeValues()
        found = []
        for name in sorted(QUANTITIES):
            for index in range(len(times)):
                try:
                    self._sliceProfile(name, index)
                    found.append(name)
                    break
                except ValueError:
                    continue
        return found

    # ------------------------------------------------------------- abscissa

    def canonicalAbscissa(self):
        """The ``0..1`` normalised radius the window runs the quantity along.

        The equilibrium's own -- `profilesAt` normalises `rho_tor` by its value
        at the boundary and says so in `x_label` -- so the overlay maps the
        quantity onto the geometry at the same coordinate the heatmap spreads
        it over. Refused by name when the case holds no `profiles_1d`, because
        then there is no normalised flux to run along at all.
        """
        try:
            profiles = self._base.profilesAt(0)
        except ValueError:
            _refuse('abscissa', 'occurrence %d holds no profiles_1d: the '
                    'quantity has no normalised flux to run along, and the '
                    'overlay has no geometry to stand on.' % self.occurrence)
        x = np.asarray(profiles['x'], dtype=float).ravel()
        if x.size < 2:
            _refuse('abscissa', 'occurrence %d holds a normalised flux of %d '
                    'point(s): a profile needs at least two to run along, and '
                    'a level needs a span to be coloured against.'
                    % (self.occurrence, x.size))
        return x, profiles['x_label']

    # ----------------------------------------------------------- per-slice

    def _equilibriumProfile(self, quantity, index):
        """The slice's `profiles_1d` value for a quantity the equilibrium holds.

        `profilesAt` has already applied the quantity's factor and units
        (A/m^2 -> MA/m^2 for `j_tor`), so the value comes back as it stands:
        applying `info['factor']` again would scale it twice.
        """
        profiles = self._base.profilesAt(index)
        for name, values, _units in profiles['profiles']:
            if name == quantity:
                return np.asarray(values, dtype=float).ravel()
        _refuse(quantity, 'slice %d of occurrence %d: the equilibrium holds no '
                '%s in its profiles_1d (it holds %s), so there is nothing to '
                'read at this instant.'
                % (index, self.occurrence, quantity,
                   ', '.join(name for name, _v, _u in profiles['profiles'])))

    def _coreProfile(self, quantity, index, times):
        """The slice's value for a core quantity, per slice, or a named refusal.

        `core_transport` carries the profile per time slice (a row of its 2D
        array); `core_profiles` carries the one-shot effective profile. The
        per-slice one is read first because a `(flux, time)` field is only
        honest where the clock is one of the quantity's axes. A core profile
        read on its own `rho_tor` is normalised the same way as the canonical
        abscissa so it can be resampled onto it.
        """
        factor = QUANTITIES[quantity]['factor']
        perSlice = self._coreSlice('core_transport', quantity, index)
        if perSlice is not None:
            return perSlice
        snapshot = self._coreSlice('core_profiles', quantity, None)
        if snapshot is not None:
            return snapshot
        _refuse(quantity, 'slice %d of occurrence %d: the case holds no value '
                'for %s on any core profile (looked in core_transport and '
                'core_profiles), so there is nothing to heat at this instant. '
                'The quantities this case DOES hold are asked by '
                'availableQuantities.' % (index, self.occurrence, quantity))

    def _coreSlice(self, idsName, quantity, index):
        """The ``(abscissa, values)`` of a core profile, or None when it holds none.

        `index` names the slice for a per-slice source (`core_transport`) and is
        ignored for the one-shot `core_profiles`. An access that answers nothing
        -- an empty occurrence, an empty node, a length that does not match -- is
        a `None`, not a value the reader would have to refuse twice over.
        """
        try:
            core = self.dataSource.get(idsName, self.occurrence)
        except Exception:
            core = None
        if core is None:
            return None
        source = core
        if index is not None:
            try:
                source = core.time_slice[index]
            except Exception:
                return None
        try:
            rho = np.asarray(getattr(source, 'rho_tor', []), dtype=float).ravel()
            values = np.asarray(getattr(source, quantity, []), dtype=float).ravel()
        except Exception:
            return None
        factor = QUANTITIES[quantity]['factor']
        if rho.size and values.size == rho.size and np.isfinite(values).any():
            return rho, values * factor
        return None

    def _sliceProfile(self, quantity, index):
        """The ``(abscissa, values)`` of the quantity at one time slice.

        The abscissa is the quantity's own (the equilibrium's for `j_tor`, the
        core's for `te`/`ne`), and the caller resamples onto the canonical one.
        A slice holding nothing for the quantity is a named refusal, not a row
        of zeros laid down as data.
        """
        info = self.quantity(quantity)
        if info['source'] == 'equilibrium':
            rho, _label = self.canonicalAbscissa()
            return rho, self._equilibriumProfile(quantity, index)
        times = self._base.timeValues()
        return self._coreProfile(quantity, index, times)

    # ----------------------------------------------------------------- matrix

    def matrix(self, quantity):
        """The ``[times, flux]`` field the heatmap draws.

        One row per slice the case holds, each resampled onto the canonical
        normalised flux, so the rows are comparable and the axis the window
        labels is the one every row ran on. A slice that holds no value for the
        quantity is a named refusal when they all do -- a heatmap of nothing --
        and a row of the missing value when only some do, so the picture says
        where the case stops holding the quantity rather than filling it in.
        """
        info = self.quantity(quantity)
        times = np.asarray(self._base.timeValues(), dtype=float).ravel()
        rho, x_label = self.canonicalAbscissa()
        rows = []
        for index in range(len(times)):
            abscissa, values = self._sliceProfile(quantity, index)
            if abscissa.size == rho.size and np.allclose(abscissa, rho):
                row = np.asarray(values, dtype=float).ravel()
            else:
                row = np.interp(rho, abscissa, values)
            rows.append(row)
        field = np.vstack(rows)
        if not np.isfinite(field).any():
            _refuse(quantity, 'occurrence %d holds no value for %s on any of '
                    'its %d slices: a heatmap of that quantity is a picture of '
                    'nothing on this case.'
                    % (self.occurrence, quantity, len(times)))
        return {
            'quantity': quantity,
            'label': info['label'],
            'units': info['units'],
            'times': times,
            'rho': rho,
            'x_label': x_label,
            'field': field,
            'empty_rows': int((~np.isfinite(field).any(axis=1)).sum()),
        }

    # -------------------------------------------------------------- reference

    def _profilePsi(self, index, rhoSize):
        """The slice's `profiles_1d.psi`, on its own normalised radius.

        The psi the profiles run on, read off the same slice: the levels the
        overlay cuts are psi values, and this is the only place that says
        which normalised radius a psi value stands for. Refused by name when
        the slice holds no psi, or one that does not match its abscissa.
        """
        profiles = getattr(self._base.ids().time_slice[index],
                           'profiles_1d', None)
        psi = np.asarray(getattr(profiles, 'psi', []),
                         dtype=float).ravel() if profiles is not None \
            else np.array([], dtype=float)
        if psi.size < 2 or psi.size != rhoSize:
            _refuse('psi', 'slice %d of occurrence %d: profiles_1d holds %d '
                    'psi value(s) against an abscissa of %d, so a level has '
                    'no normalised radius to be coloured at.'
                    % (index, self.occurrence, psi.size, rhoSize))
        return psi

    def referenceSurface(self, quantity, index=None):
        """The one slice the equilibrium is overlaid at, with the quantity on it.

        The slice is the case's own -- an instant the caller names, or the last
        one when it names none (a steady state the case ends on), clamped into
        the case's range -- and over its surface each flux-surface level is
        coloured by the quantity at that level's normalised flux.

        The levels are cut at normalised radii, not at psi values of the
        GGD grid: `surfaceAt`'s levels span the grid's whole psi range, which
        runs past the separatrix (more than half of it on the reference case),
        and psi is not linear in the radius, so a level's position in that
        cut set is neither its radius nor inside the plasma. The levels are
        therefore re-cut at `rho_norm` evenly spaced from the axis to the
        boundary, each one's psi read off `profiles_1d.psi` of this slice,
        and `level_values` is the quantity at those same radii -- which is
        what keeps the overlay comparable to the heatmap beside it.
        """
        info = self.quantity(quantity)
        times = np.asarray(self._base.timeValues(), dtype=float).ravel()
        if index is None:
            index = len(times) - 1
        index = int(max(0, min(index, len(times) - 1)))
        surface = self._base.surfaceAt(index)
        rho, x_label = self.canonicalAbscissa()
        abscissa, values = self._sliceProfile(quantity, index)
        if abscissa.size != rho.size:
            values = np.interp(rho, abscissa, values)
        sliceProfiles = self._base.profilesAt(index)
        rhoLevels = np.linspace(0.0, 1.0, len(surface['levels']))
        surface['levels'] = np.interp(
            rhoLevels, sliceProfiles['x'],
            self._profilePsi(index, sliceProfiles['x'].size))
        surface.update({
            'quantity': quantity,
            'label': info['label'],
            'units': info['units'],
            'time': float(times[index]),
            'rho': rho,
            'x_label': x_label,
            'profile': np.asarray(values, dtype=float).ravel(),
            # The quantity at each cut level, in the order the levels are cut:
            # the window colours level k by this value, and both halves of the
            # window read the quantity off the same normalised flux.
            'level_values': np.interp(rhoLevels, rho, values),
        })
        return surface
