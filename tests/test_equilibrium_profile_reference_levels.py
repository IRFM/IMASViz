# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The reference surface of `equilibriumprofile`, on a stub read.

The levels the overlay cuts are psi values, but the quantity runs on the
normalised radius, and psi is not linear in that radius: a level's position
in a cut set spanning the GGD grid's whole psi range is neither its radius
nor inside the plasma -- on the reference case more than half of that range
lies past the separatrix. These pins refuse both halves of that, and the
double unit conversion that came with them: `profilesAt` has already applied
the factor, so the value must come back as it stands.

The base is a stub, so the pins say what the read must do with a psi that
runs as `rho^2` and a grid range that runs past the separatrix, without a
case.
"""

import numpy as np
import pytest

from imasviz.VizDataAccess.QVizEquilibriumProfileRead import \
    QVizEquilibriumProfileRead

RHO = np.linspace(0.0, 1.0, 101)
# psi runs as rho^2, from -8 at the axis to -7.6 at the separatrix.
PSI = -8.0 + 0.4 * RHO ** 2
# A profile already in MA/m^2, as `profilesAt` hands it back: peaked at
# rho = 0.3, not at the centre.
PROFILE = 1.0 + 0.25 * np.exp(-((RHO - 0.3) ** 2) / 0.02)


class _Profiles1d:
    psi = PSI


class _Slice:
    profiles_1d = _Profiles1d()


class _Ids:
    time_slice = [_Slice(), _Slice()]


class FakeBase:
    """The `QVizEquilibriumRead` answers `referenceSurface` asks, on stubs."""

    def timeValues(self):
        return np.array([0.0, 1.0])

    def ids(self):
        return _Ids()

    def profilesAt(self, index):
        return {'index': index, 'x': RHO, 'x_label': 'rho_tor_norm',
                'profiles': [('j_tor', PROFILE.copy(), 'MA/m^2')],
                'empty': [], 'global': {}}

    def surfaceAt(self, index):
        # The GGD grid's psi range, past the separatrix (-7.6): the shape
        # `surfaceAt` answers, which the reference must not inherit.
        return {'index': index, 'R': np.array([2.0]), 'Z': np.array([0.0]),
                'triangles': np.array([[0, 0, 0]]), 'psi': np.array([-8.0]),
                'levels': np.linspace(-8.0, -6.0, 30),
                'boundary': None, 'axis': None, 'x_point': None,
                'b0': None, 'r0': None}


@pytest.fixture
def reader():
    made = QVizEquilibriumProfileRead.__new__(QVizEquilibriumProfileRead)
    made.dataSource = None
    made.occurrence = 0
    made._base = FakeBase()
    return made


def test_levels_stay_inside_the_plasma_and_follow_psi_of_rho(reader):
    surface = reader.referenceSurface('j_tor')
    levels = np.asarray(surface['levels'], dtype=float)
    assert levels.size == 30
    assert levels.min() == pytest.approx(PSI[0])
    assert levels.max() == pytest.approx(PSI[-1])
    assert np.all(np.diff(levels) > 0)
    rhoLevels = np.linspace(0.0, 1.0, 30)
    assert np.allclose(levels, np.interp(rhoLevels, RHO, PSI))


def test_level_values_are_the_profile_at_those_radii(reader):
    surface = reader.referenceSurface('j_tor')
    rhoLevels = np.linspace(0.0, 1.0, 30)
    assert np.allclose(surface['level_values'],
                       np.interp(rhoLevels, RHO, PROFILE))


def test_equilibrium_values_are_not_scaled_twice(reader):
    surface = reader.referenceSurface('j_tor')
    assert np.allclose(surface['profile'], PROFILE)
    field = reader.matrix('j_tor')['field']
    assert field.shape == (2, RHO.size)
    assert np.allclose(field[0], PROFILE)
    assert np.allclose(field[1], PROFILE)
