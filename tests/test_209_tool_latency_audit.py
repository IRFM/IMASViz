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
"""The tool latency audit, pinned -- chantier 6.7.

§6.3 measured where the per-turn cost is -- the appended tail, not the
prefix -- and left the two numbers this audit stands on: a 16 KiB tool
result costs +1.85 s (+7 078 tokens) over a warm prefix, and
`load(slices="all")` is the known 26 s wall. §6.7 measured what each
gesture of a turn costs in both currencies -- the wall of the call, and
the bytes of its answer, which is what the next turn reads -- with the
probe `support/toolLatency.py`, on the reference case opened once.

The suite does not re-run the probe: this file pins the snapshot
(`fixtures/tool_latency_2026_12.json`, taken 2026-12-06 on WEST 54924
run 0, dd 3.35.0), the way test_208 pins the refusal census. The byte
counts are deterministic for the pinned case -- a tool whose answer
changes shape fails here, and the snapshot is regenerated on purpose,
visible rather than discovered in a report. The walls are node-bound and
are pinned by order and margin, not by value.

The `list_quantities` byte count is the one number re-measured after the
campaign: on 2026-12-15 the group answer of the quantities ask gained
its `element_count` field (the number a "how many probes" ask is
answered with -- test_238), and the same deterministic answer on the
same case weighs 11 207 bytes where it weighed 11 127. Everything else
in the snapshot still dates from 2026-12-06.

What is pinned:

* the snapshot carries what the report reads -- the date, the case and
  its dictionary, the stack, and the tail model, whose conversion rates
  are recomputed here from the §6.3 numbers they came from;
* the ten gestures of the audit order, each measured in both currencies;
* the wall ordering: `load_ids_all` is the slowest by a wide margin, and
  everything but `open_case` and `plot_one` is under a second;
* the tail ordering and the cap: `search_nodes` produces four times the
  16 KiB the loop appends -- the cap binds -- while `list_quantities`
  fits under it and is appended whole;
* the headline byte counts stand: 67 770 for `search_nodes` (200 matches
  at the default limit), 11 207 for `list_quantities`, 3 171 for
  `list_idss` against 1 236 for `list_case_idss`;
* the registry section §6.7 names every audited gesture -- the report
  cannot drift from the measurement it reports.
"""

import json
import os

FIXTURE = os.path.join(os.path.dirname(__file__), 'fixtures',
                       'tool_latency_2026_12.json')
REGISTRY = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        os.pardir, 'code_analysis.md')

#: The audit order the probe runs the gestures in. Load-bearing: the `all`
#: load retires the `first` view, so it goes last.
GESTURE_ORDER = ('open_case', 'list_case_idss', 'list_idss',
                 'load_ids_first', 'search_nodes', 'list_quantities',
                 'describe_node', 'describe_ids', 'plot_one',
                 'load_ids_all')

#: The loop's append cap (`agent.py:_CONTEXT_RESULT_CHARS`) and the §6.3
#: rates the tail model converts with.
CAP_CHARS = 16 * 1024
BYTES_PER_TOKEN = 16 * 1024 / 7078.0
TOKENS_PER_SECOND = 3826.0


def _snapshot():
    with open(FIXTURE, encoding='utf-8') as handle:
        return json.load(handle)


def _rows(snapshot):
    return {row['name']: row for row in snapshot['gestures']}


def test_the_snapshot_carries_what_the_report_reads():
    """Date, case, stack and the tail model -- and the rates are the §6.3 ones.

    The conversion is pinned by recomputation, not by value: the bytes-per-
    token the snapshot carries is the one 16 KiB / 7 078 tokens answers,
    so a snapshot that invents a rate fails here.
    """
    data = _snapshot()
    assert data['measured'] == '2026-12-06'
    assert data['case']['dd_version'] == '3.35.0'
    assert 'west/3/54924/0' in data['case']['uri']
    for name in ('python', 'numpy', 'PySide6', 'pyqtgraph', 'imas'):
        assert data['stack'][name], 'the stack must name %s' % name
    tail = data['tail_model']
    assert tail['bytes_per_token'] == round(BYTES_PER_TOKEN, 3)
    assert tail['tokens_per_second'] == TOKENS_PER_SECOND


def test_the_gestures_are_the_audit_order_and_each_was_measured():
    """The ten gestures, in order, each in both currencies."""
    rows = _rows(_snapshot())
    assert [row['name'] for row in _snapshot()['gestures']] == \
        list(GESTURE_ORDER)
    for name, row in rows.items():
        assert row['wall_s'] >= 0.0, name
        assert row['bytes'] > 0, name


def test_the_slowest_wall_is_the_all_load_by_a_wide_margin():
    """`load_ids_all` owns the wall -- 22 s against a next-slowest at 2.7 s.

    The walls are node-bound, so this pins the order and the margin, not
    the values: the all load is more than four times the next gesture,
    and everything but `open_case` and `plot_one` is under a second.
    """
    rows = _rows(_snapshot())
    walls = sorted(rows.items(), key=lambda pair: pair[1]['wall_s'],
                   reverse=True)
    assert walls[0][0] == 'load_ids_all'
    assert walls[0][1]['wall_s'] > 4.0 * walls[1][1]['wall_s']
    slow = {name for name, row in rows.items() if row['wall_s'] >= 1.0}
    assert slow == {'load_ids_all', 'open_case', 'plot_one'}


def test_the_tail_ordering_and_where_the_cap_binds():
    """`search_nodes` produces past the cap; `list_quantities` fits under it.

    The loop appends at most `_CONTEXT_RESULT_CHARS` (16 KiB) of a result.
    The search at its default limit produces four times that -- the cap
    binds, and the model reads the head plus the cut note -- while the
    quantities answer fits under the cap and goes through whole, so its
    raw size is the size the model pays. Everything else is a few KB at
    most: under half a second of model time at the §6.3 rates.
    """
    rows = _rows(_snapshot())
    byBytes = sorted(rows.items(), key=lambda pair: pair[1]['bytes'],
                     reverse=True)
    assert byBytes[0][0] == 'search_nodes'
    assert byBytes[0][1]['bytes'] > 4 * CAP_CHARS
    assert byBytes[1][0] == 'list_quantities'
    assert byBytes[1][1]['bytes'] < CAP_CHARS
    for name, row in list(byBytes)[2:]:
        assert row['bytes'] < 4000, (
            '%s answers %d bytes -- a producer the tail claims missed'
            % (name, row['bytes']))


def test_the_headline_byte_counts_stand():
    """The numbers the report's levers stand on, pinned.

    Deterministic for the pinned case: the grounded list holds 26 IDS
    against the declaration's 69 (the §6.5 gap), the search hits its
    200-match limit, and `equilibrium` occurrence 0 holds 44 filled
    tensors. A tool whose answer changes shape fails here and the
    snapshot is regenerated on purpose.
    """
    rows = _rows(_snapshot())
    assert rows['search_nodes']['bytes'] == 67770
    assert rows['search_nodes']['count'] == 200
    assert rows['list_quantities']['bytes'] == 11207
    assert rows['list_quantities']['count'] == 44
    assert rows['list_idss']['bytes'] == 3171
    assert rows['list_idss']['count'] == 69
    assert rows['list_case_idss']['bytes'] == 1236
    assert rows['list_case_idss']['count'] == 26


def test_the_registry_section_names_every_audited_gesture():
    """The §6.7 report cannot drift from the measurement it reports.

    The gesture names of the audit must each appear in the registry
    section, the way the user guide is checked against the session's
    vocabulary (test_178): a gesture the report stops naming, or one the
    probe gains without a section, is a drift between the two.
    """
    with open(REGISTRY, encoding='utf-8') as handle:
        text = handle.read()
    start = text.find('### 6.7')
    assert start != -1, 'code_analysis.md carries no section 6.7'
    end = text.find('\n### ', start + 1)
    section = text[start:] if end == -1 else text[start:end]
    for name in GESTURE_ORDER:
        assert name in section, \
            'the §6.7 section does not name the audited gesture %s' % name