# Analyse du code — IMASViz

**Date :** 2026-11-28 — **Branche :** `feature/tensor-plot-core` — **HEAD :** `863425bf`
**Périmètre :** `imasviz/`, `mcp_server/`, `viz_cli/`, `viz_web/`, `viz_gateway/`, `tests/`, `scripts/` — lecture seule, aucun fichier modifié.

## 1. État d'ensemble

| Métrique | Valeur |
| --- | --- |
| Fichiers `.py` (sans `__pycache__`) | **396** |
| Lignes de code | **~53 800** |
| Fichiers de test | **194** (`tests/`, hors `support/`) |
| Doc Sphinx | 149 fichiers |
| CI / linter / packaging | **aucun** (pas de `.github/`, pas de `setup.py`/`pyproject`) |
| TODO/FIXME | 10 seulement |

L'architecture a mûri : lecture unifiée via l'axe-model (`QVizAxesSpec`, `QVizTensorDataAccess`), figures récentes (`QVizCurvePlot`, `QVizImagePlot`, `QVizTablePlot`, `QVizStackedPlot`, `QVizPreviewPlot`), plugins déclaratifs avec scope, 5 faces sur un seul noyau (`McpGuiCore`) — in-app, MCP (`mcp_server/`), CLI (`viz_cli/`), web (`viz_web/`), gateway (`viz_gateway/`). Les faces partagent les mêmes tables (`TOOLS` partagé entre `VizAgent/tools.py` et `mcp_server/tools.py`). Le ledger `LEGACY_REPLACEMENT.md` (T0–T45) est à jour : le widget legacy `QVizPlotWidget`, les `QVizTablePlotView`/`QVizStackedPlotView`/`QVizMultiPlotWindow` et `QVizViewLoadingStrategy` sont supprimés (T22, T7, T12).

**Vérifié à l'introspection, pas au credo** : `issues.md` (traceback `No module named 'imas.ids_data_type'`, chemin `/home/ITER/fleuryl/IMASViz/.../QVizTimeSliceSelection.py`, daté 2026-10-23) est un artefact **stale** — le fichier du working tree est déjà corrigé (ligne 37 : `from imasviz.VizDataAccess.QVizAccessLayerHLI import IDSDataType`). Et contrairement à ce qu'on pourrait penser, `imasviz/VizAgent/core_plots.py:474` qui fait `import imas.ids_defs as _id` **ne pose pas de problème** : introspecté sur `IMAS-Python/2.3.0-intel-2023b`, `imas.ids_defs` existe et porte `LINEAR_INTERP`/`PREVIOUS_INTERP`/`CLOSEST_INTERP` (l'idiom `eval/exec` était dans le module generated-HLI, pas dans l'HLI moderne).

## 2. Code mort vérifié (présent, jamais atteint hors worktrees)

**a) Plugins non enregistrés / non atteignables** — tous dans `imasviz/VizPlugins/`, tous exclus du registre de `VizPlugin.py` (commentés) et tous parlant le contrat abrogaté (`execute(vizAPI, pluginEntry)` + `getEntries`/`isEnabled`) :

| Fichier | État |
| --- | --- |
| `viz_tofu/viz_tofu_plugin.py` | Enregistré en commentaire ; importe `tofu` hors repo |
| `viz_example_plugin/viz_example_plugin.py` | En commentaire ; consommateur unique = `VizExamples/test_plugin.py` (aussi abrogé) |
| `viz_simple_plot_example/simplePlotPluginExample.py` | En commentaire ; **dossier sans `__init__.py`** — importable à peine |
| `viz_gkdb/` | **`__init__.py` vide**, aucune classe |
| `test_imas_viz_plugin.py` | Démo exécutable : `import imas_viz_plugins.equilibriumcharts` — package inexistant depuis longtemps |

**b) Modules jamais importés** :

- `imasviz/Viz_DataSelection_API.py` — classe morte, sans aucun consommateur
- `imasviz/VizDataSource/QVizToreSupraDataSource.py` — jamais instantié ; le seul lecteur de `ts_mapping_files/` (10 XML) + `TS_MAPPINGS_DIR` — tout ce dossier est du poids mort
- `imasviz/VizDataSource/QvizIMASPublicDataSource.py` — classe définie, jamais instanciée
- `imasviz/VizGUI/VizWidgets/QVizTableOfIDSs.py` — consommé uniquement par `tests/test_11_table_of_IDDs.py` (test unique, fonction unique)

**c) `viz_tofu` et `viz_example_plugin`** sont aussi les seuls fichiers de `VizPlugins/` à importer `tofu`/`imas_viz_plugins` — la frontière du registre n'est pas protégée.

## 3. Imports morts vérifiés par grep (fichiers, lignes)

| Fichier | Import mort |
| --- | --- |
| `VizDataSource/QVizIMASDataSource.py:17` | `QVizGlobalValues`, `QVizPreferences` |
| `VizDataSource/QVizToreSupraDataSource.py:13` | `Thread`, `RLock` (module mort, voir §2) |
| `VizPlugins/QVizPluginCatalog.py:40` | `import shiboken6` |
| `VizPlugins/viz_equi/equilibriumcharts.py:39-40` | `QDockWidget`, `QApplication`, `QTreeWidget`, `QTreeWidgetItem`, `QGridLayout` |
| `VizGUI/QtVIZ_GUI.py:13,18,20,349` | `partial`, `QTableView`, `Path`, `import imas` (ligne 349, dans `OpenDataSourceFromTab2` — jamais utilisé) |
| `VizGUI/VizGUICommands/VizMenusManagement/QVizMainMenuController.py:12,14` | `QApplication`, `GlobalIcons` (utilisés seulement dans un commentaire ligne 171) |
| `VizGUI/VizGUICommands/VizMenusManagement/QVizSignalHandling.py:11,15` | `re`, `QVizPreferences` |
| `VizGUI/VizGUICommands/VizOpenViews/QVizOpenShotView.py:10,13,23` | `os`, `QVizGlobalValues`, `QVizIMASDataSource` (in-function, jamais utilisé même dans la fonction) |
| `VizGUI/VizGUICommands/VizSession/QVizRestoreSession.py:50` | `CURVE` |
| `VizGUI/VizTreeView/QVizDataTreeView.py:12,20` | `numpy as np`, `QVizGlobalValues`, `getWindowSize` (seulement dans un commentaire ligne 958) |
| `VizGUI/VizTreeView/QVizDataTreeViewBuilder.py:12` | `Thread`, `Condition` |
| `VizGUI/VizWidgets/QVizIMASdbBrowserWidget.py:18-19` | `threading`, `Thread`, `Condition` |
| `VizUtils/QVizGlobalOperations.py:17` | `numpy as np` |
| `Viz_API.py:12` | `import sys` |
| `viz_gateway/run.py:29` | `import time` |
| `viz_web/run.py:35` | `import sys` |
| `viz_web/web_session.py:632` | `LLMClient` (import intra-fonction, non utilisé) |

⚠️ Aucun n'est silencieux à l'exécution (importés mais jamais référencés), mais c'est du bruit qui fausse les lectures des dépendances. Le scan AST a aussi flagué `VizUtils/__init__.py` — ce sont les **re-exports** volontaires (surface publique), à ignorer.

## 4. Points de vigilance

- **`Viz_API.py`** — 1 760 lignes, 94 méthodes : c'est le cœur de la session, structuré mais volumineux. Une découpe par cluster (comme `VizAgent/core_*.py`) serait un chantier à part.
- **`.qwen/` non git-ignoré** — `git status` affiche 68 worktrees (`.qwen/worktrees/`, **2,3 Go**) + 76 Mo de probes (`.qwen/tmp/probe_*.py`) à chaque fois. Ce sont des fichiers locaux du user (non touchés), mais `.gitignore` ne les exclut pas — chaque commit doit multiplier les `git add` explicites.
- **`QtVIZ_GUI.py:702`** — `sys.exit(app.exec())` au niveau module (le `QApplication` est construit au niveau module, ce qui force le `sys.argv` offscreen avant import — documenté, mais c'est un piège déjà connu).
- **`scripts/tool_schema_size.py:143`** — fait `exec(code, namespace)` sur du code compilé depuis l'AST de `VizAgent/tools.py`. Techniquement correct mais c'est un `exec` hors du repo de production — un outil de dev, pas un livrable.
- **`VizGUICommands/VizMenusManagement/QVizMainMenuController.py`** — garde-corps historique (`menuAddPublicDB`, `menuAddSpecificUserDB`) dont l'entrée est toujours câblée au pop-up de la start panel, mais peu de tests la protègent (test_50/test_75).
- **Suite de tests** — 194 fichiers, ~18 min, 2254 ids ; **pas de CI**. Aucun verdict qualité automatique. Les 5 fichiers racine `issues.md`, `Modelfile`, `prompt_gemini`, `Inkling-2-Mini-UD-Q4_K_XL.gguf`, `module av IMAS` sont des fichiers locaux du user (non touchés).

## 5. En résumé

- **Sain** : lecture unifiée, figures récentes, plugins déclaratifs, faces MCP/CLI/web/gateway sur un noyau unique, ledger T0–T45 à jour, zéro `eval/exec` exécutable, 10 TODOs.
- **Mort** : 4 plugins non enregistrés (dont un sans `__init__.py`) + 1 démo cassée, 4 modules jamais importés, `ts_mapping_files/` + `TS_MAPPINGS_DIR` (dead Tore-Supra), `Viz_DataSelection_API`, ~20 imports morts.
- **Point d'attention** : `Viz_API.py` (1 760 l./94 méth.), `.qwen/` non ignoré (2,3 Go de worktrees), zéro CI.

---

## 6. Chantiers ouverts

*Ajouté le 2026-12-05, après le relevé ci-dessus (HEAD alors `863425bf`). Cette
section porte les chantiers déclarés depuis ; elle n'est pas couverte par le
compte du §1.*

### 6.1 Un chargement `all` par-dessus un `first` ajoute la branche au lieu de la remplacer

**Statut :** closé — portée (a), 2026-12-05.

`manage_idss(action="load", slices="all")` sur une occurrence **déjà** sur
l'arbre par un chargement « first » ne remplace pas la branche : elle
l'ajoute. Le premier slice se retrouve donc sur l'arbre **deux fois**, et la
réponse récite un nombre de signaux qui ne correspond à aucun arbre que
l'application montrerait.

Mesuré sur le cas de référence (WEST 54924 run 0, `equilibrium` occurrence 0,
2026-12-05) :

| | après `'first'` | après `'all'` |
| --- | --- | --- |
| signaux | 3 368 | **168 160** |
| chemins distincts | 3 368 | **164 792** |
| slices | 1 | 49 |
| réponse | `{'loaded': [...], 'already': False, 'signals': 3368}` | `{'loaded': ['equilibrium', 0], 'already': False, 'signals': 168160}` |

Le slice 0 porte **6 726** nœuds (2 × 3 363) ; les doublons sont **3 368**.
Un chargement « all » **frais** donne 164 792 signaux / 49 slices / 3 363 par
slice / **aucun doublon** — le nombre que `test_46` épingle déjà. Le défaut est
donc dans le cumul, pas dans le slicer.

**La couture** est `imasviz/VizAgent/core_cases.py::load_ids` (ligne 106) : le
garde `IDSDataAlreadyFetched` (ligne 122) ne rend `already: True` que quand
`slices == FIRST`, donc « all » traverse volontairement le garde — mais
`QVizLoadOccurrence` **ajoute** à une branche déjà peuplée au lieu de la vider.

**Pourquoi le défaut n'était pas visible avant :** il était inatteignable.
Jusqu'au commit `97da5130`, `_SLICERS` envoyait le mot « all » vers
`VizTimeSlices.ALL_SLICE`, que le module ne tient pas — la garde 2 de
`tests/test_203_the_slicer_a_load_is_asked_for.py` — donc l'appel mourait sur
un `AttributeError` **avant** que `QVizLoadOccurrence` ne soit construit.
Corriger le vocabulaire a rendu le chemin atteignable ; le défaut de cumul,
lui, est resté.

**Pourquoi il n'est pas corrigé d'office :** `QVizDataTreeView` appelle
`QVizLoadOccurrence` de la même façon. Vider la branche avant d'élargir
change donc la sémantique du chargement **d'application** — ça peut lâcher une
sélection ou orpheliner les nœuds d'une figure déjà tracée. La séquence qui
atteint le défaut est celle que produit un utilisateur ou un modèle : le
chargement par défaut, puis « en fait prends tous les slices ».

**Trois portées possibles, à choisir :**

- **(a)** vider la branche avant d'élargir quand l'occurrence est déjà sur
  l'arbre — le comportement « remplace » ;
- **(b)** laisser le code tel quel et dire dans la réponse que les slices sont
  **cumulés**, plutôt que de réciter 168 160 ;
- **(c)** épingler le défaut par un test rouge nommé, sans toucher au code.

**Retenu : la portée (a), posée côté agent.** Le retrait de l'ancienne vue est
demandé par `load_ids` (`core_cases.py`), pas par `QVizLoadOccurrence` ni par
`showOccurrenceView` : deux vues d'une occurrence côte à côte sont la
fonctionnalité documentée *Add a new view*, et `test_46` épingle ce
comportement brut. Le chemin partagé — et donc cette fonctionnalité — n'est pas
touché ; seul le geste agent, qui demande **une** présentation de l'occurrence,
remplace. C'est aussi ce qui évitait l'écueil « orpheliner les nœuds d'une
figure déjà tracée » : les figures restent sur leur branche retirée, qui les
garde lisibles.

Le mécanisme est `QVizDataTreeView.retireOtherViewsOf(idsName, occurrence,
keepViewLabel)` : il retire toutes les vues de l'occurrence sauf celle que le
chargement pose ; chaque racine retirée va à `discardedViews` (lue par ce qui
en tient un nœud — un nœud que Qt a supprimé répond « Internal C++ object
already deleted »), ses signaux quittent `signalsList`, et la sélection est
re-pointée sur la vue qui reste par le même `dataKey` qu'une redessin. Le
retrait ne court que si le chargement a bien posé sa vue : la marche loggue ce
qu'elle a rencontré et revient sans lever, donc un chargement refusé laisse
l'occurrence exactement où elle était.

**Mesuré après le fix** (même cas, WEST 54924 run 0, `equilibrium` 0) : après
`'first'` puis `'all'`, la réponse donne **164 792** signaux (et non 168 160),
l'occurrence ne garde **qu'une** vue — la « all » —, la racine « first »
retirée demeure lisible dans `discardedViews`, et une quantité sélectionnée
depuis la branche retirée est re-pointée : toujours sélectionnée, plus le nœud
retiré. `tests/test_206_an_all_load_over_a_first_replaces_the_view.py` épingle
ces quatre choses par le geste agent ; mis à nu — les deux fichiers source
remis d'origine — il échoue sur `168160 != 164792`, pour la bonne raison. Le
voisinage reste vert par code de sortie : test_46 (brut), test_203, test_205
et test_100.

### 6.2 Le repli d'historique réécrit la tête de la conversation

**Statut :** closé — portée (a) implémentée, portée (c) mesurée (le préfixe
partagé tient sous contention), 2026-12-05.
**Mesuré le 2026-12-05** sur le point d'entrée de cette machine
(llama-server, `unsloth/Qwen4-35B-A3B-GGUF:UD-Q4_K_M`, `n_ctx` 1 048 576,
4 slots), requêtes de 8 tokens de génération pour que le temps mesuré soit du
traitement de prompt et non de la génération.

`_compactHistory` (`imasviz/VizAgent/agent.py:181`) renvoie
`[résumé] + tours gardés`. Le texte du résumé porte un **compte qui grandit à
chaque repli** (`'%s %d tour%s folded this session'`) et les trois gists les
plus récents de ce que le résumé remplace. Appelé **une fois par ask accepté**
(`agent.py:1027`, juste avant `askFinished`), il se déclenche donc à partir du
**7ᵉ ask accepté d'une session** (`MAX_HISTORY_TURNS = 6`) — puis réécrit la
tête à chaque ask suivant.

Le cache d'un serveur est indexé par **octets** du préfixe. Le résumé est le
premier message d'historique : son texte change, donc tout ce qui le suit est
une queue fraîche. Mesuré, histoire calibrée sur `MAX_HISTORY_CHARS` (64 Ko,
soit 65 690 car. en 390 tours demandés, **27 201 tokens**) :

| envoi | mur | prompt_tok |
| --- | --- | --- |
| replié au compte 1, à froid | 7,40 s | 27 201 |
| la même, renvoi — le slot la garde | **0,19 s** | 27 201 |
| replié au **compte 2** — seul le texte du résumé change | 4,97 s | 27 201 |
| le replié au compte 2, renvoi | **0,19 s** | 27 201 |

**Un repli coûte 4,78 s** : le retraitement intégral des 27 201 tokens, à
5 691 tok/s. Et il se représente à chaque ask tant que la session dépasse six
asks.

**L'échelle est démesurée :** le repli borne l'historique à 64 Ko ≈ 27 201
tokens, soit **2,6 %** des 1 048 576 tokens de fenêtre que le point d'entrée
annonçe. Le garde est écrit pour un modèle bien plus petit que celui qui sert
cette machine.

**Ce que le coût rend intrinsic — à savoir avant de choisir une portée :** le
défaut n'est pas « le résumé est mal écrit ». Tant qu'on réécrit *quoi que ce
soit* en tête d'historique, la queue qui suit est fraîche. Écrire le résumé en
append-only ne rattrape presque rien : insérer un second résumé décale les tours
gardés, et le préfixe commun s'arrête à la fin du premier. Les portées
honnêtes sont donc :

- **(a)** élargir `MAX_HISTORY_TURNS` / `MAX_HISTORY_CHARS` vers la fenêtre
  réelle, pour que le repli ne se déclenche plus dans la vie utile d'une
  session — **à précéder d'une mesure du temps de génération** sur une histoire
  plus large : plus de contexte coûte en attention, et 27 201 tokens à 0,19 s
  ne dit pas ce que 200 000 dira ;
- **(b)** laisser le code tel quel, et dire dans la documentation que le 7ᵉ ask
  d'une session coûte ~5 s de plus que le suivant ;
- **(c)** mesurer d'abord la contention : le cache est **par slot**, et sous
  `viz_gateway` (une session par utilisateur, 4 slots ici) la mise en cache du
  préfixe peut ne pas tenir du tout — auquel cas le préfixe de 10 187 tokens
  des outils se paie à chaque ask, et le repli n'est plus le poste principal.

**Retenu : la portée (a), mesurée d'abord comme elle l'exige.** La mesure que
(a) demandait — le temps de génération sur une histoire plus large, parce que
27 201 tokens à 0,19 s ne dit pas ce que 200 000 dira — a été prise sur le
même point d'entrée (llama-server, `cache_prompt=false` pour que le temps mesuré
soit du préfill à froid et non un renvoi, 32 tokens de génération) :

| contexte visé | prompt_n | prompt tok/s | génération tok/s |
| --- | --- | --- | --- |
| 27 000 | 26 965 | 4 994 | 44,8 |
| 100 000 | 99 590 | 5 454 | 52,2 |
| 200 000 | 198 990 | 4 684 | 51,3 |
| 400 000 | 397 790 | 4 192 | **32,4** |

La génération tient **~45–52 tok/s jusqu'à ~200 000 tokens** de contexte, puis
tombe à ~32 tok/s à 400 000 ; le préfill à froid reste ~4 200–5 450 tok/s —
donc un repli à 200 000 coûterait ~40 s de retraitement, à 400 000 ~95 s. Un
repli est un préfill à froid (il réécrit la tête, la queue est fraîche) : c'est
lui qu'il faut ne pas déclencher, et la région bonne va jusqu'à ~200 000
tokens.

**Les valeurs retenues — choisies avec l'user : `MAX_HISTORY_TURNS = 128`,
`MAX_HISTORY_CHARS = 256 * 1024`** (`imasviz/VizAgent/agent.py`, commentaire de
la garde à l'appui). 256 KiB ≈ 108 000 tokens au ratio mesuré ci-dessus
(2,4 caractères/token) — la moitié de la région bonne, avec de la marge — et
128 tours couvrent la vie utile d'une session sans qu'aucun repli ne se
déclenche. **Les deux constantes montent ensemble** : le compte de tours est le
*déclencheur* du repli, le budget d'octets ne s'applique *que* quand le repli a
lieu — élargir l'un sans l'autre ne borne rien dans l'autre régime.

**Ce que la portée (a) ne règle pas**, pour être honnête : un repli qui se
déclenche quand même — session au-delà de 128 asks, ou trafic d'outils assez
lourd pour dépasser 256 KiB — coûte toujours son préfill à froid ; et la
portée (c), la contention du cache **par slot** sous `viz_gateway`, n'est pas
mesurée ici et reste ouverte.

**Épinglé** par `tests/test_207_a_long_session_no_longer_folds.py` : 100 tours
— seize fois l'ancienne fenêtre — reviennent tels quels, et les deux constantes
stand aux valeurs mesurées (les ramener est une décision, pas une dérive). Le
test mord : contre la garde d'origine il échoue des deux chefs — l'histoire de
100 tours replie dès son 7ᵉ tour, et `assert 6 == 128`. Le voisinage reste vert
par code de sortie : `test_185` épingle le mécanisme de repli **symboliquement**
(`_history(MAX_HISTORY_TURNS + 3)`…), il suit donc les nouvelles valeurs sans
modification — son test lourd (128 tours à 20 Ko, le budget d'octets qui mord)
coûte 0,22 s —, **18 passed, exit 0** pour les deux fichiers.

**§6.2(c) — la contention, mesurée le même jour (« mesurer d'abord »).** La
portée (c) craignait que, sous `viz_gateway` (une session par utilisateur,
4 slots), « le préfixe de 10 187 tokens des outils se paie à chaque ask ».
Mesure sur le **chemin réel de l'agent** — `/v1/chat/completions`, sans
`cache_prompt` ; la réponse OpenAI expose `usage.prompt_tokens_details.cached_tokens`
(et un champ `timings`), donc la cache est lisible sans passer par `/completion`.
Préfixe partagé **P ≈ 9 203 tokens** (le system + les outils sont identiques
d'une session à l'autre ; ici P est une prose de même ordre — le comportement ne
dépend pas de la taille), historique par session **H ≈ 1 546 tokens** (distinct),
`prompt = 10 749`. K sessions entrelacées, K ∈ {1, 2, 4, 8}, en rounds — le
round 1 d'un contexte neuf est à froid, c'est le premier ask, pas la contention :

| scénario (état établi, rounds 2+) | cached par ask | mur |
| --- | --- | --- |
| seul (K=1), renvoi | **10 745** — contexte entier | 0,08 s |
| K=2 ou 4 **concurrentes** (≤ 4 slots) | **10 745** — entier | 0,28–0,67 s |
| K=8 **concurrentes** (> 4 slots) | mixte 10 745 **ou** 9 203 | 1,07 s **ou** ~3 s |
| K≥2 round-robin **séquentiel** | **9 203** — préfixe seul | ~0,4–0,6 s |

**La crainte est déjouée : le préfixe outil partagé n'est jamais repeint.** Dans
tout état établi de contention, `cached ≥ 9 203 = |P|` — le serveur réemploie le
préfixe **commun** d'une séquence à l'autre, pas seulement la même séquence. Le
préfixe de ~10 000 tokens que (c) craignait de payer à chaque ask est relu du
cache, contention ou non.

**Ce que la contention coûte, à la place — l'historique propre à chaque
session :** tant que les sessions actives tiennent dans les 4 slots (K ≤ 4
**concurrentes**), chacune garde son slot et son contexte entier est relu
(0,08–0,67 s — aucun surcoût par ask) ; au-delà (K=8), les sessions se disputent
les slots et environ la moitié retombent à « préfixe seul », **re-peignant leur
historique** à chaque ask (~3 s pour 1 546 tokens ici — ça scale avec la taille
d'historique). Le round-robin **séquentiel** (une seule lignée de slot) fait
basculer tout le monde à « préfixe seul », mais c'est l'artefact de la
sérialisation, pas le cas de la gateway où des utilisateurs concurrentes
obtiennent des slots séparés.

**Verdict : aucune modification de code.** Le poste que (c) craignait n'existe
pas. La contention est **bornée par le nombre de slots** — jusqu'à 4 utilisateurs
concurrents, contexte entier relu ; au-delà, c'est l'historique qui se re-peint,
un matter de dimensionnement serveur (`--parallel`), pas d'IMASViz. Et le budget
de 256 KiB de §6.2(a) borne déjà ce re-peint : sans lui, l'historique eût grandi
sans borne sous contention. *À trancher séparément, si un jour ça compte :*
monter `--parallel` au-dessus du pic d'utilisateurs concurrents de la gateway, ou
resserrer le budget d'octets sous contention — ce ne sont pas des chantiers
ouverts, (c) demandait de mesurer, et la mesure dit que le préfixe tient.

### 6.3 Le payload fixe des outils — clos, il n'y a rien à retirer

**Statut :** clos par la mesure, 2026-12-05. Aucune modification de code.

Le chantier partait d'un chiffre : `scripts/tool_schema_size.py` compte
**36 565 car.** de schémas à chaque tour (~9 141 tokens) plus 4 697 car.
d'instructions, dont 10 517 car. de descriptions — et 6 785 car. de blocs de
paramètres recopiés. L'idée était de resserrer les descriptions.

**La duplication est nulle, et l'instrument a été validé avant de croire le
zéro.** Recherche de duplication à deux granularités : phrase à phrase (**0**
caractère dans un outil, **0** entre outils) puis 6-grammes (**0** sur les trois
axes — notes vs description d'un même outil, description vs description,
description vs `SYSTEM_INSTRUCTIONS`). L'instrument produit bien des grammes
(27 à 41 par description), une phrase face à elle-même matche 8/8, deux
reformulations réelles d'une même phrase partagent 5 grammes — et **le couple de
voisins le plus proche des 25 descriptions partage 0 gramme**. Les 6 785 car.
recopiés sont des blocs de paramètres, de la plomberie que `$ref` enlèverait et
que la mesure antérieure avait déjà trouvée non supportée.

**Et le payload ne coûte presque rien, parce qu'il est statique.**
`agent.py:641-643` pose le message système et `TOOLS` en tête, constantes de
module, jamais mêlées à l'état de session : le préfixe est octet-stable. Mesuré
sur le point d'entrée de cette machine, payload construit comme
`llm_client.LLMClient.chat` le construit (`max_tokens` coupé à 8) :

| envoi | mur | prompt_tok | corps |
| --- | --- | --- | --- |
| préfixe complet, à froid | **4,68 s** | 11 454 | 43 183 o |
| même préfixe, renvoi | **0,15 s** | 11 454 | 43 183 o |
| 3ᵉ envoi | 0,31 s | 11 455 | 43 184 o |
| **sans les outils** | 0,55 s | **1 267** | 5 028 o |

Le préfixe est mis en cache — **15 à 31×** plus rapide au renvoi — et les 25
outils pèsent **10 187 tokens sur 11 454, soit 89 % du prompt**. Retrancher les
descriptions n'achetait donc au mieux que ~0,2 s par tour et 4,68 s une fois par
session : pas un levier de réactivité.

**Ce que la même série de mesures a mis à la place** — le coût par tour est la
**queue ajoutée**, pas le préfixe. Queue fraîche posée sur un préfixe déjà chaud
(une conversation de 8 341 tokens en cache) :

| queue | mur au-dessus du plancher | tokens ajoutés |
| --- | --- | --- |
| aucune (le plancher d'un tour) | — (0,13 s) | — |
| une question | +0,12 s | +10 |
| un résultat d'outil de 16 Ko | **+1,85 s** | **+7 078** |

Soit 3 826 tok/s. C'est `_CONTEXT_RESULT_CHARS` (16 Ko, chantier R1) qui fixe ce
plafond : avant R1, `search_nodes` à son `limit=200` posait 60 126 car. dans le
tour suivant. R1 était donc un gain réel ; **sa borne est maintenant le poste
dominant du coût par tour.**

### 6.4 « Nommer le mot que l'appel a oublié » — clos, le refus le nomme déjà

**Statut :** clos par la mesure, 2026-12-05. Aucune modification de code.

Le chantier partait d'un recensement — « 6 mots sur 46 appels » — disant que le
modèle produit des appels incomplets parce qu'on ne lui dit pas quel mot
fournir, et proposant de le mettre dans les descriptions des outils. Deux
obstacles indépendants, et le second est le décisif.

**Le refus nomme déjà l'action et le mot, dans les deux familles.** Mesuré le
2026-12-05 sur `tools.py` (aucune pile de modules nécessaire : le module
n'importe que son voisin `tools_tables.py`).

*Mot manquant* — `missingParameterRefusal` (`tools.py:1876`) porte les trois
éléments : l'appel tel que le modèle peut le taper, le mot qui manque, et la
spelling complète à répondre.

```
describe_ids   -> inspect_tree(action="ids") needs ids_name, and the call
                   left it out: answer with inspect_tree(action="ids", uri,
                   ids_name).
list_quantities-> inspect_tree(action="quantities") needs ids_name, …
load_ids       -> manage_idss(action="load") needs ids_name, …
list_plugins   -> plugin(action="list") needs ids_name, …
```

Les quatre gestes qui portent `ids_name` répondent tous ainsi ; aucun ne dit
« a required parameter is missing ».

*Un mot qui appartient à une autre action du même groupe* — le refus va plus
loin encore : `unknownParameterRefusal` (`tools.py:1659`) nomme ce que l'appel
prend **et** quelles actions tiennent le mot égaré.

```
"ids_name" is not a parameter of the inspect_tree(action="node") call: it
takes path, uri. … "ids_name" is a parameter of inspect_tree(action="search"),
inspect_tree(action="ids"), inspect_tree(action="quantities"): ask one of
those if that is the gesture you mean.
```

Il n'y a donc pas de trou à combler côté texte. Et c'est exactement le travail
que **T7-bis a fait dans l'autre sens** : elle a *retiré* de ce genre de prose
des descriptions (`OWN_WORD_CAP = 25`, `SHARED_WORD_CAP = 15`). Remettre le mot
dans chaque description de la famille défait une passe mesurée pour invoquer un
refus qui dit déjà son motif.

**Le recensement 6/46 n'est pas reproductible.** Aucun corpus de refus sur
disque, et la transcript tronque le texte au niveau de la source. Sans savoir
sur quels 46 appels le chiffre porte, on ne peut pas savoir quels 6 mots il
compte — donc pas de changement de texte adossé à une mesure. C'est ce qui a
fermé le chantier, pas le coût.

**Le coût, mesuré quand même, ne serait pas l'obstacle.** `ids_name` est porté
par **3 offres sur 25** (`inspect_tree`, `manage_idss`, `plugin`), à 128 car.
chacune soit **384 car./tour** — contre 16 offres pour `uri`. Sa note vient de
`SHARED_NOTES`, une seule phrase de 12 mots sur un cap de 15 :
`'the IDS the ask is about, by its root name (equilibrium, magnetics)'`. La
place est déjà prise par la bonne phrase.

**La portée honnête, si le sujet revient :** d'abord rendre le recensement
reproductible — épingler dans un test les appels mal formés qu'un modèle
produit réellement (depuis les transcripts du gateway), puis mesurer *sur ce
corpus* quels mots manquent. Un chiffre sans corpus n'est pas exploitable. Et
avant, réparer `test_176`, qui est rouge sur les caps de notes que ce chantier
voudrait consommer : les paramètres de corrélation dépassent le cap de 25 mots.

### 6.6 « Le recensement des refus » — clos, le corpus existe et est épinglé

**Statut :** clos, 2026-12-05. Trois fichiers de test ajoutés —
`tests/support/refusalCensus.py` (le classifieur),
`tests/fixtures/refusal_census_2026_11.json` (le corpus épinglé) et
`tests/test_208_refusal_census.py` (le recensement et ses boutes) — et **aucun
changement runtime**. C'est la suite directe de la « portée honnête » que §6.4
nommait : rendre le recensement reproductible avant tout changement de texte.

**Le corpus existe — la prémisse de §6.4 était fausse.** §6.4 avait clos sur
« aucun corpus de refus sur disque ». Il y en a un : les **262 sessions viz_web
de novembre 2026** (`~/.imasviz/web/shots/NNN_<date>/`), chacune avec son
`transcript.txt` portant tous les refus que la boucle a émis — les refus de
geste (`← geste: REFUSAL — raison`, le membre auquel l'appel s'est résolu) et
les refus de boucle ou de garde (`REFUSAL: raison`, sans geste). §6.6 les parse,
les classe, les sanitise — l'URI du cas et les chemins AFS, y compris la forme
malformée sans le slash initial que le modèle réécrit, deviennent `<uri>` ; les
chemins IMAS, les clés de figure, les noms d'axes et de paramètres, qui sont le
vocabulaire même du recensement, restent — et les épingle dans
`tests/fixtures/refusal_census_2026_11.json`. Le classifieur est du pur Python
(regex et collections, ni imasviz ni Qt), et `test_208` refuse qu'un refus du
corpus tombe en `other` : chaque forme que le modèle a réellement produite en
novembre 2026 est nommée. La condition que §6.4 posait (« réparer `test_176` »)
est déjà satisfaite — `3232551d` l'a réparée.

**Le recensement, mesuré sur les 262 sessions** — 98 refus : 64 de geste, 34 de
garde. Par geste :

| geste | refus |
| --- | --- |
| `plot_one` | **35** |
| *(garde/loop)* | 34 |
| `open_case` | 8 |
| `focus_window` | 8 |
| `list_quantities` | 4 |
| `show_window` | 4 |
| `describe_node` | 2 |
| `load_ids` | 2 |
| `plot_slice` | 1 |

Par catégorie :

| catégorie | refus |
| --- | --- |
| `unfounded-list` | **33** |
| `no-slider-for-index` | 11 |
| `wrong-figure-key` | 11 |
| `not-a-leaf` | 10 |
| `case-not-found` | 8 |
| `indices-misuse` | 6 |
| `contradictory-parameters` | 6 |
| `no-tree` | 4 |
| `not-open` | 3 |
| `wrong-axis` | 3 |
| `max-tokens`, `invented-parameter`, `nothing-to-plot` | 1 chacun |

**La table croisée geste × catégorie dit plus que les deux totaux.**

* **`plot_one` porte 35 refus sur 64 (55 % des refus de geste)**, et toutes les
  catégories où il tombe sont des erreurs d'adressage : `no-slider-for-index`
  11 (la figure n'a pas de curseur pour l'index demandé), `not-a-leaf` 7 (un
  chemin inventé), `indices-misuse` 6 (un membre de famille mis dans `indices`
  au lieu de son chemin), `contradictory-parameters` 6 (`along_time`/`along`/
  `indices` demandés avec `time`), `wrong-axis` 3, plus `invented-parameter` 1
  et `nothing-to-plot` 1.
* **Les 34 refus de garde sont presque tous `unfounded-list` (33)** : le modèle
  récitait une liste de noms sans avoir appelé d'outil. Le garde fait son
  travail — il attrape la fabrication — mais c'est la plus grande catégorie du
  recensement.
* **`open_case` : 8 refus, tous `case-not-found`**, et la forme récurrente est
  l'URI mal formée, le slash initial manquant.
* **`wrong-figure-key` : 11** (7 `focus_window` + 4 `show_window`) ;
  **`not-a-leaf` : 10** (7 `plot_one` + 2 `describe_node` + 1 `plot_slice`).

**La lecture d'ensemble.** Le mécanisme de refus fonctionne (§6.4 a clos le
texte) : il attrape chaque erreur et la nomme. Le recensement ne dit pas qu'il
faut changer le texte — il dit **où** le modèle se trompe. Et les deux plus
grands amas pointent vers la même cause : `plot_one` (55 % des refus de geste,
des erreurs d'adressage) et `unfounded-list` (97 % des gardes, des listes
récitées de mémoire). Le modèle se trompe quand il adresse **de mémoire** au
lieu que depuis une liste ancrée. C'est ce que visera le prochain chantier —
pas un mot de plus dans une description, mais une liste ancrée de plus rendue au
modèle. Le recensement est la mesure, pas la réparation : il rend reproductible
ce que §6.4 appelait « un chiffre sans corpus n'est pas exploitable », et le
corpus est maintenant épinglé, donc mesurable hors du home d'un utilisateur et
hors du réseau.

**Candidats de la même passe.** La passe d'analyse de décembre 2026 — après la
clôture de §6.4 — a nommé trois candidats, §6.5, §6.6 et §6.7. §6.6 est la
section ci-dessus ; §6.5 est clos depuis le 2026-12-06 (bullet ci-dessous) ;
§6.7 est clos depuis le 2026-12-06 (section ci-dessous).

* **§6.5 — `open_case` devrait rendre la liste ancrée. CLOSÉ (2026-12-06).**
  `open_case` répondait `ids: sorted(view.IDSRoots)`, les racines *déclarées*
  (vides comprises), alors que `list_case_idss` (action `filled`) donne la
  liste ancrée via `QVizCaseOccurrences` : un tracé simple coûtait donc deux
  aller-retours avant le chargement, et la liste déclarée était précisément
  celle autour de laquelle le modèle invente — le candidat que ce recensement
  vise le plus directement (`unfounded-list` 33, plus les erreurs d'adressage
  de `plot_one`). **Fait** : `open_case` répond maintenant la liste ancrée —
  les IDS que le cas tient, lus via le même `QVizCaseOccurrences`
  (→ `DBEntry.list_all_occurrences`), les racines déclarées vides étant
  laissées dehors. Le champ `ids` gardait sa forme (liste de noms) : drop-in,
  aucun schéma ni prose à changer, la déclaration restant `list_idss`.
  **Vérifié** : `test_100` ancre que `ids` est la liste ancrée *et*
  strictement plus courte que la déclaration ; `test_101` over-the-wire et les
  gardes `test_174`–`178` passent.
* **§6.7 — audit de latence des outils. CLOSÉ (2026-12-06).** Section
  ci-dessous : la sonde a mesuré les dix gestes d'un tour sur le cas de
  référence, dans les deux monnaies (mur et queue), et `test_209` épingle
  l'instantané.

### 6.7 Le coût des outils — mesuré, aucune modification de code

**Statut :** clos par la mesure, 2026-12-06. Aucune modification de code.

**Méthode.** La sonde `tests/support/toolLatency.py` enchaîne les dix gestes
d'un tour sur le cas de référence ouvert une fois (WEST 54924 run 0, dd
3.35.0) et mesure, pour chacun, les deux monnaies qu'un outil lent dépense :
le **mur** de l'appel côté session, et les **octets** de sa réponse (JSON) —
ce qui atterrit dans le tour suivant. Les taux de conversion sont ceux de
§6.3 : 16 Ki → 7 078 tokens → +1,85 s sur préfixe chaud (≈ 2,3 octets/token,
≈ 3 826 tok/s). L'instantané est épinglé (`tests/fixtures/tool_latency_2026_12.json`,
pris le 2026-12-06, pile notée) et `test_209` l'épingle : les octets sont
déterministes pour le cas épinglé, les murs sont épinglés par ordre et marge,
pas par valeur.

| geste | mur | octets | queue pour le modèle |
| --- | --- | --- | --- |
| `open_case` | 2,7 s | 555 | ~0,06 s |
| `list_case_idss` | 0,003 s | 1 236 | ~0,14 s |
| `list_idss` | 0,003 s | 3 171 | ~0,36 s |
| `load_ids_first` | 0,6 s | 65 | — |
| `search_nodes` | 0,007 s | 67 770 | plafonné à 16 Ki ≈ +1,85 s |
| `list_quantities` | 0,05 s | 11 207 | ~1,27 s |
| `describe_node` | 0,003 s | 235 | — |
| `describe_ids` | 0,003 s | 214 | — |
| `plot_one` | 2,6 s | 123 | — |
| `load_ids_all` | 22,5 s | 67 | — |

La colonne « queue » est `min(octets, 16 Ki)` convertie aux taux de §6.3 : la
boucle (`agent.py:_boundedList`) n'ajoute au tour suivant que 16 Ki − 512
caractères d'enveloppe, au-delà elle répond la tête et une note de coupe.

**Note du 2026-12-15 (changement de code après l'audit).** La réponse de
`list_quantities` porte depuis cette date un champ `element_count` par
groupe — le compteur que l'ask « combien de sondes, canaux ou boucles »
attend, ajouté par le correctif de comptage de 2026-12-15 (test_238). Les
octets de cette ligne ont été re-mesurés (11 127 → 11 207, la réponse
déterministe du cas épinglé avec un champ par groupe de plus) ; le reste
de l'instantané date toujours du 2026-12-06.

**Ce que la mesure montre.**

* **Le mur se concentre sur `load_ids_all`** : 22,5 s — plus de huit fois le
  geste suivant (`open_case` 2,7 s, `plot_one` 2,6 s) ; tout le reste est sous
  0,6 s. Le tour qui charge « all » paie le walk des 164 792 signaux (la
  construction d'arbre seule vaut 17,4 s dans le log de la sonde) — le même
  walk que `test_46` épingle à 26 s.
* **La queue se concentre sur deux producteurs** : `search_nodes` produit
  67,8 Ko bruts — sa limite par défaut de 200 correspondances est atteinte, et
  le plafond de 16 Ki de la boucle lie (le modèle lit la tête plus la note de
  coupe qui lui dit de resserrer la question) ; `list_quantities` produit
  11,2 Ko, sous le plafond, ajouté entier (~1,3 s par tour). Tout le reste est
  à 3,2 Ko ou moins — sous 0,4 s.
* **Le plafond de R1 fait son travail et c'est lui qui lie pour la recherche** :
  la production brute vaut quatre fois le plafond ; le modèle ne voit de toute
  façon jamais les 200 correspondances. Une limite par défaut plus basse ne
  changerait rien à ce que le modèle voit — la tête et la note sont les mêmes.
* **L'écart de §6.5 se lit dans la queue** : la liste déclarée pèse 3 171 o
  contre 1 236 o pour l'ancrée — 2,6× moins cher, et c'est maintenant l'ancrée
  que `open_case` rend.

**Leviers désignés, non engagés.** (i) Le mur de `load_ids_all` — le seul geste
qui coûte plus de 2 s côté session ; candidats : chargement asynchrone, ou un
walk plus étroit. (ii) La queue de `list_quantities` — 11 Ko par appel ;
candidat : un résumé par groupe, les chemins à la demande. (iii) Rien à faire
sur le préfixe (§6.3) ni sur les refus (§6.5/§6.6 — c'est de l'ancrage, clos).
Chaque levier est un chantier à part ; l'audit n'engage aucun.

### 6.8 Le mur du load « all », mesuré — aucune modification de code

**Statut :** clos par la mesure, 2026-12-06. Aucune modification de code.
Levant désigné par §6.7, ouvert sur feu vert explicite.

**Méthode.** La sonde `tests/support/loadAllProfiler.py` passe le geste
`load_ids_all` — offert `manage_idss(action="load", slices="all")` — du cas de
référence trois façons :
un run **brut** (le mur, rien instrumenté) ; le même geste sur une vue fraîche
sous `cProfile` (le walk court sur le thread appelant — `asynch=False` atteint
`QVizIDSViewParser.run()` directement ; le mur de ce run porte la surcharge du
profileur, **les parts sont le livrable**) ; puis les **comptes** de ce que
l'arbre tient après chargement — nœuds par groupe, remplis contre vides, et le
recoupement du backend lui-même via `DBEntry.list_filled_paths`. L'instantané
est épinglé (`tests/fixtures/load_all_profile_2026_12.json`, pris le
2026-12-06) et `test_210` l'épingle : les comptes sont déterministes pour le
cas épinglé et épinglés exactement ; les murs et les parts sont épinglés par
ordre, ratio et marge, pas par valeur.

**Ce que la mesure montre** (run brut : **22,5 s** pour **164 792** signaux —
les 22,5 s de §6.7 et les 26 s de `test_46` confirmés ; run profilé : 51,9 s,
parts en %) :

* **La construction d'arbre possède le walk.** `updateView` — la passe qui
  pose l'ombre sur la vue Qt — vaut **86 %** du temps profilé en cumulé ; le
  passage de lecture IMAS (`loadIDS` → `walkIDS` → `buildLeaf`) en vaut 14. Le
  mur n'est pas la lecture du cas, c'est ce qu'IMASViz fait de ce qu'il a lu.
* **Dedans, la machinerie Python/Qt par nœud.** Premier temps propre :
  `buildNamedDataElement` (11 %, 350 450 appels), puis `QVizTreeNode.__init__`
  (8 %, 895 074 appels), `createAttributes` (4 %), `is0D`/`is1D`/`isIDSRoot`
  (~9 % ensemble). `getDataType` est appelé **24,7 millions de fois** pour un
  seul chargement ; `dict.get` 37,2 millions ; le `get` d'ElementTree 22,6
  millions.
* **La lecture qui règle la couleur de la feuille est le premier coût cumulé
  dedans.** `updateStyle` : **40 %** du temps profilé en cumulé — son temps
  propre n'est que 5 %, le temps est dans ses appelées (`resolveIDSPath`,
  `read_data` d'IMAS, `get_child`).
* **Et l'arbre est surtout vide.** Sur 164 792 nœuds construits : **23 549
  remplis (14 %), 141 243 vides (86 %)**. Le groupe `constraints` seul vaut
  **133 770 nœuds — 81 % de l'arbre** — pour 18 669 remplis ;
  `coordinate_system` vaut 3 969 nœuds pour **0** rempli. Le backend, lui,
  répond **133 chemins de structure remplis** en 0,031 s
  (`list_filled_paths`) — un chemin pour une famille d'éléments de slices, un
  compte différent de celui des nœuds.

**Leviers désignés, non engagés.** La mesure désigne trois candidats, chacun
un chantier à part : (i) ne pas construire — ou différer — les nœuds vides dans
le walk « all » : le plus gros levier sur le papier (86 % des nœuds), mais il
change ce que l'arbre affiche (les feuilles vides sont aujourd'hui affichées
grisées) — à peser avec l'utilisateur avant tout ; (ii) la machinerie par nœud
(`getDataType` à 24,7 M d'appels, `updateStyle` à 40 % du cumulé) ; (iii) le
chargement asynchrone du geste (le mur reste, la session ne bloque plus —
l'option (b) de §6.7, non touchée). Aucune n'est engagée : l'audit désigne, le
chantier décide.

### 6.9 Les nœuds vides — mesuré, puis élagage implémenté

**Statut :** clos — mesure 2026-12-06, implémentation 2026-12-06 (portée
tranchée par l'utilisateur : « Tous les chargements »). Levant (i) de §6.8
(« ne pas construire les nœuds vides »), ouvert sur feu vert explicite : la
mesure d'abord (ci-dessous), puis l'implémentation — élagage par défaut,
ossature en préférence utilisateur — sur cette mesure.

**La question que §6.8 laissait ouverte.** §6.8 a mesuré que `load_ids_all`
construit **164 792** nœuds dont **141 243 vides (86 %)**, et que le backend
répond **133 chemins de structure remplis** en 0,031 s (`list_filled_paths`).
Mais cet oracle répond à la granularité **famille** — un chemin nomme une
famille d'éléments de slices, tableaux de structures écrits sans indice —
tandis que l'arbre est construit **feuille par feuille, élément par élément**.
L'élagage à la source sur l'ensemble rempli ne retire donc pas les 141 243
nœuds vides : il retire les familles *vides* et garde les familles remplies
entières, éléments vides compris. La question : combien du vide
l'élagage granularité-famille retire-t-il vraiment, et perd-il des données
remplies ?

**Méthode.** La sonde `tests/support/emptyNodesProfiler.py` simule cet
élagage sur le cas de référence : pour chaque feuille de `signalsList`, elle
calcule la clé famille avec la normalisation propre de l'arbre
(`QVizDataTreeViewBuilder._tensorKeyOf`, celle que le filtre « tensors » livré
utilise), et recoupe le drapeau rempli de l'arbre lui-même
(`hasAvailableData`, réglé par la lecture) contre l'ensemble rempli du backend
(`list_filled_paths`). L'instantané est épinglé
(`tests/fixtures/empty_nodes_profile_2026_12.json`, pris le 2026-12-06) et
`test_211` l'épingle : les comptes sont déterministes pour le cas épinglé et
épinglés exactement ; le mur est épinglé par ordre et marge. La suite ne
re-joue pas la sonde.

**Ce que la mesure montre** (run brut : **22,6 s** pour **164 792** nœuds — les
22,5 s de §6.8 confirmés) :

* **L'oracle est propre.** Sur 164 792 feuilles, **zéro** est remplie dans
  l'arbre alors que sa famille n'est pas nommée par le backend
  (`filled_family_empty = 0`) : élaguer sur `list_filled_paths` ne perd
  **aucune** donnée remplie. C'est le fait qui rend le levier sûr.
* **Le gain est réel et proche du plafond papier.** **23 817** nœuds survivent
  à l'élagage granularité-famille (**14,45 %**), **140 975** sont élagués
  (**85,5 %**) — proche des 86 % que valent les nœuds vides, car sur les
  141 243 vides, seulement **268** (0,19 %) sont sous une famille *remplie* :
  la part que la granularité famille ne rattrape pas sans lire chaque élément.
* **Où ça paie.** `constraints` — 81 % de l'arbre — passe de **133 770** nœuds
  à **18 669** survivants ; `coordinate_system` (3 969 nœuds, 0 rempli) et
  `boundary_secondary_separatrix` (784, 0 rempli) passent à **0**.
* **Le mur projeté** (projection, pas mesure) : la passe de lecture reste fixe
  (un chargement élagué walk quand même le dictionnaire) et la passe de
  construction scale avec la part survivante — **5,97 s** contre 22,59 s, soit
  ≈3,8×. Le mur réel après élagage se mesurera à l'implémentation.

**Levant désigné, non engagé.** La mesure confirme le levier (i) :
l'élagage granularité-famille retire 85,5 % des nœuds sans perdre de donnée
remplie. L'implémentation — élagage par défaut + préférence
`Show_empty_ids_nodes` pour l'ossature — est un chantier à part, sur cette
mesure, avec les effets de bord que le plan a listés : la réponse de
`load_ids` passerait de 164 792 au compte rempli, les épingles `test_46` et
`test_206` se mettraient à jour, et les nœuds vides deviendraient inadressables.
L'audit désigne, le chantier décide.

**Implémentation — closée 2026-12-06, portée « Tous les chargements ».**
La préférence s'appelle `Show_empty_nodes` (le nom que la mesure proposait,
`Show_empty_ids_nodes`, n'a pas été retenu) : 0 par défaut — élagage —, 1 pour
l'ossature, lu comme les vingt-quatre autres lignes du fichier
`$HOME/.imasviz/preferences`. La seam est une passe préalable sur l'arbre
d'ombre, `QVizDataTreeViewBuilder.prepareEmptyNodes`, appelée par
`QVizDataTreeView.update_view` avant que la vue ne construise un seul nœud :

* **la clé famille** passe par `_familyKey`, la normalisation que le filtre
  « tensors » (`_tensorKeyOf`) lit déjà — racine IDS ôtée, indices `[i]`/`(N)`
  ôtés —, si bien que l'élagage et le filtre filtrent la feuille de la même
  façon et ne peuvent pas dériver ;
* **l'oracle** est `DBEntry.list_filled_paths(idsName, occurrence)` : une
  feuille dont la clé famille n'y est pas n'est pas construite. Un oracle qui
  ne peut pas être interrogé — occurrence que le cas ne tient pas, source non
  IMAS — n'a pas d'avis : l'arbre suit le dictionnaire seul, exactement
  avant cette politique ;
* **l'élagage** remonte l'arbre niveau par niveau : la feuille vide part, le
  dossier sans enfant part, et un tableau de structures dont tous les
  éléments sont vides ne laisse aucun nœud à la vue ;
* **l'ossature** (préférence 1) construit tous les nœuds mais saute la lecture
  des familles vides (`_skipReadFor` dans `build_nodes`) : les feuilles vides
  restent plaines, sans la lecture qui ne répondrait que « vide » ;
* **la réponse de `load_ids`** nomme le compte survivant, et l'élagage porte
  sur **tous** les chargements — premier slice, un sur dix, tous les slices.

Mesuré sur le cas de référence (WEST 54924 run 0, dictionnaire 3.35.0) :
`equilibrium` premier slice **3 368 → 489**, un sur dix **16 820 → 2 433**,
tous les slices **164 792 → 23 817** (les 23 817 survivants de la mesure
ci-dessus), premier + un sur dix **20 188 → 2 922** ; `magnetics` premier
slice **6 058 → 1 241** ; `pulse_schedule` **264 → 0** (264 feuilles, aucune
remplie — l'élagage à zéro est le compte juste). Les tensors (48) et les
racines (69) ne bougent pas. Sur WEST 55799, `hard_x_rays` **5 687 → 314**.

Les effets de bord que la portée annonçait, tous mesurés et épinglés :

* `test_45` (le voyage) : la feuille à deux axes `coordinate_system.r` est
  élaguée — plus aucune feuille à deux axes ne survit sur 54924 —, le voyage
  passe de trois quantités à deux, et la branche « pas de valeurs dans
  l'image » d'une fenêtre image est exercée sur `hard_x_rays` de 55799 ;
* `test_84` (ce qu'un IDS offre) : `equilibrium` passe de 10 groupes à 8, de
  191 quantités à 106, de 536 champs d'erreur à 4 ; `magnetics` ne garde qu'une
  quantité par groupe ;
* `test_204` (le `filled` d'un hit) : le contrat change — les **12** feuilles
  vides qui survivent à l'élagage (`strike_point` et `active_limiter_point`,
  r/z sous `boundary` et `boundary_separatrix`) sont des courbes que `plot_one`
  dessine vides (`drawing: true`) : « filled : false » n'implique plus « le
  tracé refuse » ;
* `test_56` (les chemins de nœuds) : les chemins élagués
  (`flux_loop(0)/flux/time`, `flux_loop(0)/indices_differential`) sont
  remplacés par `flux_loop(0)/flux/data`, et le refus d'une coordonnée écrite
  en plage (`1...2`) est épinglé sur le marcheur lui-même ;
* `test_185` / `test_187` (les refus de feuille vide) : leurs fixtures
  chargent l'arbre d'ossature (`Show_empty_nodes` 1) — l'élagage retire les
  feuilles vides de `profiles_1d` sur lesquelles ces refus sont épinglés ;
* `test_165` : l'épingle `hard_x_rays` passe de 5 687 à 313 ;
* `test_196` (WEST 65782 — le refus nommé d'une lecture adressée de feuille
  vide) et `test_200` (les phases physiques — la lecture vide du `summary` de
  55799) : la feuille sur laquelle chaque refus est épinglé
  (`soft_x_rays.channel[0].brightness.data`, `summary.global_quantities.ip.value`)
  est exactement la feuille vide que l'élagage retire — les deux fixtures
  chargent l'arbre d'ossature (`Show_empty_nodes` 1) ;
* `test_59` (une couleur par trace) : la feuille `NO_VALUE`
  `magnetics/bpol_probe(0)/voltage/data` — déclarée par le dictionnaire, le cas
  n'en tient aucune valeur — est élaguée, et le dictionnaire `nodes` de la
  fixture lève un `KeyError` ; la fixture `session` charge l'ossature ;
* `test_51` / `test_85` (le panneau Profiles, bout en bout) : les formes que ces
  fichiers épinglent ont disparu de l'arbre élagué — `equilibrium` occurrence 2
  répond 2 onglets et 5 quantités (son groupe `constraints` de 111 quantités
  s'élagage tout entier), la page `wall` de 22 quantités vides en répond 0,
  l'onglet `coordinate_system` (18 quantités left-out) n'existe plus, et
  `bpol_probe` de `magnetics` passe de 4 le long du temps et 10 le long de son
  axe à 1/1. Les deux fixtures chargent l'ossature : ces fichiers épinglent
  comment le panneau dispose un arbre, et l'arbre entier est l'entrée la plus
  riche ; l'élagage lui-même est épinglé par `test_212`.
* `test_205` (le tracé nu demande l'occurrence que le schema promet) : la
  feuille que l'occurrence 2 tient et que l'occurrence 0 ne tient pas est une
  feuille que le cas déclare sans y tenir aucune valeur — l'élagage la retire,
  la différence d'aliases des deux occurrences devient vide, et le fichier
  s'est mis à sauter (`no leaf of occurrence 2 outside .constraints`) là où la
  baseline HEAD le passait ; la fixture charge l'ossature
  (`Show_empty_nodes` 1) : la précondition tient comme avant la politique, et
  le filtre d'occurrence de `plot_one` que le fichier épingle ne dépend pas de
  l'élagage.

Nouveaux livrables : `tests/test_212_empty_node_pruning_on_a_real_case.py`
(3 tests — le défaut élagage, l'ossature construit tout, la préférence vaut 0)
et la rubrique `Show_empty_nodes` du manuel (`user_preferences.rst` : la puce,
la ligne d'exemple, le compte 24 → 25, et la section mesurée ci-dessus).

### 6.10 La machinerie par nœud — fetch-once dans la famille is*, puis une passe pour les marques

**Statut :** clos — mesuré 2026-12-06 (post-élagage), phase 1 implémentée
2026-12-06 (« is* fetch-once seul », périmètre tranché par l'utilisateur),
phase 2 implémentée 2026-12-06 (« engage la phase 2, récursion parents »).
Levant (ii) de §6.8. Le reste des postes chauds (lecture par feuille,
`isIDSRoot`, nœud jetable) reste désigné, non engagé.

**La question.** §6.8 avait mesuré `getDataType` en tête du self-time
(**21 744 970** appels pour un chargement, 11 %), mais sur un arbre non
élagué. §6.9 a élagué 85,5 % des nœuds — est-ce que la machinerie par nœud
coûte encore ? La sonde `loadAllProfiler` relancée sur l'état post-élagage :
**oui**. `getDataType` est **encore appelé 21 744 970 fois** — le même
compte exact — et `updateStyle` reste à **53 % du cumulé** (14,95 s sur
28,25 s). Le mur plan est passé de 22,5 s à **12,1 s** (l'élagage aide ≈2×,
moins que le 3,8× projeté : la passe de lecture walk le dictionnaire entier
quel que soit le nombre de nœuds survivants).

**La cause, lue dans `QVizTreeNode`.** La famille is* compare
`getDataType()` — un `dict.get` bon marché — à chaque terme d'une chaîne
`or` : `is0D` **7 fois**, `is1D` **7**, `is2D` **6**, et `is0DAndNumeric` /
`is1DAndNumeric` **8** (les leurs plus la chaîne de leur dimension). `updateStyle`
et le walk les déclenchent ~1,5 M de fois chacun — d'où les 21,7 M d'appels,
inchangés par l'élagage parce que le facteur décisif n'est pas le nombre de
nœuds mais le nombre de *tests de dimension par nœud*.

**Le fix.** Chaque test récupère `data_type` **une fois** et teste
l'appartenance à un `frozenset` de niveau module (`_ZERO_DIM_TYPES`,
`_ONE_DIM_TYPES`, `_TWO_DIM_TYPES`, dérivés numériques). Réponse identique
aux mêmes noms — `is0D` nomme `cpx_type` mais pas `str_type`, les variantes
numériques retirent le rang chaîne de leur dimension ; `is2DOrLarger` et
`is*AndDynamic` appellent les méthodes corrigées et n'ajoutent aucun appel.

**Ce que la mesure montre** (même sonde, même geste, **23 817 signaux
inchangés** — le fix ne touche pas l'arbre, seulement sa vitesse) :

| signal | pré-fix | post-fix |
| --- | --- | --- |
| appels `getDataType` | 21 744 970 (11,0 % self) | **3 790 923** (2,9 %) — **−82,6 %** |
| `updateStyle` cumulé | 14,95 s | **8,84 s** (−41 %) |
| total profilé (cProfile) | 28,25 s | 21,35 s (−24 %) |
| mur plan (sans profiler) | 12,1 s | **9,99 s** (−17 %) |

**Phase 2 — la récursion parents, remplacée par une passe unique.** La fin de
`updateStyle` remontait chaque ancêtre tant qu'un nœud portait des données, et
**se re-entrait chez chaque ancêtre marqué** (`parent.updateStyle()`) :
**782 388 appels pour 23 817 feuilles**, les mêmes ancêtres re-marqués à
chaque niveau. Cette remontée ne fait qu'**élever** des marques
(`setAvailableData(True)` + `setStyleWhenContainingData`), jamais les effacer
— le state final est donc celui qu'une passe post-ordre unique calcule :
`QVizDataTreeViewBuilder.propagateAvailableData`, appelée une fois à la fin
de `buildTreeView`, avant le filtre tensoriel et la remise de l'arbre — le
même point de la séquence où l'ancienne marche laissait ses marques.
`updateStyle` ne stylise plus que son propre nœud.

| signal | phase 1 | phase 2 |
| --- | --- | --- |
| appels `updateStyle` | 782 388 | **54 914** (−93 % — le compte de la passe de construction) |
| `updateStyle` cumulé | 8,84 s | **1,30 s** (le reste, c'est la lecture par feuille) |
| total profilé (cProfile) | 21,35 s | **13,49 s** (−37 %) |
| mur plan (sans profiler) | 9,99 s | **8,02 s** (−20 %) |

23 817 signaux **inchangés** — la passe ne touche pas l'arbre, seulement la
façon dont les marques le traversent. Depuis §6.8 (avant les deux phases) :
**22,5 s → 8,0 s, ≈2,8×**. L'équivalence est épinglée par double build sur le
cas de référence : un build sous la passe, un build frais sous la marche
ancienne re-patchée dans `updateStyle` (passe désactivée) — **même ensemble de
nœuds marqués**, et aucun des deux ne marque la racine IDS.

**Ce qui reste désigné, non engagé.** Les postes que les deux phases font
émerger : `read_data` (IMAS, **17 %** du self-time profilé — la couleur par
feuille de §6.9/§6.8, désormais le premier poste), `buildLeaf` (9,8 %),
`isIDSRoot` à **2 243 634** appels, et le nœud jetable
`extra_attributes = QVizTreeNode()` que `buildNamedDataElement` construit par
élément. Aucun n'est mesuré à fond ici ; la convention « mesurer d'abord »
s'applique avant d'engager l'un d'eux.

Livrables épinglés : `tests/test_213_dimension_tests_fetch_data_type_once.py`
(10 tests — chaque test de dimension répond True pour exactement les noms que
sa chaîne `or` nommait, False pour les autres, sur les 24 noms du balayage
(23 noms du dictionnaire plus le nœud construit sans `data_type`) ; et chacun
ne fait **qu'un** appel `getDataType`) et
`tests/test_214_one_pass_carries_the_marks_the_walk_left.py` (4 tests — la
règle sur arbre fait-main : la stylisation ne marque plus les ancêtres, la
passe les porte jusqu'à mais pas sur la racine IDS, une chaîne vide ne porte
rien, un tableau de structures porte sa marque inconditionnelle ; et
l'équivalence double-build sur le cas réel).
