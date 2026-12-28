# Copyright holders : Commissariat à l'Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""The launcher asks for py-lmdb before it starts the application.

lmdb is the store the analysis gestures keep their results in
(`imasviz/VizAgent/data_cache.py`); the README names it a requirement, and
the single launcher — the one entry point the three site scripts all hand
off to — is where the requirement is answered:

* a node without lmdb gets it: the launcher announces the install, runs
  ``pip install --user lmdb`` once, and starts when the package is there;
* a node that will not take it is **refused by name** — exit 1, the words
  that say what lmdb is and the command that answers it — and the
  application is not started;
* a node with lmdb starts straight away: no install line, no delay.

The three scenarios are driven with a stand-in ``python`` on the PATH — the
one the launcher calls — so no real package is installed or refused, and the
exec line is reached as a line the stand-in echoes (``APP-STARTED``): the
pre-flight is in front of the application, not inside it.

The stand-in is also the interpreter the launcher *picks*: it imports
``imas``, so the launcher takes it before ``uv`` — a stand-in ``uv`` on the
same PATH answers every call by naming itself, and no scenario may see it.
That is the point of the selection: ``uv run python`` answers with a fresh
interpreter of its own, carrying neither the IMAS stack nor the user-site
packages (the reported ``lmdb is missing`` on a node where ``lmdb`` was
installed for the module's ``python3``).
"""

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
LAUNCHER = REPO / 'launch.sh'

# A python that imports imas (so the launcher picks it), answers
# `-c 'import lmdb'` from a marker file (touched by the `-m pip install`
# call), fails every other `-m` (the pip install), and announces the exec
# line when it is reached with a script path.
FAKE_PYTHON = """#!/usr/bin/env bash
case "$1" in
  -c)
    if [ "${2:-}" = 'import imas' ]; then exit 0; fi
    # an empty program succeeds, as it does on a real python
    if [ -z "${2:-}" ]; then exit 0; fi
    [ -f "$LMDB_MARKER" ] && exit 0
    exit 1
    ;;
  -m)
    # the marker is touched only when the install stands: a pip that failed
    # must not leave the package "installed" for the re-check
    [ "${FAKE_PIP_EXIT}" = "0" ] && touch "$LMDB_MARKER"
    exit "${FAKE_PIP_EXIT}"
    ;;
  *)
    echo "APP-STARTED"
    ;;
esac
"""

# A uv that names itself only when asked to *run* an interpreter: the
# stand-in python imports imas, so it must be picked before `uv run` is
# considered. `uv pip install` is a legitimate second installer when the
# interpreter's own pip is absent, so it answers like the pip did.
FAKE_UV = """#!/usr/bin/env bash
case "$1" in
  run)
    echo "UV-TAKEN"
    exit 1
    ;;
  pip)
    exit "${FAKE_PIP_EXIT}"
    ;;
esac
"""


def _run_launcher(tmp_path, lmdb_present, pip_exit=0):
    """One run of the launcher with stand-in python and uv on the PATH.

    The PATH is sanitised to the stand-ins alone: a real ``python3`` or
    ``uv`` on the host's PATH would otherwise win the interpreter race
    before the stand-in is asked.
    """
    assert LAUNCHER.is_file()
    bin_dir = tmp_path / 'bin'
    bin_dir.mkdir(exist_ok=True)
    for name, body in (('python', FAKE_PYTHON), ('uv', FAKE_UV)):
        fake = bin_dir / name
        fake.write_text(body)
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
    # The sanitised PATH holds no bash: the launcher and the stand-ins
    # are all `#!/usr/bin/env bash`, and the test runs `bash launch.sh`.
    shutil.copy(shutil.which('bash'), bin_dir / 'bash')
    # And no coreutils: the launcher locates the repo with dirname/pwd.
    # Those are the real ones, by name, so a stand-in python still wins
    # only where a python is asked for.
    for tool in ('dirname', 'pwd', 'touch'):
        shutil.copy(shutil.which(tool), bin_dir / tool)
    marker = tmp_path / 'lmdb_installed'
    if lmdb_present:
        marker.touch()
    env = dict(os.environ)
    env['PATH'] = str(bin_dir)
    env.pop('VIRTUAL_ENV', None)
    env['LMDB_MARKER'] = str(marker)
    env['FAKE_PIP_EXIT'] = str(pip_exit)
    return subprocess.run(['bash', str(LAUNCHER)], env=env, cwd=str(tmp_path),
                          capture_output=True, text=True, timeout=120)


def test_a_node_without_lmdb_installs_it(tmp_path):
    """The install runs once, succeeds, and the application starts."""
    done = _run_launcher(tmp_path, lmdb_present=False, pip_exit=0)
    assert done.returncode == 0, done.stderr
    assert 'lmdb is missing' in done.stdout
    assert 'lmdb installed' in done.stdout
    assert 'APP-STARTED' in done.stdout, 'the app starts once the package is in'


def test_a_node_that_will_not_take_it_is_refused_by_name(tmp_path):
    """pip fails: the launcher names lmdb, names the command, and does not
    start the application."""
    refused = _run_launcher(tmp_path, lmdb_present=False, pip_exit=1)
    assert refused.returncode == 1
    assert 'APP-STARTED' not in refused.stdout
    assert 'UV-TAKEN' not in refused.stdout
    assert 'lmdb is required' in refused.stderr
    assert 'pip install --user lmdb' in refused.stderr
    assert 'start IMASViz again' in refused.stderr


def test_a_node_with_lmdb_starts_straight_away(tmp_path):
    """The package is there: no install line, the application starts."""
    started = _run_launcher(tmp_path, lmdb_present=True)
    assert started.returncode == 0, started.stderr
    assert 'APP-STARTED' in started.stdout
    assert 'UV-TAKEN' not in started.stdout
    assert 'lmdb is missing' not in started.stdout
    assert 'installing' not in started.stdout


def test_the_west_launcher_carries_lmdb_into_its_venv():
    """The WEST site installs its stack into a virtualenv, where
    `pip install --user` does not apply — so lmdb is part of the venv's own
    packages, and the ensure line covers a venv an older script built."""
    west = REPO / 'scripts' / 'west' / 'run_imasviz.sh'
    text = west.read_text(encoding='utf-8')
    assert text.count('matplotlib lmdb') == 2, \
        'both pip lines of the WEST launcher must carry lmdb'
    assert 'import imas, lmdb' in text, \
        'the ensure line must ask for lmdb too'