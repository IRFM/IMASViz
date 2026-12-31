# Copyright holders : Commissariat à l'Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C
# open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted
# upon downloading the software and/or exercising any of the rights granted
# under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""Scripted scenarios for the agent tool-use dataset.

Each scenario is declarative: a prompt in French or English, the calls the
model should make **in the offered spelling** (group name + discriminant,
never the member name -- ``tools.resolveCall`` refuses a member asked
directly), and a final-answer template whose ``{r<i>.<path>}`` holes are
filled from the real tool results, in call order. An argument may carry
the same holes, so a call can address the figure the previous call drew
(``'figure_key': '{r2.figure}'``).

``allow_invalid`` marks the first call of a refusal scenario: it is meant
to be refused by name, and the next planned call is the corrected one.

Paths and numbers are the ones measured on the reference case
(``west/3/54924/0``, data dictionary ``3.35.0``) by the probes that
wrote this catalogue -- see ``tests/test_100_mcp_core_offscreen.py`` for
the same anchors (``equilibrium`` occurrence 0 keeps 489 signals, the
clock holds 49 samples).
"""

import os

CASE_URI = os.environ.get(
    'IMASVIZ_TEST_URI',
    'imas:hdf5?path=/afs/eufus.eu/g2itmdev/user/g2lfleur/public/imasdb/west/3/54924/0')
DD = os.environ.get('IMASVIZ_TEST_CASE_DD_VERSION', '3.35.0')
BAD_URI = 'imas:hdf5?path=/no/such/case'

IP = 'equilibrium.time_slice[0].global_quantities.ip'
BP = 'equilibrium.time_slice[0].global_quantities.beta_pol'
F = 'equilibrium.time_slice[0].profiles_1d.f'
TIME = 'equilibrium.time'
BAD_PATH = 'equilibrium.time_slice[0].global_quantities.pui'


def open_call(dd=True):
    args = {'action': 'open', 'uri': CASE_URI}
    if dd:
        args['dd_version'] = DD
    return ('manage_case', args)


def load_call(ids_name='equilibrium', occurrence=0):
    return ('manage_idss', {'action': 'load', 'uri': CASE_URI,
                            'ids_name': ids_name, 'occurrence': occurrence})


def setup_open_load(ids_name='equilibrium', occurrence=0):
    return [open_call(), load_call(ids_name, occurrence)]


def S(sid, family, language, prompt, calls, final, allow_invalid=False,
      setup=None):
    scenario = {'id': sid, 'family': family, 'language': language,
                'prompt': prompt, 'calls': calls, 'final': final,
                'allow_invalid': allow_invalid}
    if setup is not None:
        scenario['setup'] = setup
    return scenario


def _make_export_target(core):
    """Create the target folder the export scenario writes into.

    The generator runs each scenario with ``HOME`` pointed at a fresh
    folder, so the target lives under it and dies with the scenario.
    """
    import os as _os
    _os.makedirs(_os.path.join(_os.environ['HOME'], 'export-target'),
                 exist_ok=True)


SCENARIOS = [
    # ---------------------------------------------------------- manage_case
    S('case-open-fr', 'manage_case', 'fr',
      "Ouvre le cas west 54924 run 0, en pinning la version du dictionnaire 3.35.0.",
      [open_call()],
      "Le cas {r0.uri} est ouvert, dictionnaire {r0.dd_version}. "
      "Les occurrences equilibrium sont {r0.ids.equilibrium}."),
    S('case-open-en', 'manage_case', 'en',
      "Open the west 54924 run 0 case, pinning data dictionary version 3.35.0.",
      [open_call()],
      "The case {r0.uri} is open at data dictionary {r0.dd_version}. "
      "Its equilibrium occurrences are {r0.ids.equilibrium}."),
    S('case-list-empty-fr', 'manage_case', 'fr',
      "Quels cas sont ouverts en ce moment ?",
      [('manage_case', {'action': 'list'})],
      "Aucun cas n'est ouvert : la liste des cas est vide ({r0|len} cas)."),
    S('case-open-then-list-en', 'manage_case', 'en',
      "Open the west 54924 run 0 case and then list what is open.",
      [open_call(), ('manage_case', {'action': 'list'})],
      "Opened {r0.uri} (dictionary {r0.dd_version}), and the session now "
      "holds {r1|len} case(s): {r1.0.uri}, with {r1.0.signals} signals loaded."),
    S('case-close-fr', 'manage_case', 'fr',
      "Ferme le cas west 54924 run 0.",
      [open_call(), ('manage_case', {'action': 'close', 'uri': CASE_URI})],
      "Le cas {r0.uri} a été fermé."),
    S('case-open-refusal-then-correct-en', 'manage_case', 'en',
      "Open imas:hdf5?path=/no/such/case and, if that does not exist, "
      "open the west 54924 run 0 case instead.",
      [('manage_case', {'action': 'open', 'uri': BAD_URI, 'dd_version': DD}),
       open_call()],
      "The first case could not be opened, but {r1.uri} is open "
      "at dictionary {r1.dd_version}.",
      allow_invalid=True),

    # --------------------------------------------------------- manage_idss
    S('idss-declared-fr', 'manage_idss', 'fr',
      "Ouvre le cas west 54924 run 0 et liste les IDS déclarés par le dictionnaire.",
      [open_call(), ('manage_idss', {'action': 'declared', 'uri': CASE_URI})],
      "Le cas est ouvert. La liste déclarée compte {r1|len} IDS, "
      "dont equilibrium avec les occurrences {r1.0.occurrences}."),
    S('idss-filled-en', 'manage_idss', 'en',
      "Open the west 54924 run 0 case and list the IDSs the case actually holds data for.",
      [open_call(), ('manage_idss', {'action': 'filled', 'uri': CASE_URI})],
      "The case holds {r1|len} filled IDSs, equilibrium among them."),
    S('idss-load-fr', 'manage_idss', 'fr',
      "Ouvre le cas et charge l'occurrence 0 de equilibrium.",
      setup_open_load(),
      "L'occurrence {r1.loaded.1} de {r1.loaded.0} est chargée : "
      "{r1.signals} signaux dans l'arbre."),
    S('idss-load-occ1-en', 'manage_idss', 'en',
      "Open the west 54924 run 0 case and load occurrence 1 of equilibrium.",
      setup_open_load('equilibrium', 1),
      "Loaded {r1.loaded.0} occurrence {r1.loaded.1} ({r1.signals} signals)."),
    S('idss-load-magnetics-fr', 'manage_idss', 'fr',
      "Ouvre le cas et charge magnetics occurrence 0.",
      setup_open_load('magnetics', 0),
      "magnetics occurrence {r1.loaded.1} chargée : {r1.signals} signaux."),
    S('idss-load-refusal-then-correct-en', 'manage_idss', 'en',
      "Open the case, load the occurrence 0 of the 'equilibriums' IDS, "
      "and if that name is wrong, load equilibrium instead.",
      [open_call(),
       ('manage_idss', {'action': 'load', 'uri': CASE_URI,
                        'ids_name': 'equilibriums', 'occurrence': 0}),
       load_call()],
      "There is no 'equilibriums' IDS; equilibrium occurrence {r2.loaded.1} "
      "is loaded with {r2.signals} signals.",
      allow_invalid=True),

    # -------------------------------------------------------- inspect_tree
    S('tree-search-fr', 'inspect_tree', 'fr',
      "Ouvre le cas, charge equilibrium 0, et cherche les nœuds dont le nom contient 'ip'.",
      setup_open_load() + [('inspect_tree', {'action': 'search', 'uri': CASE_URI,
                                             'query': 'ip'})],
      "La recherche trouve {r2|len} nœud(s); le premier est {r2.0.data_name}."),
    S('tree-describe-node-en', 'inspect_tree', 'en',
      "Open the case, load equilibrium occurrence 0, and describe equilibrium.time.",
      setup_open_load() + [('inspect_tree', {'action': 'node', 'uri': CASE_URI,
                                             'path': TIME})],
      "{r2.name} is in {r2.units}, size {r2.size}, ranging from {r2.minimum} "
      "to {r2.maximum}."),
    S('tree-describe-ids-fr', 'inspect_tree', 'fr',
      "Ouvre le cas, charge equilibrium 0 et décris l'IDS equilibrium occurrence 0.",
      setup_open_load() + [('inspect_tree', {'action': 'ids', 'uri': CASE_URI,
                                             'ids_name': 'equilibrium',
                                             'occurrence': 0})],
      "equilibrium occurrence {r2.occurrence} : {r2.comment} "
      "(homogeneous_time={r2.homogeneous_time}, dictionnaire {r2.data_dictionary})."),
    S('tree-list-quantities-en', 'inspect_tree', 'en',
      "Open the case, load equilibrium 0 and list the quantities of equilibrium occurrence 0.",
      setup_open_load() + [('inspect_tree', {'action': 'quantities', 'uri': CASE_URI,
                                             'ids_name': 'equilibrium',
                                             'occurrence': 0})],
      "equilibrium occurrence {r2.occurrence} holds {r2.total_quantities} quantities."),
    S('tree-search-scoped-fr', 'inspect_tree', 'fr',
      "Ouvre le cas, charge equilibrium, et cherche 'global_quantities' dans equilibrium uniquement.",
      setup_open_load() + [('inspect_tree', {'action': 'search', 'uri': CASE_URI,
                                             'query': 'global_quantities',
                                             'ids_name': 'equilibrium'})],
      "Dans equilibrium, {r2|len} nœud(s) correspondent; le premier est "
      "{r2.0.data_name}."),
    S('tree-describe-refusal-then-correct-en', 'inspect_tree', 'en',
      "Open the case, load equilibrium 0, describe the pui quantity, "
      "and if it is not in the tree, describe equilibrium.time instead.",
      setup_open_load() + [('inspect_tree', {'action': 'node', 'uri': CASE_URI,
                                             'path': BAD_PATH}),
                           ('inspect_tree', {'action': 'node', 'uri': CASE_URI,
                                             'path': TIME})],
      "There is no pui quantity in this tree; {r3.name} is in {r3.units} "
      "and holds {r3.size} samples.",
      allow_invalid=True),

    # ----------------------------------------------------- manage_selection
    S('selection-select-fr', 'manage_selection', 'fr',
      "Ouvre le cas, charge equilibrium 0 et sélectionne le courant ip.",
      setup_open_load() + [('manage_selection', {'action': 'select', 'uri': CASE_URI,
                                                 'paths': [IP]})],
      "{r2.selection_size} signal sélectionné : {r2.selected.0}."),
    S('selection-list-en', 'manage_selection', 'en',
      "Open the case, load equilibrium 0, select ip and beta_pol, then list the selection.",
      setup_open_load() + [
          ('manage_selection', {'action': 'select', 'uri': CASE_URI, 'paths': [IP, BP]}),
          ('manage_selection', {'action': 'list', 'uri': CASE_URI})],
      "The selection holds {r3.count} signals: {r3.selection.0.data_name} "
      "and {r3.selection.1.data_name}."),
    S('selection-clear-fr', 'manage_selection', 'fr',
      "Ouvre le cas, charge equilibrium 0, sélectionne ip, puis vide la sélection.",
      setup_open_load() + [
          ('manage_selection', {'action': 'select', 'uri': CASE_URI, 'paths': [IP]}),
          ('manage_selection', {'action': 'clear', 'uri': CASE_URI})],
      "La sélection contenait {r2.selection_size} signal(s) et vient d'être vidée."),
    S('selection-select-refusal-then-correct-en', 'manage_selection', 'en',
      "Open the case, load equilibrium 0, select the pui quantity, "
      "and if it is not found, select ip instead.",
      setup_open_load() + [
          ('manage_selection', {'action': 'select', 'uri': CASE_URI, 'paths': [BAD_PATH]}),
          ('manage_selection', {'action': 'select', 'uri': CASE_URI, 'paths': [IP]})],
      "pui was not found in the tree; {r3.selected.0} is selected instead.",
      allow_invalid=True),

    # ---------------------------------------------------------------- plot
    S('plot-single-fr', 'plot', 'fr',
      "Ouvre le cas, charge equilibrium 0 et trace le courant ip en fonction du temps.",
      setup_open_load() + [('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP})],
      "Le courant ip est tracé dans la figure {r2.figure} ({r2.kind})."),
    S('plot-single-en', 'plot', 'en',
      "Open the case, load equilibrium 0 and plot beta_pol against time.",
      setup_open_load() + [('plot', {'mode': 'single', 'uri': CASE_URI, 'path': BP})],
      "beta_pol is plotted in {r2.figure} ({r2.kind})."),
    S('plot-single-into-existing-fr', 'plot', 'fr',
      "Ouvre le cas, charge equilibrium 0, trace ip, puis ajoute beta_pol dans la même figure.",
      setup_open_load() + [
          ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
          ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': BP,
                    'into_figure_key': '{r2.figure}'})],
      "ip est dans {r2.figure}, et beta_pol y a été ajouté : la figure "
      "contient désormais {r3.curves|len} courbes."),
    S('plot-slice-fr', 'plot', 'fr',
      "Ouvre le cas, charge equilibrium 0 et trace le profil f à t=35 s.",
      setup_open_load() + [('plot', {'mode': 'slice', 'uri': CASE_URI, 'path': F,
                                     'time': 35.0})],
      "Le profil f à t={r2.time_requested} s est tracé dans {r2.figure} "
      "({r2.drawn} points)."),
    S('plot-slices-en', 'plot', 'en',
      "Open the case, load equilibrium 0 and plot the f profile at t=33 s and t=40 s.",
      setup_open_load() + [('plot', {'mode': 'slices', 'uri': CASE_URI, 'path': F,
                                     'times': [33.0, 40.0]})],
      "{r2.figure} holds {r2.drawn} drawn points across {r2.traces|len} traces."),
    S('plot-selection-fr', 'plot', 'fr',
      "Ouvre le cas, charge equilibrium 0, sélectionne ip et beta_pol, puis trace la sélection.",
      setup_open_load() + [
          ('manage_selection', {'action': 'select', 'uri': CASE_URI, 'paths': [IP, BP]}),
          ('plot', {'mode': 'selection', 'uri': CASE_URI})],
      "La sélection a été tracée dans {r3.figures.0}."),
    S('plot-table-fr', 'plot', 'fr',
      "Ouvre le cas, charge equilibrium 0 et mets ip et equilibrium.time dans un table plot.",
      setup_open_load() + [('plot', {'mode': 'table', 'uri': CASE_URI,
                                     'paths': [IP, TIME]})],
      "La fenêtre {r2.figure} contient {r2.panels} panneaux."),
    S('plot-stacked-en', 'plot', 'en',
      "Open the case, load equilibrium 0 and stack ip in a stacked plot view.",
      setup_open_load() + [('plot', {'mode': 'stacked', 'uri': CASE_URI, 'paths': [IP]})],
      "{r2.figure} stacks {r2.panels} panel(s) along {r2.axis}."),
    S('plot-scatter-fr', 'plot', 'fr',
      "Ouvre le cas, charge equilibrium 0 et trace beta_pol en fonction de ip.",
      setup_open_load() + [('plot', {'mode': 'scatter', 'uri': CASE_URI,
                                     'x_path': IP, 'y_path': BP})],
      "Le nuage {r2.x_path} -> {r2.y_path} est dans {r2.figure} "
      "({r2.points} point(s))."),
    S('plot-single-refusal-then-correct-en', 'plot', 'en',
      "Open the case, load equilibrium 0 and plot the pui quantity; "
      "if it is not found, plot ip instead.",
      setup_open_load() + [('plot', {'mode': 'single', 'uri': CASE_URI, 'path': BAD_PATH}),
                           ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP})],
      "pui was not found; ip is plotted in {r3.figure} instead.",
      allow_invalid=True),

    # ----------------------------------------------------------- get_signal
    S('signal-time-fr', 'get_signal', 'fr',
      "Ouvre le cas, charge equilibrium 0 et donne les valeurs d'equilibrium.time.",
      setup_open_load() + [('get_signal', {'uri': CASE_URI, 'path': TIME})],
      "equilibrium.time est une courbe de {r2.x|len} échantillons, "
      "de {r2.x.0} à {r2.x.48} s."),
    S('signal-ip-en', 'get_signal', 'en',
      "Open the case, load equilibrium 0 and read the ip series.",
      setup_open_load() + [('get_signal', {'uri': CASE_URI, 'path': IP})],
      "ip is a {r2.kind} of {r2.x|len} samples."),
    S('signal-refusal-then-correct-fr', 'get_signal', 'fr',
      "Ouvre le cas, charge equilibrium 0 et lis pui ; si le chemin est refusé, lis equilibrium.time à la place.",
      setup_open_load() + [('get_signal', {'uri': CASE_URI, 'path': BAD_PATH}),
                           ('get_signal', {'uri': CASE_URI, 'path': TIME})],
      "Le chemin pui est refusé ; equilibrium.time est lu : {r3.x|len} échantillons.",
      allow_invalid=True),

    # ----------------------------------------------------------------- axes
    S('axes-ip-fr', 'axes', 'fr',
      "Ouvre le cas, charge equilibrium 0 et décris les axes de ip.",
      setup_open_load() + [('axes', {'uri': CASE_URI, 'path': IP})],
      "ip est dessiné le long de {r2.draws_along} ; l'axe {r2.axes.0.name} "
      "compte {r2.axes.0.length} éléments."),
    S('axes-f-en', 'axes', 'en',
      "Open the case, load equilibrium 0 and describe the axes of profiles_1d.f.",
      setup_open_load() + [('axes', {'uri': CASE_URI, 'path': F})],
      "f draws along {r2.draws_along} and also carries the {r2.axes.1.name} "
      "coordinate (unit {r2.axes.1.unit})."),
    S('axes-refusal-then-correct-fr', 'axes', 'fr',
      "Ouvre le cas, charge equilibrium 0 et décris les axes de pui ; si le chemin est refusé, décris ceux de ip.",
      setup_open_load() + [('axes', {'uri': CASE_URI, 'path': BAD_PATH}),
                           ('axes', {'uri': CASE_URI, 'path': IP})],
      "Les axes de pui sont refusés ; ceux de ip dessinent le long de {r3.draws_along}.",
      allow_invalid=True),

    # ----------------------------------------------------------- plot_values
    S('values-line-fr', 'plot_values', 'fr',
      "Trace la courbe des valeurs 1, 2, 3 en abscisses 0, 1, 2, étiquetée 'probe'.",
      [('plot_values', {'y': [1.0, 2.0, 3.0], 'x': [0.0, 1.0, 2.0],
                        'label': 'probe'})],
      "La courbe 'probe' de {r0.points} points est dessinée dans {r0.figure}."),
    S('values-no-x-en', 'plot_values', 'en',
      "Draw the values 4, 9, 16 as a curve without giving an x axis.",
      [('plot_values', {'y': [4.0, 9.0, 16.0]})],
      "The curve of {r0.points} points is drawn in {r0.figure}."),
    S('values-refusal-then-correct-fr', 'plot_values', 'fr',
      "Trace une courbe vide, puis trace la courbe des valeurs 1, 2, 3.",
      [('plot_values', {'y': []}),
       ('plot_values', {'y': [1.0, 2.0, 3.0]})],
      "La courbe vide a été refusée ; la courbe de {r1.points} points est dans {r1.figure}.",
      allow_invalid=True),

    # ---------------------------------------------------------- equilibrium
    S('equi-surfaces-fr', 'equilibrium', 'fr',
      "Ouvre le cas et dessine les surfaces de flux aux instants 33 et 40 s.",
      [open_call(), ('equilibrium', {'action': 'surfaces', 'uri': CASE_URI,
                                     'times': [33.0, 40.0]})],
      "La figure {r1.figure} dessine {r1.frames|len} cadres de surfaces de flux."),
    S('equi-at-time-en', 'equilibrium', 'en',
      "Open the case and show the equilibrium at t=35 s.",
      [open_call(), ('equilibrium', {'action': 'at_time', 'uri': CASE_URI,
                                     'time': 35.0})],
      "At t={r1.time_requested} s the slice is {r1.time_slice_time} s "
      "(index {r1.slice_index}), b0={r1.b0_T} T, r0={r1.r0_m} m."),
    S('equi-surfaces-occ1-fr', 'equilibrium', 'fr',
      "Ouvre le cas et dessine les surfaces de flux de l'occurrence 1 à t=35 s.",
      [open_call(), ('equilibrium', {'action': 'surfaces', 'uri': CASE_URI,
                                     'times': [35.0], 'occurrence': 1})],
      "Les surfaces de l'occurrence {r1.occurrence} sont dans {r1.figure} "
      "({r1.frames|len} cadre(s))."),
    S('equi-at-time-two-instants-en', 'equilibrium', 'en',
      "Open the case, show the equilibrium at t=999 s, then show it at t=35 s.",
      [open_call(), ('equilibrium', {'action': 'at_time', 'uri': CASE_URI,
                                     'time': 999.0}),
       ('equilibrium', {'action': 'at_time', 'uri': CASE_URI, 'time': 35.0})],
      "The equilibrium at t={r2.time_requested} s is shown in {r2.figure} "
      "(clamped={r2.clamped})."),

    # -------------------------------------------------------- transform_curve
    S('transform-scale-fr', 'transform_curve', 'fr',
      "Ouvre le cas, charge equilibrium 0, trace ip, puis multiplie la courbe par 2.",
      setup_open_load() + [
          ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
          ('transform_curve', {'operation': 'scale', 'figure_key': '{r2.figure}',
                               'factor': 2.0})],
      "La courbe de {r3.window} a été multipliée par {r3.factor}."),
    S('transform-shift-en', 'transform_curve', 'en',
      "Open the case, load equilibrium 0, plot ip, then shift the curve by 10.",
      setup_open_load() + [
          ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
          ('transform_curve', {'operation': 'shift', 'figure_key': '{r2.figure}',
                               'offset': 10.0})],
      "The curve on {r3.window} was shifted by {r3.offset}."),
    S('transform-normalize-fr', 'transform_curve', 'fr',
      "Ouvre le cas, charge equilibrium 0, trace ip, puis normalise la courbe.",
      setup_open_load() + [
          ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
          ('transform_curve', {'operation': 'normalize', 'figure_key': '{r2.figure}'})],
      "La courbe de {r3.window} a été normalisée."),
    S('transform-reset-en', 'transform_curve', 'en',
      "Open the case, load equilibrium 0, plot ip, scale it by 2, then reset it.",
      setup_open_load() + [
          ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
          ('transform_curve', {'operation': 'scale', 'figure_key': '{r2.figure}',
                               'factor': 2.0}),
          ('transform_curve', {'operation': 'reset', 'figure_key': '{r2.figure}'})],
      "The curve on {r4.window} is back to the data as drawn."),
    S('transform-remove-fr', 'transform_curve', 'fr',
      "Ouvre le cas, charge equilibrium 0, trace ip, puis retire la courbe.",
      setup_open_load() + [
          ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
          ('transform_curve', {'operation': 'remove', 'figure_key': '{r2.figure}'})],
      "La courbe a été retirée de {r3.window}."),
    S('transform-refusal-then-correct-en', 'transform_curve', 'en',
      "Scale the curve of the figure Plot99 by 2; if that figure does not "
      "exist, open the case, load equilibrium 0, plot ip and scale it by 2.",
      [('transform_curve', {'operation': 'scale', 'figure_key': 'Plot99',
                            'factor': 2.0}),
       open_call(), load_call(),
       ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
       ('transform_curve', {'operation': 'scale', 'figure_key': '{r3.figure}',
                            'factor': 2.0})],
      "Plot99 does not exist; ip is plotted in {r3.figure} and scaled by {r4.factor}.",
      allow_invalid=True),

    # ------------------------------------------------------------ read_figure
    S('read-stats-fr', 'read_figure', 'fr',
      "Ouvre le cas, charge equilibrium 0, trace ip, puis donne les statistiques de la courbe.",
      setup_open_load() + [
          ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
          ('read_figure', {'action': 'stats', 'figure_key': '{r2.figure}'})],
      "La fenêtre {r3.window} compte {r3.count} courbe(s) ; la première a "
      "{r3.curves.0.n} points, minimum {r3.curves.0.min}, maximum {r3.curves.0.max}."),
    S('read-stats-en', 'read_figure', 'en',
      "Open the case, load equilibrium 0, plot beta_pol and read its statistics.",
      setup_open_load() + [
          ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': BP}),
          ('read_figure', {'action': 'stats', 'figure_key': '{r2.figure}'})],
      "{r3.curves.0.name} has {r3.curves.0.n} points, mean {r3.curves.0.mean}."),
    S('read-export-fr', 'read_figure', 'fr',
      "Ouvre le cas, charge equilibrium 0, trace ip et exporte la figure en PNG.",
      setup_open_load() + [
          ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
          ('read_figure', {'action': 'export', 'figure_key': '{r2.figure}',
                           'format': 'png'})],
      "La figure {r2.figure} a été exportée en PNG."),
    S('read-refusal-then-correct-en', 'read_figure', 'en',
      "Read the statistics of figure Plot99; if it does not exist, open "
      "the case, load equilibrium 0, plot ip and read its statistics.",
      [('read_figure', {'action': 'stats', 'figure_key': 'Plot99'}),
       open_call(), load_call(),
       ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
       ('read_figure', {'action': 'stats', 'figure_key': '{r3.figure}'})],
      "Plot99 does not exist; {r4.curves.0.name} has {r4.curves.0.n} points.",
      allow_invalid=True),

    # --------------------------------------------------------- configure_axes
    S('axes-range-fr', 'configure_axes', 'fr',
      "Ouvre le cas, charge equilibrium 0, trace ip, puis limite l'abscisse à 32-49 s.",
      setup_open_load() + [
          ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
          ('configure_axes', {'operation': 'range', 'figure_key': '{r2.figure}',
                              'xmin': 32.0, 'xmax': 49.0})],
      "L'abscisse de {r3.window} est épinglée (xRange {r3.xRange.0} à {r3.xRange.1})."),
    S('axes-range-en', 'configure_axes', 'en',
      "Open the case, load equilibrium 0, plot ip and set the x range to 35-45.",
      setup_open_load() + [
          ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
          ('configure_axes', {'operation': 'range', 'figure_key': '{r2.figure}',
                              'xmin': 35.0, 'xmax': 45.0})],
      "{r3.window} is pinned to x from {r3.xRange.0} to {r3.xRange.1}."),
    S('axes-invert-fr', 'configure_axes', 'fr',
      "Ouvre le cas, charge equilibrium 0, trace ip, puis inverse l'axe des abscisses.",
      setup_open_load() + [
          ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
          ('configure_axes', {'operation': 'invert', 'figure_key': '{r2.figure}',
                              'x': True})],
      "L'axe des abscisses de {r3.window} est inversé."),
    S('axes-refusal-then-correct-en', 'configure_axes', 'en',
      "Set the range of figure Plot99; if it does not exist, open the "
      "case, load equilibrium 0, plot ip and set its x range to 32-49.",
      [('configure_axes', {'operation': 'range', 'figure_key': 'Plot99',
                           'xmin': 32.0, 'xmax': 49.0}),
       open_call(), load_call(),
       ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
       ('configure_axes', {'operation': 'range', 'figure_key': '{r3.figure}',
                           'xmin': 32.0, 'xmax': 49.0})],
      "Plot99 does not exist; {r4.window} is pinned to x from {r4.xRange.0} "
      "to {r4.xRange.1}.",
      allow_invalid=True),

    # -------------------------------------------------------- analyze_signal
    S('analyze-spectrum-fr', 'analyze_signal', 'fr',
      "Ouvre le cas, charge equilibrium 0 et calcule le spectre de ip.",
      setup_open_load() + [('analyze_signal', {'action': 'spectrum', 'uri': CASE_URI,
                                               'path': IP})],
      "Le pic dominant de ip est à {r2.peaks.0.frequency} Hz "
      "(période {r2.peaks.0.period} s, fraction {r2.peaks.0.fraction})."),
    S('analyze-spectrum-en', 'analyze_signal', 'en',
      "Open the case, load equilibrium 0 and find the dominant frequency of beta_pol.",
      setup_open_load() + [('analyze_signal', {'action': 'spectrum', 'uri': CASE_URI,
                                               'path': BP})],
      "The dominant peak of beta_pol is at {r2.peaks.0.frequency} Hz "
      "(period {r2.peaks.0.period} s)."),
    S('analyze-correlate-fr', 'analyze_signal', 'fr',
      "Ouvre le cas, charge equilibrium 0 et calcule la corrélation croisée de ip et beta_pol.",
      setup_open_load() + [('analyze_signal', {'action': 'correlate', 'uri': CASE_URI,
                                               'path': IP, 'path_b': BP})],
      "Le décalage optimal est de {r2.lag_samples} échantillon(s) "
      "({r2.lag_time} s), corrélation {r2.correlation}."),
    S('analyze-align-en', 'analyze_signal', 'en',
      "Open the case, load equilibrium 0 and align ip with beta_pol.",
      setup_open_load() + [('analyze_signal', {'action': 'align', 'uri': CASE_URI,
                                               'path': IP, 'path_b': BP})],
      "ip and beta_pol align on {r2.num_points} points at {r2.fs_hz} Hz."),
    S('analyze-derivative-fr', 'analyze_signal', 'fr',
      "Ouvre le cas, charge equilibrium 0 et calcule la dérivée de ip.",
      setup_open_load() + [('analyze_signal', {'action': 'derivative', 'uri': CASE_URI,
                                               'path': IP})],
      "La dérivée de ip compte {r2.samples} échantillons sur "
      "[{r2.span.0}, {r2.span.1}] s, minimum {r2.min}."),
    S('analyze-coupling-en', 'analyze_signal', 'en',
      "Open the case, load equilibrium 0 and compute the windowed coupling between ip and beta_pol.",
      setup_open_load() + [('analyze_signal', {'action': 'coupling', 'uri': CASE_URI,
                                               'path': IP, 'path_b': BP})],
      "The rolling coupling between ip and beta_pol is valid over "
      "{r2.valid_fraction} of the window."),
    S('analyze-spectrum-report-fr', 'analyze_signal', 'fr',
      "Ouvre le cas, charge equilibrium 0 et génère le rapport spectre de ip.",
      setup_open_load() + [('analyze_signal', {'action': 'spectrum_report',
                                               'uri': CASE_URI, 'path': IP})],
      "Le fichier spectre de ip ({r2.peaks} pics) : {r2.saved_to}."),
    S('analyze-refusal-then-correct-en', 'analyze_signal', 'en',
      "Open the case, load equilibrium 0 and compute the spectrum of the "
      "pui quantity; if it is refused, compute the spectrum of ip instead.",
      setup_open_load() + [('analyze_signal', {'action': 'spectrum', 'uri': CASE_URI,
                                               'path': BAD_PATH}),
                           ('analyze_signal', {'action': 'spectrum', 'uri': CASE_URI,
                                               'path': IP})],
      "pui was refused; the dominant peak of ip is at {r3.peaks.0.frequency} Hz.",
      allow_invalid=True),

    # ------------------------------------------------------- derived_quantity
    S('derived-beta-fr', 'derived_quantity', 'fr',
      "Ouvre le cas, charge equilibrium 0 et calcule beta_normal.",
      setup_open_load() + [('derived_quantity', {'quantity': 'beta_normal',
                                                 'uri': CASE_URI})],
      "beta_normal compte {r2.beta_normal|len} valeurs, la première vaut "
      "{r2.beta_normal.0}."),
    S('derived-pressure-en', 'derived_quantity', 'en',
      "Open the case, load equilibrium 0 and compute the total pressure.",
      setup_open_load() + [('derived_quantity', {'quantity': 'total_pressure',
                                                 'uri': CASE_URI})],
      "The total pressure series holds {r2.pressure|len} values, "
      "starting at {r2.pressure.0}."),
    S('derived-greenwald-fr', 'derived_quantity', 'fr',
      "Ouvre le cas, charge equilibrium 0 et calcule la fraction de Greenwald.",
      setup_open_load() + [('derived_quantity', {'quantity': 'greenwald',
                                                 'uri': CASE_URI,
                                                 'n_e_path': IP, 'ip_path': IP,
                                                 'area_path': IP})],
      "La fraction de Greenwald compte {r2.greenwald_fraction|len} valeurs."),
    S('derived-refusal-then-correct-en', 'derived_quantity', 'en',
      "Open the case, load equilibrium 0 and compute a derived quantity "
      "named 'beta'; if that name is refused, compute beta_normal instead.",
      setup_open_load() + [('derived_quantity', {'quantity': 'beta', 'uri': CASE_URI}),
                           ('derived_quantity', {'quantity': 'beta_normal',
                                                 'uri': CASE_URI})],
      "'beta' is not a quantity; beta_normal holds {r3.beta_normal|len} values.",
      allow_invalid=True),

    # -------------------------------------------------------- describe_method
    S('method-spectrum-fr', 'describe_method', 'fr',
      "Comment est calculé le spectre d'un signal ?",
      [('describe_method', {'name': 'spectrum'})],
      "Le spectre est : {r0.summary} ({r0.detail})"),
    S('method-correlation-en', 'describe_method', 'en',
      "How is the cross-correlation computed?",
      [('describe_method', {'name': 'correlate'})],
      "{r0.summary}"),
    S('method-list-fr', 'describe_method', 'fr',
      "Quelles méthodes d'analyse sont documentées ?",
      [('describe_method', {})],
      "Les méthodes documentées sont : {r0.methods|len} entrées "
      "(première : {r0.methods.0.name})."),

    # ---------------------------------------------------------- manage_window
    S('window-list-fr', 'manage_window', 'fr',
      "Ouvre le cas, charge equilibrium 0, trace ip et liste les fenêtres ouvertes.",
      setup_open_load() + [
          ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
          ('manage_window', {'action': 'list'})],
      "Il y a {r3|len} fenêtre(s) ouverte(s), dont {r3.1.key} ({r3.1.kind})."),
    S('window-hide-show-en', 'manage_window', 'en',
      "Open the case, load equilibrium 0, plot ip, hide the figure, then show it again.",
      setup_open_load() + [
          ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
          ('manage_window', {'action': 'hide', 'window': '{r2.figure}'}),
          ('manage_window', {'action': 'show', 'window': '{r2.figure}'})],
      "{r2.figure} was hidden and shown again (visible={r4.visible})."),
    S('window-close-fr', 'manage_window', 'fr',
      "Ouvre le cas, charge equilibrium 0, trace ip, puis ferme la figure.",
      setup_open_load() + [
          ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
          ('manage_window', {'action': 'close', 'window': '{r2.figure}'})],
      "La figure {r3.closed} est fermée."),
    S('window-refusal-then-correct-en', 'manage_window', 'en',
      "Hide the figure Plot99; if it does not exist, open the case, "
      "load equilibrium 0, plot ip and hide that figure.",
      [('manage_window', {'action': 'hide', 'window': 'Plot99'}),
       open_call(), load_call(),
       ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
       ('manage_window', {'action': 'hide', 'window': '{r3.figure}'})],
      "Plot99 does not exist; {r4.key} is now hidden (visible={r4.visible}).",
      allow_invalid=True),

    # ---------------------------------------------------------------- plugin
    S('plugin-list-fr', 'plugin', 'fr',
      "Ouvre le cas et liste les plugins offerts sur equilibrium.",
      [open_call(), ('plugin', {'action': 'list', 'uri': CASE_URI,
                                'ids_name': 'equilibrium'})],
      "equilibrium offre {r1.entries|len} entrée(s) de plugin; la première "
      "est {r1.entries.0.plugin} (entrée {r1.entries.0.entry})."),
    S('plugin-list-en', 'plugin', 'en',
      "Open the case and list the plugins offered on core_profiles.",
      [open_call(), ('plugin', {'action': 'list', 'uri': CASE_URI,
                                'ids_name': 'core_profiles'})],
      "core_profiles offers {r1.entries|len} plugin entry(ies)."),
    S('plugin-run-fr', 'plugin', 'fr',
      "Ouvre le cas, charge equilibrium 0 et ouvre le plugin "
      "equilibriumsurfaces, entrée 0.",
      setup_open_load() + [('plugin', {'action': 'run', 'uri': CASE_URI,
                                       'plugin': 'equilibriumsurfaces',
                                       'entry': 0, 'occurrence': 0})],
      "Le plugin equilibriumsurfaces (entrée {r2.ran.entry}) a dessiné "
      "{r2.drawn.0}."),
    S('plugin-run-refusal-then-correct-en', 'plugin', 'en',
      "Open the case and run the 'nope' plugin on equilibrium; if it is "
      "refused, list the plugins offered on equilibrium instead.",
      [open_call(),
       ('plugin', {'action': 'run', 'uri': CASE_URI, 'plugin': 'nope',
                   'entry': 0, 'occurrence': 0}),
       ('plugin', {'action': 'list', 'uri': CASE_URI,
                   'ids_name': 'equilibrium'})],
      "There is no 'nope' plugin; equilibrium offers {r2.entries|len} entries.",
      allow_invalid=True),

    # -------------------------------------------------------- manage_session
    S('session-save-fr', 'manage_session', 'fr',
      "Ouvre le cas, charge equilibrium 0, trace ip et enregistre la session sous le nom 'probe-session'.",
      setup_open_load() + [
          ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
          ('manage_session', {'action': 'save', 'name': 'probe-session'})],
      "La session est enregistrée dans {r3.saved_to}."),
    S('session-list-en', 'manage_session', 'en',
      "List the saved sessions.",
      [('manage_session', {'action': 'list_sessions'})],
      "The session folder holds {r0.sessions|len} session(s)."),
    S('session-save-restore-fr', 'manage_session', 'fr',
      "Ouvre le cas, charge equilibrium 0, trace ip, enregistre la session 'probe-session' puis restaure-la.",
      setup_open_load() + [
          ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
          ('manage_session', {'action': 'save', 'name': 'probe-session'}),
          ('manage_session', {'action': 'restore', 'name': 'probe-session'})],
      "La session 'probe-session' a été enregistrée dans {r3.saved_to} puis restaurée."),
    S('session-configurations-en', 'manage_session', 'en',
      "List the saved configurations of kind selection.",
      [('manage_session', {'action': 'list_configurations', 'kind': 'selection'})],
      "The selection configurations are: {r0.selection}."),
    S('session-save-selection-fr', 'manage_session', 'fr',
      "Ouvre le cas, charge equilibrium 0, sélectionne ip et enregistre la sélection sous le nom 'probe-selection'.",
      setup_open_load() + [
          ('manage_selection', {'action': 'select', 'uri': CASE_URI, 'paths': [IP]}),
          ('manage_session', {'action': 'save_selection', 'uri': CASE_URI,
                              'name': 'probe-selection'})],
      "La sélection 'probe-selection' ({r3.count} signal(s)) a été "
      "enregistrée dans {r3.saved_to}."),
    S('session-apply-configuration-fr', 'manage_session', 'fr',
      "Ouvre le cas, charge equilibrium 0, sélectionne ip, enregistre la sélection 'probe-selection' puis applique-la.",
      setup_open_load() + [
          ('manage_selection', {'action': 'select', 'uri': CASE_URI, 'paths': [IP]}),
          ('manage_session', {'action': 'save_selection', 'uri': CASE_URI,
                              'name': 'probe-selection'}),
          ('manage_session', {'action': 'apply', 'uri': CASE_URI,
                              'name': 'probe-selection'})],
      "La configuration 'probe-selection' a été appliquée au cas {r0.uri}."),
    S('session-save-plot-config-en', 'manage_session', 'en',
      "Open the case, load equilibrium 0, plot ip and save the plot configuration as 'probe-plot'.",
      setup_open_load() + [
          ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
          ('manage_session', {'action': 'save_plot_configuration', 'uri': CASE_URI,
                              'figure_key': '{r2.figure}', 'name': 'probe-plot'})],
      "The plot configuration 'probe-plot' was saved for figure {r2.figure}."),
    S('session-restore-refusal-then-correct-en', 'manage_session', 'en',
      "Restore the session 'nope'; if it does not exist, list the saved sessions instead.",
      [('manage_session', {'action': 'restore', 'name': 'nope'}),
       ('manage_session', {'action': 'list_sessions'})],
      "There is no 'nope' session; the folder holds {r1.sessions|len} session(s).",
      allow_invalid=True),

    # --------------------------------------------------------- generate_report
    S('report-plot-fr', 'generate_report', 'fr',
      "Ouvre le cas, charge equilibrium 0, trace ip et génère le rapport de la figure.",
      setup_open_load() + [
          ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
          ('generate_report', {'scope': 'plot', 'figure_key': '{r2.figure}'})],
      "Le rapport de {r2.figure} est écrit dans {r3.saved_to}."),
    S('report-case-en', 'generate_report', 'en',
      "Open the case, load equilibrium 0 and generate the case report.",
      setup_open_load() + [('generate_report', {'scope': 'case_loaded',
                                                'uri': CASE_URI})],
      "The case report is written to {r2.saved_to}."),
    S('report-case-ids-fr', 'generate_report', 'fr',
      "Ouvre le cas et génère le rapport des IDS du cas.",
      [open_call(), ('generate_report', {'scope': 'case_ids', 'uri': CASE_URI})],
      "Le rapport des IDS est écrit dans {r1.saved_to}."),
    S('report-refusal-then-correct-en', 'generate_report', 'en',
      "Generate the plot report for figure Plot99; if it does not exist, "
      "open the case and generate its case report instead.",
      [('generate_report', {'scope': 'plot', 'figure_key': 'Plot99'}),
       open_call(), load_call(),
       ('generate_report', {'scope': 'case_loaded', 'uri': CASE_URI})],
      "Plot99 does not exist; the case report is written to {r3.saved_to}.",
      allow_invalid=True),

    # ------------------------------------------------------------ export_to_ids
    S('export-success-fr', 'export_to_ids', 'fr',
      "Ouvre le cas, charge equilibrium 0 et exporte les IDS ouverts vers un nouveau cas HDF5.",
      setup_open_load() + [('export_to_ids', {
          'uri': CASE_URI,
          'target_uri': 'imas:hdf5?path={HOME}/export-target'})],
      "Les IDS ouverts de {r0.uri} ont été exportés dans {r2.written_to}.",
      setup=_make_export_target),
    S('export-refusal-then-correct-en', 'export_to_ids', 'en',
      "Export the open case to imas:hdf5?path=/no/such/target; if that "
      "fails, list the cases instead.",
      [('export_to_ids', {'uri': CASE_URI,
                          'target_uri': 'imas:hdf5?path=/no/such/target'}),
       ('manage_case', {'action': 'list'})],
      "The export to /no/such/target was refused; the session holds "
      "{r1|len} case(s).",
      allow_invalid=True),

    # ------------------------------------------------------ find_plasma_phases
    S('phases-ip-fr', 'find_plasma_phases', 'fr',
      "Ouvre le cas, charge equilibrium 0 et découpe le tir en phases à partir de ip.",
      setup_open_load() + [('find_plasma_phases', {'uri': CASE_URI,
                                                   'signals': [IP]})],
      "Le tir est découpé sur [{r2.window.0}, {r2.window.1}] s en "
      "{r2.segments|len} segment(s)."),
    S('phases-two-signals-en', 'find_plasma_phases', 'en',
      "Open the case, load equilibrium 0 and cut the shot into phases from ip and beta_pol.",
      setup_open_load() + [('find_plasma_phases', {'uri': CASE_URI,
                                                   'signals': [IP, BP]})],
      "The shot window is [{r2.window.0}, {r2.window.1}] s, split into "
      "{r2.segments|len} segment(s)."),
    S('phases-refusal-then-correct-fr', 'find_plasma_phases', 'fr',
      "Ouvre le cas, charge equilibrium 0 et découpe le tir à partir de pui ; si le chemin est refusé, utilise ip.",
      setup_open_load() + [('find_plasma_phases', {'uri': CASE_URI,
                                                   'signals': [BAD_PATH]}),
                           ('find_plasma_phases', {'uri': CASE_URI,
                                                   'signals': [IP]})],
      "Le chemin pui est refusé ; le tir est découpé en {r3.segments|len} "
      "segment(s) à partir de ip.",
      allow_invalid=True),

    # ---------------------------------------------------------- get_screenshot
    S('screenshot-figure-fr', 'get_screenshot', 'fr',
      "Ouvre le cas, charge equilibrium 0, trace ip et capture la figure.",
      setup_open_load() + [
          ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
          ('get_screenshot', {'window': '{r2.figure}'})],
      "La capture de {r2.figure} a été prise."),
    S('screenshot-case-en', 'get_screenshot', 'en',
      "Open the case and capture the case view.",
      [open_call(), ('get_screenshot', {'window': CASE_URI})],
      "The case view of {r0.uri} was captured."),

    # --------------------------------------------------------------- get_logs
    S('logs-fr', 'get_logs', 'fr',
      "Ouvre le cas, charge equilibrium 0, trace ip et lis les dernières lignes du journal du cas.",
      setup_open_load() + [
          ('plot', {'mode': 'single', 'uri': CASE_URI, 'path': IP}),
          ('get_logs', {'uri': CASE_URI, 'tail': 3})],
      "Le journal de {r3.uri} contient {r3.lines|len} ligne(s) ; la dernière est : {r3.lines.2}"),
    S('logs-refusal-then-correct-en', 'get_logs', 'en',
      "Read the log of imas:hdf5?path=/no/such/case; if that case is not "
      "open, open the west 54924 run 0 case and read its log.",
      [('get_logs', {'uri': BAD_URI}),
       open_call(),
       ('get_logs', {'uri': CASE_URI, 'tail': 3})],
      "The first case is not open; {r2.uri} has {r2.lines|len} log line(s) in its tail.",
      allow_invalid=True),

    # ------------------------------------------------------------ manage_note
    S('note-add-fr', 'manage_note', 'fr',
      "Note dans le journal personnel que ip culmine vers 44,5 s.",
      [('manage_note', {'action': 'add', 'scope': 'personal',
                        'text': 'ip peaks near 44.5 s.'})],
      "La note {r0.id} a été écrite dans le journal personnel."),
    S('note-add-en', 'manage_note', 'en',
      "Write a personal note saying the equilibrium load keeps 489 signals.",
      [('manage_note', {'action': 'add', 'scope': 'personal',
                        'text': 'equilibrium load keeps 489 signals.'})],
      "Note {r0.id} written to the personal journal."),
    S('note-list-fr', 'manage_note', 'fr',
      "Liste les notes du journal personnel.",
      [('manage_note', {'action': 'list', 'scope': 'personal'})],
      "Le journal personnel compte {r0.count} note(s)."),
    S('note-search-en', 'manage_note', 'en',
      "Search the journals for notes mentioning 'ip'.",
      [('manage_note', {'action': 'search', 'query': 'ip'})],
      "The search found {r0|len} note(s)."),
    S('note-read-fr', 'manage_note', 'fr',
      "Écris une note personnelle sur ip, puis relis-la.",
      [('manage_note', {'action': 'add', 'scope': 'personal',
                        'text': 'ip peaks near 44.5 s.'}),
       ('manage_note', {'action': 'read', 'scope': 'personal',
                        'note_id': '{r0.id}'})],
      "La note {r1.id} dit : {r1.text}"),
    S('note-edit-en', 'manage_note', 'en',
      "Write a personal note, then edit its text to say ip peaks at 44.5 s.",
      [('manage_note', {'action': 'add', 'scope': 'personal',
                        'text': 'draft note.'}),
       ('manage_note', {'action': 'edit', 'scope': 'personal',
                        'note_id': '{r0.id}', 'text': 'ip peaks at 44.5 s.'})],
      "Note {r1.id} now reads: {r1.text}"),
    S('note-delete-fr', 'manage_note', 'fr',
      "Écris une note personnelle de test, puis supprime-la.",
      [('manage_note', {'action': 'add', 'scope': 'personal',
                        'text': 'test note to delete.'}),
       ('manage_note', {'action': 'delete', 'scope': 'personal',
                        'note_id': '{r0.id}'})],
      "La note {r0.id} a été supprimée."),
    S('note-stats-en', 'manage_note', 'en',
      "Give the journal statistics.",
      [('manage_note', {'action': 'stats'})],
      "The personal journal holds {r0.personal.notes} note(s)."),

    # ------------------------------------------------------- manage_documents
    S('documents-list-fr', 'manage_documents', 'fr',
      "Liste les documents du corpus.",
      [('manage_documents', {'action': 'list'})],
      "Le corpus compte {r0|len} document(s)."),
    S('documents-stats-en', 'manage_documents', 'en',
      "Give the documents corpus statistics.",
      [('manage_documents', {'action': 'stats'})],
      "The documents index holds {r0.rows} rows."),
    S('documents-search-fr', 'manage_documents', 'fr',
      "Cherche 'equilibrium' dans le corpus de documents.",
      [('manage_documents', {'action': 'search', 'query': 'equilibrium'})],
      "La recherche trouve {r0|len} document(s)."),
    S('documents-read-refusal-then-correct-en', 'manage_documents', 'en',
      "Read the document 'nope.md'; if it is not in the corpus, give the "
      "documents statistics instead.",
      [('manage_documents', {'action': 'read', 'rel': 'nope.md'}),
       ('manage_documents', {'action': 'stats'})],
      "There is no 'nope.md' in the corpus; the index holds {r1.rows} rows.",
      allow_invalid=True),

    # ---------------------------------------------------------- manage_prompt
    S('prompt-save-fr', 'manage_prompt', 'fr',
      "Enregistre un prompt nommé 'probe-prompt' avec le texte 'Probe prompt body.'",
      [('manage_prompt', {'action': 'save', 'name': 'probe-prompt',
                          'text': 'Probe prompt body.'})],
      "Le prompt {r0.name} est enregistré dans {r0.path}."),
    S('prompt-list-en', 'manage_prompt', 'en',
      "List the saved prompts.",
      [('manage_prompt', {'action': 'list'})],
      "There are {r0.total} prompt(s)."),
    S('prompt-detail-fr', 'manage_prompt', 'fr',
      "Enregistre un prompt 'probe-prompt', puis affiche son détail.",
      [('manage_prompt', {'action': 'save', 'name': 'probe-prompt',
                          'text': 'Probe prompt body.'}),
       ('manage_prompt', {'action': 'detail', 'name': 'probe-prompt'})],
      "Le prompt {r1.name} contient : {r1.text}"),
    S('prompt-fill-en', 'manage_prompt', 'en',
      "Save a prompt with a shot hole, then fill it for shot 54924.",
      [('manage_prompt', {'action': 'save', 'name': 'probe-fill',
                          'text': 'Shot {{shot}} analysis.',
                          'variables': {'shot': {}}}),
       ('manage_prompt', {'action': 'fill', 'name': 'probe-fill',
                          'values': {'shot': '54924'}})],
      "Filled prompt: {r1.text}"),
    S('prompt-edit-fr', 'manage_prompt', 'fr',
      "Enregistre un prompt 'probe-prompt', puis modifie son texte.",
      [('manage_prompt', {'action': 'save', 'name': 'probe-prompt',
                          'text': 'First body.'}),
       ('manage_prompt', {'action': 'edit', 'name': 'probe-prompt',
                          'text': 'Edited body.'})],
      "Le prompt {r1.name} dit maintenant : {r1.text}"),
    S('prompt-delete-en', 'manage_prompt', 'en',
      "Save a prompt named 'probe-prompt' and delete it.",
      [('manage_prompt', {'action': 'save', 'name': 'probe-prompt',
                          'text': 'Body to delete.'}),
       ('manage_prompt', {'action': 'delete', 'name': 'probe-prompt'})],
      "The prompt 'probe-prompt' was deleted."),
    S('prompt-refusal-then-correct-fr', 'manage_prompt', 'fr',
      "Affiche le détail du prompt 'nope'; s'il n'existe pas, liste les prompts.",
      [('manage_prompt', {'action': 'detail', 'name': 'nope'}),
       ('manage_prompt', {'action': 'list'})],
      "Le prompt 'nope' n'existe pas ; il y a {r1.total} prompt(s).",
      allow_invalid=True),

    # ----------------------------------------------------------- inspect_cache
    S('cache-stats-fr', 'inspect_cache', 'fr',
      "Donne les statistiques du cache intermédiaire.",
      [('inspect_cache', {'action': 'stats'})],
      "Le cache contient {r0.entries} entrée(s), {r0.total_bytes} octets."),
    S('cache-list-en', 'inspect_cache', 'en',
      "List the entries of the intermediate cache.",
      [('inspect_cache', {'action': 'list'})],
      "The cache lists {r0|len} entry(ies)."),
    S('cache-info-refusal-then-correct-fr', 'inspect_cache', 'fr',
      "Inspecte la clé de cache 'nope'; si elle est inconnue, donne les statistiques du cache.",
      [('inspect_cache', {'action': 'info', 'key': 'nope'}),
       ('inspect_cache', {'action': 'stats'})],
      "La clé 'nope' est inconnue ; le cache contient {r1.entries} entrée(s).",
      allow_invalid=True),

    # ------------------------------------------------------------- job_status
    S('job-status-refusal-fr', 'job_status', 'fr',
      "Donne le statut du job 'nope'.",
      [('job_status', {'job_id': 'nope'})],
      "Aucun job 'nope' n'est connu du registre."),
    S('job-status-refusal-en', 'job_status', 'en',
      "What is the status of job 'job-42'?",
      [('job_status', {'job_id': 'job-42'})],
      "No job 'job-42' is known to the registry."),
]
