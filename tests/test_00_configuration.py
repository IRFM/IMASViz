# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The environment contract the whole suite depends on.

QVizGlobalValues mutates os.environ at import time and QVizGlobalOperations
exits the process when a mandatory variable is missing, so a broken harness must
fail here rather than somewhere inside an unrelated component test.
"""

import os
import subprocess
import sys

import pytest

from conftest import IMAS_TEST_VERSION, REPO_ROOT

from imasviz.VizUtils import QVizGlobalOperations, QVizGlobalValues


def test_mandatory_variables_are_present():
    # checkEnvSettings() calls sys.exit() when one is missing, which would show
    # up as a crashed test rather than a clean failure.
    QVizGlobalOperations.checkEnvSettings()


@pytest.mark.timeout(60)
def test_production_accepts_a_shell_with_no_imas_version():
    # The node profiles measured on this stack export AL_VERSION (an Access
    # Layer number) and never IMAS_VERSION, and no shell file defines it, so
    # `python -m mcp_server` in a fresh shell died with nothing but
    # `Environment variable IMAS_VERSION not defined. Exiting.` -- a refusal
    # the user met without ever being told it was an environment question,
    # while the read path supports the absence all along:
    # QVizIMASDataSource.pinToCaseDictionary pins a case without its own data
    # dictionary to the newest one the distribution bundles. It is named as a
    # warning instead, and the process goes on. Measured in a **child
    # process** because the old code answers sys.exit(), which in this suite
    # would end the run rather than the test (the same reason test_52 runs its
    # refusals in children).
    environment = dict(os.environ)
    environment.pop('IMAS_VERSION', None)
    child = subprocess.run(
        [sys.executable, '-c',
         'import os;'
         ' from imasviz.VizUtils import QVizGlobalOperations;'
         ' QVizGlobalOperations.checkEnvSettings();'
         ' print("CHECK SURVIVED", "IMAS_VERSION=%r" % os.environ.get('
         ' "IMAS_VERSION"))'],
        cwd=REPO_ROOT, env=environment,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        universal_newlines=True)
    printed = child.stdout + child.stderr
    # `sys.exit()` without an argument answers 0, so the return code cannot
    # tell the run apart from the one that went on: the check itself must
    # have been passed, and the child is the only one who knows it.
    assert 'CHECK SURVIVED' in printed, (
        'production still exits without IMAS_VERSION:\n' + printed)
    assert 'Exiting' not in printed, printed
    # The absence is named, and nothing is invented to fill it: the child
    # tells what the variable holds after the check, and it is still absent.
    assert 'IMAS_VERSION' in printed
    assert 'IMAS_VERSION=None' in printed


def test_repository_root_is_used_as_viz_home():
    assert os.environ['VIZ_HOME'] == REPO_ROOT
    assert os.path.isdir(os.path.join(os.environ['VIZ_HOME'], 'imasviz'))


def test_the_testing_branch_is_gone():
    # `VIZ_PRODUCTION` used to select a testing branch that forced
    # WEST=1 and UDA_DISABLED=1, and stopped the process with sys.exit(-1)
    # on a shell without IMAS_VERSION; every entry point that has ever run
    # this set the variable to 1, so the 0 path bought an exit, never a
    # different application. The attribute is gone with it, and a clone of
    # the repository runs the production path.
    assert not hasattr(QVizGlobalValues, 'TESTING')


@pytest.mark.timeout(60)
def test_a_zero_production_variable_is_read_by_nobody():
    # The same shell an old profile hands out -- VIZ_PRODUCTION=0 and no
    # IMAS_VERSION -- must import and settle: before, the 0 path stopped the
    # process at import time with sys.exit(-1), which in this suite ends the
    # run rather than the test, so the answer is asked in a child, the way
    # the IMAS_VERSION test above does.
    environment = dict(os.environ)
    environment['VIZ_PRODUCTION'] = '0'
    environment.pop('IMAS_VERSION', None)
    child = subprocess.run(
        [sys.executable, '-c',
         'import os;'
         ' from imasviz.VizUtils import QVizGlobalOperations, QVizGlobalValues;'
         ' QVizGlobalOperations.checkEnvSettings();'
         ' assert not hasattr(QVizGlobalValues, "TESTING");'
         ' print("ZERO IGNORED")'],
        cwd=REPO_ROOT, env=environment,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        universal_newlines=True)
    printed = child.stdout + child.stderr
    assert 'ZERO IGNORED' in printed, (
        'VIZ_PRODUCTION=0 still refuses a shell without IMAS_VERSION:\n'
        + printed)
    assert 'Exiting' not in printed, printed


@pytest.mark.dd
def test_the_harness_dictionary_is_one_the_distribution_bundles():
    # IMAS_VERSION names a data dictionary, and IMAS-Python reads that variable
    # itself (imas.dd_zip). It has to be a version the package carries, which is
    # what the shot view asks of an entry; it names no file on disk.
    from imas import dd_zip

    versions = dd_zip.dd_xml_versions()
    assert IMAS_TEST_VERSION in versions, ('%r is not bundled: %r'
                                           % (IMAS_TEST_VERSION, versions))


def test_no_data_dictionary_file_is_asked_of_the_environment():
    # The shot view used to parse IDSDef_<IMAS_VERSION>.xml, which made
    # IMAS_DATA_DICTIONARIES_DIR mandatory and IMAS_MAJOR_VERSION a derived
    # companion. Neither is read any more, so neither is required: with both
    # absent, checkEnvSettings() -- which answers sys.exit() on a missing
    # variable -- still accepts the environment.
    for gone in ('IMAS_DATA_DICTIONARIES_DIR', 'IMAS_MAJOR_VERSION'):
        assert gone not in os.environ
    assert not hasattr(QVizGlobalOperations, 'getIDSDefFile')
    QVizGlobalOperations.checkEnvSettings()
