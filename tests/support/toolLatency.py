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
"""The §6.7 probe: what each tool gesture costs, in the two currencies.

§6.3 measured where the per-turn cost is -- the appended tail, not the
prefix -- and §6.6 measured where the model errs. §6.7 measures what each
gesture of a turn costs, in the two currencies a slow tool spends:

* the **wall** of the call, session side (IMAS reads, tree walks, figure
  builds) -- `load(slices="all")` being the known 26 s;
* the **size of the answer** in JSON bytes, which is what lands in the next
  turn: at the rates §6.3 measured on this node (a 16 KiB tool result added
  7 078 tokens and cost +1.85 s over a warm prefix), bytes convert to
  seconds of model time.

The gestures run in the order a typical turn runs them, on the reference
case opened once -- open, list, load, search, describe, plot -- and the
`all` load goes last, because it retires the `first` view the earlier
gestures read.

Run it to regenerate the pinned snapshot:

    python3 tests/support/toolLatency.py \
        --out tests/fixtures/tool_latency_2026_12.json

The suite does not re-run it (`test_208`'s pattern: the test pins the
snapshot, the probe re-measures). Re-running is for another node or another
case -- which is why the snapshot records the date, the case and the stack
it was taken on.
"""

import argparse
import json
import os
import platform
import sys
import tempfile
import time

TESTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TESTS_DIR not in sys.path:
    sys.path.insert(0, TESTS_DIR)

# The harness is the single source of the environment and of the reference
# case: importing it sets VIZ_HOME, the platform, the dictionary pins, and
# answers CASE_URI and the data dictionary the case was written with. It is
# imported before anything of imasviz, the way conftest.py imports before a
# test module does.
import conftest

CASE_URI = conftest.CASE_URI
CASE_DD = conftest.CASE_DATA_DICTIONARY_VERSION

# The rates §6.3 measured on this node's llama.cpp server: a 16 KiB tool
# result added 7 078 tokens and cost +1.85 s over a warm prefix.
BYTES_PER_TOKEN = 16 * 1024 / 7078.0
TOKENS_PER_SECOND = 3826.0

IDS_NAME = 'equilibrium'
IP_PATH = 'equilibrium.time_slice[0].global_quantities.ip'


def _countOf(answer):
    """What a list answer holds, or the count a dict answer carries."""
    if isinstance(answer, list):
        return len(answer)
    if isinstance(answer, dict):
        for key in ('count', 'total', 'total_quantities'):
            if isinstance(answer.get(key), int):
                return answer[key]
    return None


def audit(session):
    """The gesture order of a typical turn, one case opened once.

    Each entry is the name the table spells and the call the loop makes.
    The order is load-bearing: `load_ids(all)` retires the `first` view, so
    everything that reads the plain tree runs before it.
    """
    return (
        ('open_case', lambda: session.open_case(CASE_URI, CASE_DD)),
        ('list_case_idss', lambda: session.list_case_idss(CASE_URI)),
        ('list_idss', lambda: session.list_idss(CASE_URI)),
        ('load_ids_first',
         lambda: session.load_ids(CASE_URI, IDS_NAME, 0, 'first')),
        ('search_nodes', lambda: session.search_nodes(CASE_URI, 'flux')),
        ('list_quantities',
         lambda: session.list_quantities(CASE_URI, IDS_NAME, 0)),
        ('describe_node', lambda: session.describe_node(CASE_URI, IP_PATH)),
        ('describe_ids', lambda: session.describe_ids(CASE_URI, IDS_NAME, 0)),
        ('plot_one', lambda: session.plot_one(CASE_URI, IP_PATH)),
        ('load_ids_all',
         lambda: session.load_ids(CASE_URI, IDS_NAME, 0, 'all')),
    )


def measure(session):
    """One row per gesture: the wall of the call, the bytes of its answer."""
    rows = []
    for name, call in audit(session):
        started = time.perf_counter()
        answer = call()
        wall = time.perf_counter() - started
        blob = json.dumps(answer, sort_keys=True, default=str)
        rows.append({'name': name,
                     'wall_s': round(wall, 3),
                     'bytes': len(blob.encode('utf-8')),
                     'count': _countOf(answer)})
    return rows


def snapshot():
    """The full snapshot: date, case, stack, tail model, and the rows."""
    # A private HOME, the way the module fixture of test_100 gives it: the
    # gestures here write nothing, but the session reads the configuration
    # from HOME and the probe should not depend on what the user's own
    # ~/.imasviz holds.
    os.environ['HOME'] = tempfile.mkdtemp(prefix='toolLatencyHome')
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from mcp_server.core import McpGuiCore
    session = McpGuiCore()

    import imas
    import numpy
    import PySide6
    import pyqtgraph
    return {
        'measured': time.strftime('%Y-%m-%d'),
        'case': {'uri': CASE_URI, 'dd_version': CASE_DD},
        'stack': {
            'python': platform.python_version(),
            'numpy': numpy.__version__,
            'PySide6': PySide6.__version__,
            'pyqtgraph': pyqtgraph.__version__,
            # imas.__version__, not AL_VERSION: this module does not export
            # AL_VERSION (measured 2026-12-06, it answers ABSENT).
            'imas': imas.__version__,
        },
        'tail_model': {
            'bytes_per_token': round(BYTES_PER_TOKEN, 3),
            'tokens_per_second': TOKENS_PER_SECOND,
            'source': ('code_analysis.md section 6.3, measured on this node: '
                       '16 KiB -> 7 078 tokens -> +1.85 s over a warm prefix'),
        },
        'gestures': measure(session),
    }


def main():
    parser = argparse.ArgumentParser(description='the §6.7 latency probe')
    parser.add_argument('--out', help='write the snapshot JSON here '
                                      '(default: stdout)')
    args = parser.parse_args()
    data = snapshot()
    text = json.dumps(data, indent=2)
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as handle:
            handle.write(text + '\n')
        print('wrote %s' % args.out)
    else:
        print(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())