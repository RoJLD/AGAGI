"""Pré-vol expérimental : les vérifications à passer AVANT de lancer un run coûteux.

Motivation empirique — session WARM-005→009 (2026-07-20) : sur 7 revues adversariales, 7 ont trouvé une
erreur réelle. Les 11 symptômes se ramènent à 4 générateurs, dont DEUX sont automatisables. Ce module
automatise ceux-là ; les deux autres exigent une DÉCLARATION écrite avant le run (`declare_design`).

    A. L'instrument peut-il produire LES DEUX issues ?   -> assert_ablation_changes_something,
                                                            assert_positive_control, assert_not_degenerate,
                                                            assert_selection_nonempty,
                                                            assert_bar_is_reachable,
                                                            assert_verdict_invariant_to_optimizer
    C. La grandeur mesurée est-elle celle qui AGIT ?     -> assert_no_aliasing, assert_no_functional_aliasing,
                                                            assert_predictor_measured_in_situ
    B. Quelle est l'unité de réplication ?               -> declare_design (non automatisable)
    D. Est-ce que je raisonne au lieu de mesurer ?       -> declare_design (non automatisable)

Chaque fonction cite l'erreur CONCRÈTE qu'elle aurait attrapée : c'est ce qui la rend enseignable, et
c'est le seul format qui a survécu à la relecture (une checklist en prose ne résiste pas à la conviction
d'avoir déjà vérifié — j'avais « vérifié » une ablation en contrôlant l'argmax et l'ε-greedy, sans voir
l'aliasing mémoire).

REF : docs/REF/REF-EXPERIMENT-PREFLIGHT.md
"""
from __future__ import annotations

import numpy as np


class PreflightError(AssertionError):
    """Échec de pré-vol : le banc ne peut pas répondre à la question posée. NE PAS lancer le run."""


class ReferenceCollapsedError(PreflightError):
    """Sous-verdict distinct de `assert_verdict_invariant_to_optimizer` (P2.21) : le bras de RÉFÉRENCE
    s'est effondré vers le bras testé, plutôt que le bras testé qui aurait rejoint sa référence. Sous-
    classe de PreflightError (un `except PreflightError` générique l'attrape toujours) mais un test peut
    filtrer sur CE type précis : « artefact avéré » et « mesure inconclusive » sont deux conclusions
    opposées, et les confondre est exactement le motif E3 que cette classe existe pour fermer."""


# --------------------------------------------------------------------------- A. les deux issues

def assert_ablation_changes_something(intact, ablated, label="ablation"):
    """Le bras ablaté doit DIFFÉRER du bras intact. Sinon le « contrôle négatif » est TAUTOLOGIQUE :
    ablater une action que le sujet n'exécute jamais est un no-op analytique, qui ne peut pas échouer.

    Aurait attrapé (EDR-WARM-007) : 8 agents `gi<0.01` dont **6/8 rendaient des tableaux intact/ablé
    BIT-IDENTIQUES**, présentés comme un contrôle négatif à `wins 2/48`. Aucune valeur probante.
    Le contrôle informatif est la manipulation INVERSE (forcer l'action chez ceux qui ne la font pas)."""
    a, b = list(intact), list(ablated)
    if a == b:
        raise PreflightError(
            f"{label} : bras intact et ablaté IDENTIQUES ({a}) -> l'ablation ne fait rien sur ce sujet. "
            "Contrôle tautologique : il ne peut pas échouer. Utiliser la manipulation INVERSE.")
    return True


def assert_positive_control(fn, expect_better_than, label="contrôle positif"):
    """Un bras dont on SAIT qu'il doit réussir doit effectivement réussir. S'il échoue, le banc est
    incapable de détecter l'effet cherché — indépendamment de toute hypothèse.

    Aurait attrapé (WARM-009, run NUL) : bras « production » censé montrer que grabber PAIE, dans un
    monde qui n'engendre AUCUN item de type `Fruit` alors que le revenu +20 exige `item_type=="Fruit"`.
    Bras structurellement INCAPABLE de réussir — miroir du contrôle tautologique. Un contrôle positif
    (« un agent qui grabbe un fruit gagne-t-il de l'énergie ici ? ») l'aurait montré en une minute."""
    got = float(fn())
    if not got > float(expect_better_than):
        raise PreflightError(
            f"{label} ÉCHOUE : {got:.4g} <= {float(expect_better_than):.4g}. Le banc ne peut pas "
            "produire l'issue cherchée -> aucun résultat négatif ne serait interprétable.")
    return True


def assert_not_degenerate(values, min_spread=1e-9, label="mesure"):
    """La métrique doit VARIER sur la population. Si tout s'effondre sur une valeur, on mesure un
    plancher/plafond, pas l'effet — et un « pas de différence » serait ininterprétable.

    Aurait attrapé (WARM-009) : les 24 génomes survivaient **6.0-7.2 ticks SANS EXCEPTION** (contre
    6-124 dans l'autre régime) = plancher de famine. Aurait aussi signalé l'effet de PLAFOND de
    WARM-008, où 32/48 contrôles étaient déjà à `move_acc = 1.000` et ne POUVAIENT pas bouger,
    rendant « sans coût sur la compétence » un artefact de saturation."""
    v = np.asarray(list(values), dtype=float)
    if v.size == 0:
        raise PreflightError(f"{label} : aucune valeur.")
    spread = float(np.nanmax(v) - np.nanmin(v))
    if spread <= min_spread:
        raise PreflightError(
            f"{label} DÉGÉNÉRÉE : étendue {spread:.4g} sur n={v.size} (toutes ≈ {float(v[0]):.4g}). "
            "Plancher ou plafond -> l'effet n'est pas mesurable dans ce régime.")
    return True


def assert_selection_nonempty(n_selected, label="sélection"):
    """Un filtre qui ne sélectionne rien produit « 0 échec », indiscernable d'un succès.

    Aurait attrapé (cette session, sur MA propre vérification) : `pytest -k "torch or backend"` a
    désélectionné les 1034 tests et j'ai lu le résultat comme une non-régression validée.
    Règle : lire le nombre de tests EXÉCUTÉS, pas seulement l'absence d'échec."""
    n = int(n_selected)
    if n <= 0:
        raise PreflightError(
            f"{label} VIDE (n={n}) : « 0 échec » ne prouve rien. Vérifier le filtre avant de conclure.")
    return True


def assert_bar_is_reachable(easiest_arm, bar, n_eval=None, margin=0.0, label="barre de verdict"):
    """La BARRE contre laquelle un verdict va être rendu doit être FRANCHISSABLE, au régime configuré,
    par le bras le PLUS FACILE du dispositif — celui dont on sait qu'il DOIT réussir. Sinon aucune
    cellule ne peut rendre autre chose qu'« échec » : instrument à ISSUE UNIQUE (classe E2 du registre,
    appliquée non pas au BRAS mais au SEUIL).

    `easiest_arm` : performance MESURÉE du bras le plus facile, AU RÉGIME CONFIGURÉ (même bruit, même
    budget, mêmes seeds que les cellules à venir) — c'est tout l'objet de la garde : une barre validée
    dans un régime et transportée dans un autre. `bar` : le seuil du verdict.

    Aurait attrapé (EDR-DELAYED-COORD, 2026-09-02, mesuré) : au bruit PAR DÉFAUT du module
    (`flip_p=0.3`), le bras le plus facile de la sonde — PRESENT sans leurre, qui ne demande AUCUNE
    rétention — plafonne à **0.239**, soit **0.078 SOUS** la barre de vitalité du dépôt
    `1/K + 0.15 = 0.3167` (K=6). Toute cellule mesurée à ce réglage et comparée à cette barre ne
    pouvait rendre qu'« échec », et le record en tirait un « RETAIN sous la barre ». À `flip_p=0`, le
    MÊME bras rend **0.3375** (et reproduit le Lewis publié 0.338 à 0.0005 près) : la barre redevient
    franchissable. Une seule variable sépare les deux, et ce n'est ni la capacité ni le seuil — c'est
    le RÉGIME. Cause : `_noisy_onehot` bruite la vue du SENDER, donc le CANAL lui-même, là où la sonde
    de référence dont la barre est héritée montre au sender un one-hot PROPRE.

    --- LA MARGE, et pourquoi elle n'est pas un ornement ------------------------------------------------
    « 0.239 < 0.3167 » est net. « 0.320 > 0.3167 » ne l'est pas : c'est un écart de 0.0033 sur une
    accuracy estimée sur un nombre FINI d'essais. Deux échelles se disputent la lecture, et elles
    diffèrent d'un facteur 12 — le choix est donc mesuré, pas esthétique :
      * le PAS DE QUANTIFICATION `1/n_eval` (= 1/640 = 0.00156 aux défauts de la sonde, 40 lots × 16
        agents) : 0.320 est à 2.1 pas de la barre. Y indexer la marge SOUS-PROTÈGE ;
      * l'ERREUR-TYPE d'échantillonnage `sqrt(bar·(1−bar)/n_eval)` (= 0.0184, soit ~11.8 pas) : c'est
        l'échelle sous laquelle le SIGNE de `easiest_arm − bar` n'est pas établi. 0.320 est à 0.18
        erreur-type de la barre — « franchissable » y est indiscernable d'« infranchissable ».
    D'où la règle : marge effective = `max(margin, erreur-type)`, l'erreur-type n'étant calculée que si
    `n_eval` est DÉCLARÉ (mêmes conventions que `floor=`/`ceiling=` d'`ablation_verdict` et que
    `reference_floor=` ci-dessous : rien d'implicite, `n_eval=None` -> aucune marge dérivée, et la garde
    se réduit à `easiest_arm > bar` strict). Les deux se combinent par `max` : ajouter une information
    ne peut que RESSERRER la garde, jamais la relâcher.

    ⚠️ POURQUOI **UNE** erreur-type et pas deux — la contrainte vient du POSITIF APPARIÉ, pas du goût.
    Le cas `flip_p=0` (0.3375, le seul régime que le record mesure comme FONCTIONNEL) franchit
    `bar + 1·se` de **0.0024** et échouerait `bar + 2·se` (0.3534 > 0.3375). Une garde à 2 erreurs-types
    refuserait donc le régime même où l'instrument marche : elle serait aussi inutile qu'une garde qui
    accepte tout, défaut identique au signe près. Le coefficient est PINCÉ par le couple apparié.
    ⚠️ Et il faut dire dans quel sens elle est fragile : aux défauts de la sonde, `n_eval = 40 × 16` compte
    les 16 agents comme indépendants alors qu'ils partagent la boucle d'entraînement et les tirages
    (chacun porte ses PROPRES `W/U/V`, `src/agents/backend_torch.py:85-86`, mais voit les mêmes cibles).
    L'erreur-type dérivée est donc une BORNE INFÉRIEURE de la séparation à exiger — `margin=` existe pour
    en imposer davantage, et l'unité de réplication du dépôt reste le seed (déclarer le n PAR SEED est le
    choix conservateur quand `easiest_arm` est une médiane sur seeds).

    --- CE QUE CETTE GARDE NE DIT PAS (et qu'il ne faut pas lui faire dire) -----------------------------
    Elle ne borne la barre que par le HAUT. Le défaut SYMÉTRIQUE — une barre trop BASSE, franchie par un
    bras PROUVABLEMENT incapable (P2.15 : `1/K + 0.15 = 0.3167` est **0.517 SOUS** le plafond du substrat
    `plain`, mesuré 30/36 = 0.8333 — cf. `tools/plain_substrate_ceiling.py`) — est une propriété DIFFÉRENTE, pas l'autre moitié de
    celle-ci : elle se mesure sur un bras qui doit ÉCHOUER et non sur celui qui doit RÉUSSIR, elle
    s'établit hors du dispositif (forme close, un autre substrat, une autre tâche) au lieu d'être
    mesurée au régime configuré, et elle se corrige en changeant la BARRE là où celle-ci se corrige en
    changeant le RÉGIME. Les fusionner inviterait surtout à passer le niveau de CHANCE (`1/K`) comme
    plafond de l'incapable — ce qui EST l'erreur P2.15 (l'incapable atteignait 0.8333, pas 0.1667) :
    une garde dont l'argument le plus naturel reproduit le défaut qu'elle prétend fermer. Le défaut
    « barre trop basse » est traité ailleurs, et par un autre mécanisme : `assert_verdict_invariant_to_
    optimizer` raisonne sur l'ÉCART À UN BRAS DE RÉFÉRENCE précisément parce qu'aucun seuil ABSOLU ne
    le sépare (cf. le contrôle de spécificité BILINEAR, où plain à 0.3719 franchit la barre)."""
    got, b = float(easiest_arm), float(bar)
    derived = 0.0
    if n_eval is not None:
        n = int(n_eval)
        if n <= 0:
            raise PreflightError(
                f"{label} : `n_eval={n_eval!r}` invalide — le nombre d'essais d'évaluation derrière "
                "`easiest_arm` doit être >= 1 (déclarer `n_eval=None` si la résolution est inconnue).")
        if not 0.0 <= b <= 1.0:
            raise PreflightError(
                f"{label} : `n_eval` dérive une marge BINOMIALE, qui n'a de sens que si `bar` est une "
                f"proportion dans [0,1] (reçu {b:.4g}). Utiliser `margin=` sur une autre échelle.")
        derived = float(np.sqrt(b * (1.0 - b) / n))
    used = max(float(margin), derived)
    if got <= b + used:
        raise PreflightError(
            f"{label} INATTEIGNABLE : le bras le PLUS FACILE rend {got:.4g}, la barre vaut {b:.4g} "
            f"(marge exigée {used:.4g}" + (f", dont erreur-type {derived:.4g} sur n_eval={int(n_eval)}"
                                           if n_eval is not None else "") + "). "
            "Aucune cellule de ce dispositif ne peut rendre autre chose qu'un ÉCHEC -> instrument à "
            "ISSUE UNIQUE (classe E2 appliquée au SEUIL) : un « sous la barre » n'y prouve rien. "
            "Changer le RÉGIME jusqu'à ce que le bras qui DOIT réussir franchisse la barre, ou "
            "abandonner le seuil absolu au profit d'un écart à un bras de référence mesuré dans le "
            "MÊME run (cf. assert_verdict_invariant_to_optimizer).")
    return True


def assert_bar_separates_the_incapable(bar, incapable_ceiling, provenance, margin=0.0,
                                       label="barre de verdict"):
    """Le défaut SYMÉTRIQUE de `assert_bar_is_reachable` : une barre trop BASSE, que franchit un bras
    PROUVABLEMENT INCAPABLE. Une telle barre ne SÉPARE rien — la franchir ne dit pas « la capacité est
    là », seulement « le plancher est bas ». C'est la dette **P2.15**.

    Cas gelé (P2.15) : la barre de vitalité du dépôt `1/K + 0.15 = 0.3167` (K=6) est **0.517 SOUS** le
    plafond du substrat `plain` sur `(q+key)%K` — **30/36 = 0.8333**, mesuré et re-vérifié sans autograd
    (`tools/plain_substrate_ceiling.py`). ⚠️ Le `0.3889` publié le 2026-09-02 était une recherche NON
    CONVERGÉE : ses deux contrôles appariés (table libre, cible séparable) innocentent la forme et
    l'optimiseur, aucun ne peut dire si l'on a cherché assez. Corollaire pour l'usage de cette garde :
    un plafond issu d'une RECHERCHE est un MINORANT, donc la garde est NÉCESSAIRE mais pas SUFFISANTE —
    seule une borne prouvée la rend suffisante (le MILP donne 27/36 EXACT pour la forme additive). Un substrat dont on a démontré qu'il ne peut pas faire la tâche franchit donc la
    barre censée établir qu'il la fait.

    ⚠️ **`incapable_ceiling` DOIT être le plafond de l'INCAPABLE, jamais le niveau de CHANCE** — et c'est
    tout l'enjeu, parce que passer `1/K` est le geste le plus naturel du monde ET reproduit EXACTEMENT
    l'erreur P2.15 : l'incapable de P2.15 atteignait **0.8333**, pas 0.1667. Une garde dont l'argument
    spontané rejoue le défaut qu'elle ferme serait pire qu'absente. Aucun code ne peut décider à la
    place de l'auteur d'où vient ce plafond : on le fait donc **DÉCLARER** (`provenance`), au lieu de le
    deviner — même règle que `demand_marker._degeneracy` et `check_guard_negative_cases`.

    `provenance` : d'OÙ vient `incapable_ceiling` — forme close, mesure sur un bras ablaté, autre
    substrat… Refusé si vide ou trop court pour porter un argument : une provenance non écrite est une
    provenance non vérifiable.

    Pourquoi ce n'est PAS `assert_bar_is_reachable` à l'envers : cette garde-ci se mesure sur un bras qui
    doit ÉCHOUER (l'autre, sur celui qui doit RÉUSSIR) ; son plafond s'établit HORS du dispositif (forme
    close, autre substrat) là où l'autre exige une mesure AU RÉGIME configuré ; et elle se corrige en
    changeant la BARRE là où l'autre se corrige en changeant le RÉGIME. Les deux ensemble encadrent la
    barre des deux côtés : franchissable par le capable, infranchissable par l'incapable."""
    if not isinstance(provenance, str) or len(provenance.strip()) < 20:
        raise PreflightError(
            f"{label} : `provenance` du plafond de l'incapable non déclarée (reçu {provenance!r}). "
            "Écrire d'OÙ vient `incapable_ceiling` — forme close, mesure, autre substrat. Sans elle, "
            "rien ne distingue un plafond ÉTABLI d'un niveau de CHANCE passé par réflexe, et c'est "
            "précisément la confusion qui a produit P2.15 (l'incapable y atteignait 0.8333, pas 1/K).")
    b, ceil = float(bar), float(incapable_ceiling)
    used = float(margin)
    if b <= ceil + used:
        raise PreflightError(
            f"{label} NE SÉPARE RIEN : la barre vaut {b:.4g}, mais un bras PROUVABLEMENT INCAPABLE "
            f"atteint déjà {ceil:.4g}" + (f" (marge exigée {used:.4g})" if used else "") + ". "
            f"Provenance déclarée du plafond : {provenance.strip()}. "
            "La franchir n'établit donc AUCUNE capacité — seulement que le plancher est bas. "
            "Relever la barre AU-DESSUS du plafond de l'incapable, ou abandonner le seuil absolu au "
            "profit d'un écart à un bras de référence mesuré dans le MÊME run.")
    return True


# --------------------------------------------------------------------------- C. mesurer ce qui agit

def assert_no_aliasing(produced, source, label="sortie"):
    """La sortie rendue à l'appelant ne doit pas PARTAGER LA MÉMOIRE de l'état interne, sinon toute
    écriture de l'appelant mute l'état — et une « ablation » devient deux interventions.

    Aurait attrapé (EDR-WARM-007, bug réel) : `TorchPopulationModel.forward` renvoie une VUE de `self.H`
    (`logits = H_new[:, N-O:N]` puis `.cpu().numpy()`), donc `logits[:,24] = -1.0` épinglait le neurone
    88 dans l'état récurrent — perturbation dont l'amplitude était COLINÉAIRE au prédicteur de la
    conclusion. Trois vérifications ciblées (argmax, ε-greedy, seuil du monde) l'avaient manqué ;
    un `np.shares_memory` l'aurait montré immédiatement."""
    try:
        shared = bool(np.shares_memory(produced, source))
    except (TypeError, ValueError):
        return True                                   # types non-array : rien à vérifier
    if shared:
        raise PreflightError(
            f"{label} ALIASÉE sur l'état interne : écrire dedans mutera l'état. "
            "Copier avant de modifier, et appliquer la copie aux DEUX bras (sinon on compare deux "
            "dynamiques en plus de l'intervention).")
    return True


def assert_no_functional_aliasing(control_intact, control_ablated, tol=1e-9, label="capacité de contrôle"):
    """Complément COMPORTEMENTAL de `assert_no_aliasing` (qui, lui, est STRUCTUREL via np.shares_memory).

    Une capacité de CONTRÔLE, connue INDÉPENDANTE du canal ablaté, ne doit pas bouger sous l'ablation.
    Si elle bouge, l'ablation agit par un canal partagé du substrat (aliasing FONCTIONNEL) — et tout
    verdict de demande tiré de cette ablation est contaminé.

    Aurait attrapé (le faux positif que SP-2 hériterait) : ablater X pour mesurer « Y demande-t-elle X ? »
    sur un substrat où X et Y partagent des neurones effondre Y par la représentation partagée, pas parce
    que Y demande X. `np.shares_memory` est AVEUGLE à ça (buffers séparés) ; ce garde le mesure."""
    d = abs(float(control_intact) - float(control_ablated))
    if d > float(tol):
        raise PreflightError(
            f"{label} a BOUGÉ de {d:.4g} (> tol {float(tol):.1g}) sous l'ablation d'un canal censé lui être "
            "ÉTRANGER : aliasing FONCTIONNEL de substrat. L'ablation n'est pas chirurgicale -> tout verdict "
            "de demande qui en découle est contaminé (mesurer sur une capacité de contrôle indépendante).")
    return True


def assert_predictor_measured_in_situ(predictor_ctx, experiment_ctx, label="prédicteur"):
    """Le prédicteur doit être mesuré DANS le contexte où l'intervention opère. Un proxy mesuré ailleurs
    peut classer les sujets à côté.

    Aurait attrapé (EDR-WARM-007) : le taux de grab mesuré sur la trajectoire ORACLE donnait une
    corrélation de +0.33 avec l'effet, contre **+0.53 mesuré in-world** — et surtout il RATAIT des
    grabbers (agent à `oracle_on_frac=0.15` qui grabbe **0.996** in-world). ⚠️ Nuance établie ensuite :
    l'échec est UNILATÉRAL (0 faux-positif, 3 faux-négatifs, ρ=+0.819), pas une inversion — ne pas
    sur-généraliser dans l'autre sens non plus."""
    if predictor_ctx != experiment_ctx:
        raise PreflightError(
            f"{label} mesuré dans « {predictor_ctx} » mais l'intervention opère dans « {experiment_ctx} ». "
            "Mesurer le prédicteur in situ, ou justifier explicitement l'écart.")
    return True


# ------------------------------------------------- A (bis). le verdict survit-il au RÉGLAGE ? (E19)

def assert_verdict_invariant_to_optimizer(measure, lrs=(0.02, 0.002), max_gap_closure=2.0 / 3.0,
                                          reference_floor=None, label="verdict comparatif"):
    """Un NUL DE CAPACITÉ doit survivre au balayage du pas d'apprentissage — sinon il mesure le RÉGLAGE.

    `measure(lr)` rend le couple `(bras_testé, bras_de_référence)` : deux scalaires (médianes) mesurés AU
    MÊME `lr`, dans le MÊME run. La garde raisonne sur l'ÉCART AU BRAS DE RÉFÉRENCE d'un pas à l'autre —
    motif MESURÉ : un nul ARTEFACTUEL REFERME son écart quand on change le pas, un nul STRUCTUREL le
    CONSERVE.

        gap(lr) = référence(lr) − testé(lr)        closure = 1 − min(gap) / max(gap)

    ⚠️ JAMAIS une barre absolue — c'est LE point de conception, et il est mesuré, pas raisonné : la barre
    du dépôt `1/K + 0.15 = 0.3167` se situe **0.517 SOUS** le plafond du substrat plain
    (**30/36 = 0.8333**, forme close des 36 paires, 24 restarts x 20000 pas ; contrôle positif du même optimiseur sur une table
    libre non séparable : 1.000). Un substrat qui n'a PAS appris à composer (« prouvablement incapable » du 2026-09-02, RÉTRACTÉ le 2026-09-08 : le plain compose, 34/36 MINORANT) franchit donc cette barre
    au bon pas (0.3719 à `lr=0.1`) et même au pas d'origine avec plus de budget (0.3703 à
    `episodes=2400`). Réévaluer un SEUIL sous balayage flaguerait ce VRAI négatif ; réévaluer l'ÉCART
    ENTRE BRAS le laisse passer. Corollaire : un verdict à UN SEUL bras et seuil absolu n'est pas
    protégeable par ce mécanisme — il faut un bras de référence DANS le même run.

    Aurait attrapé (EDR-RETAIN-COMPOSE, 2026-09-01, le verdict d'un record ENTIER, n=12) : à `lr=0.02`,
    `learned` 0.173 contre `oracle` 0.971 -> verdict `RETENTION` ; à `lr=0.002`, 0.923 contre 0.945.
    L'écart passe de **0.798 à 0.022** (closure 0.97) — le bras testé REJOINT sa référence, le « mur de
    rétention » était le pas. Séparation par-seed TOTALE (min à lr=0.002 = 0.897 > max à lr=0.02 = 0.192,
    0/144). Cause racine : `n_agents=16` n'est PAS un minibatch (chaque agent porte ses PROPRES
    `W/U/V/W_bl`, `src/agents/backend_torch.py:85-86`) -> batch effectif **1** sous Adam `lr=0.02` ; les
    conditions à UN `_step` le tolèrent, celle à DEUX `_step` diverge. Aggravant : les DEUX contrôles
    calibrés de la sonde vivaient dans le régime à un seul `_step`, donc aucun ne POUVAIT voir la
    pathologie du régime qui portait le verdict. Classe **E19** du registre.

    Ne tire PAS (SPÉCIFICITÉ, mesurée sur un nul structurel connu) : sous-projet BILINEAR, plain contre
    bilinéaire (0.966) à opérandes co-présents — écart 0.652 à `lr=0.02`, 0.594 à `lr=0.1` -> closure
    **0.089**. Baisser le pas y DÉGRADE le bras testé vers le hasard (0.160) au lieu de le sauver.
    ⚠️ Provenance : ce volet de spécificité (balayage plain 4 seeds + plafond en forme close) vient d'UNE
    seule passe, NON RÉPLIQUÉE — contrairement au cas artefact, établi à n=12. Il calibre la DIRECTION de
    la garde (un nul structurel ne referme pas son écart), pas une valeur de seuil à 3 décimales.

    Règle d'usage : quand deux bras d'un verdict n'ont pas la même difficulté d'OPTIMISATION (1 pas vs 2
    pas, opérandes co-présents vs portés à travers un tick), le réglage n'est pas une nuisance mais un
    FACTEUR — le balayer fait partie du contrôle positif.

    --- P2.21 : `reference_floor` (motif E3 DANS la garde elle-même) -----------------------------------
    Une fermeture d'écart a DEUX causes indiscernables du seul nombre `closure` : (1) le bras TESTÉ monte
    vers sa référence (l'artefact visé) ; (2) le bras de RÉFÉRENCE s'EFFONDRE vers le testé — closure
    identique, aucun artefact à dénoncer, les deux bras sont juste morts. `reference_floor=None` (défaut,
    même convention que `floor=`/`ceiling=` de `ablation_verdict` — PAS de constante magique implicite)
    désactive le distingo, comportement inchangé. Fourni, la garde exige que le bras de RÉFÉRENCE reste
    STRICTEMENT AU-DESSUS de `reference_floor` aux DEUX pas qui portent la closure (`lr_max` = écart le
    plus profond, `lr_min` = écart le plus refermé — les deux seuls points qu'utilise la formule) AVANT
    de lire quoi que ce soit dans `closure`, fermeture flaguée OU PAS : lire un « pass » avec une
    référence effondrée serait tout aussi fabriqué qu'un « artefact » avec une référence effondrée. Si
    elle ne l'est pas, verdict DISTINCT — `ReferenceCollapsedError` (sous-classe de `PreflightError`,
    tag `INCONCLUSIVE_REFERENCE_COLLAPSED` dans le message) — jamais un refus muet dans la branche
    d'origine, jamais un `pass` silencieux à la place.

    Aurait attrapé EN ACTE (EDR-DELAYED-COORD, 2026-09-01, la garde elle-même prise en défaut sur son
    propre record) : bras testé = appris, bras de référence = canal ORACLE (`argmax` du référent perçu au
    lieu de l'émission apprise), même sonde, même seed — `lr=0.02` : testé 0.141, référence 0.436 (écart
    0.295) ; `lr=0.08` : testé 0.203, référence 0.194 (écart −0.009). closure = 1 − (−0.009/0.295) =
    **103.1 %** > 2/3 : AVANT ce correctif, la garde levait « artefact d'hyperparamètre ». Faux : le bras
    testé n'a JAMAIS bougé (0.141 → 0.203, tous deux dans la bande **0.164–0.206** que le crible publié de
    ce record mesure pour RETAIN/PRESENT au plancher documenté `1/K = 0.167`, K=6) — c'est la RÉFÉRENCE
    qui s'est effondrée (0.436 → 0.194, canal oracle noyé à `lr=0.08`). Avec `reference_floor = 1/6+0.15`
    (même barre que le contrôle BILINEAR ci-dessus, K=6 identique), `0.194 <= reference_floor` à
    `lr=0.08` -> `ReferenceCollapsedError`, pas « artefact ». Chiffres du couple appris/oracle et
    provenance : section « Ce que ça débloque » de
    `docs/EDR/EDR-DELAYED-COORD_Deferred_Referential_Coordination_Demands_Retention.md` (mêmes seed et
    `_params` que le crible publié dans ce même record, dont la table RETAIN/PRESENT corrobore que le
    bras appris n'a jamais quitté le plancher).

    Ne tire PAS le NOUVEAU distingo (spécificité, positif apparié) : re-testé sur RETAIN-COMPOSE ci-dessus
    avec `reference_floor = 1/6+0.15` — `oracle` vaut 0.971 puis 0.945 aux deux pas, tous deux largement
    au-dessus -> `reference_floor` ne change RIEN, la garde lève toujours « artefact d'hyperparamètre ».
    Sans ce contrôle on remplacerait une garde trop laxiste par une garde trop stricte (même défaut, signe
    inversé) : `reference_floor` doit épargner une référence VIVANTE, pas juste faire taire la garde."""
    xs = [float(x) for x in lrs]
    if len(set(xs)) < 2:
        raise PreflightError(
            f"{label} : il faut AU MOINS DEUX pas DISTINCTS pour tester l'invariance (reçu {xs}). "
            "Un seul point d'hyperparamètre ne peut pas distinguer un nul de capacité d'un nul de réglage.")
    gaps = {}
    refs = {}
    for lr in sorted(set(xs)):
        pair = measure(lr)
        try:
            tested, reference = pair
        except (TypeError, ValueError):
            raise PreflightError(
                f"{label} : `measure({lr:g})` doit rendre le couple (bras_testé, bras_de_référence) "
                f"mesuré au MÊME pas ; reçu {pair!r}.")
        tested, reference = float(tested), float(reference)
        gaps[lr] = reference - tested
        refs[lr] = reference

    lr_max = max(gaps, key=lambda k: gaps[k])          # pas où le nul est le plus PROFOND
    lr_min = min(gaps, key=lambda k: gaps[k])          # pas où il est le plus REFERMÉ
    g_max, g_min = gaps[lr_max], gaps[lr_min]
    if g_max <= 0.0:
        return True            # le bras testé n'est SOUS sa référence à aucun pas : aucun nul à défendre

    if reference_floor is not None:
        floor = float(reference_floor)
        # Les DEUX points qui portent la closure, PAS l'ensemble du balayage : ce sont les seuls que la
        # formule utilise, et suffisants pour rendre `closure` illisible si l'un d'eux est mort.
        effondres = {lr: refs[lr] for lr in {lr_max, lr_min} if refs[lr] <= floor}
        if effondres:
            detail = ", ".join(f"lr={lr:g} : référence {refs[lr]:.4g}" for lr in sorted(effondres))
            raise ReferenceCollapsedError(
                f"{label} : INCONCLUSIVE_REFERENCE_COLLAPSED -- bras de RÉFÉRENCE au PLANCHER déclaré "
                f"({floor:.4g}) à au moins un des deux pas qui portent la closure ({detail}). Une "
                "fermeture d'écart a deux causes indiscernables du seul ratio : le bras testé qui monte "
                "(artefact), OU la référence qui s'effondre (aucun artefact, les deux bras sont morts) — "
                "ici c'est la référence. Ni un refus d'artefact, ni un `pass` : rejouer à un régime où la "
                "référence reste vivante aux deux pas avant de conclure quoi que ce soit sur ce nul.")

    closure = 1.0 - (g_min / g_max)
    if closure > float(max_gap_closure):
        raise PreflightError(
            f"{label} : nul NON robuste au pas -> artefact d'hyperparamètre, PAS un verdict de capacité. "
            f"L'écart au bras de référence se REFERME de {closure:.1%} sur le balayage "
            f"(lr={lr_max:g} : écart {g_max:.4g} -> lr={lr_min:g} : écart {g_min:.4g} ; "
            f"seuil {float(max_gap_closure):.1%}). Le bras testé REJOINT sa référence quand on change "
            "SEULEMENT le réglage : le réglage est un FACTEUR du verdict. Rejouer, ou refuser le verdict.")
    return True


# --------------------------------------------------------------------------- B + D. déclaration

_MEASURED = "measured"
_INFERRED = "inferred"



_CORRECTIONS = ("bonferroni", "holm", "none")


def assert_no_io_overlap(genome, label="genome"):
    """Générateur E24 — **les blocs d'ENTRÉE et de SORTIE du génome se chevauchent**, et alors une
    partie des logits d'action EST l'observation, sans traverser un seul poids.

    `MambaBatchModel` dispose les nœuds en [entrées | cachés | sorties] et calcule
    `max_H = max_N - max_I - max_O`. Rien ne vérifie que `max_H >= 0` : si le génome déclare plus
    d'entrées + sorties que de nœuds, `max_H` devient simplement NÉGATIF, en silence. Or `forward`
    écrit l'observation dans `H[:, :max_I]` et lit les logits d'action à partir de `max_I + max_H` :
    les `-max_H` premiers logits sont donc l'observation, à la mise à jour récurrente près.

    Aurait attrapé (mesuré le 2026-09-08) : le **champion HoF** déclare 64 entrées et 126 sorties dans
    172 nœuds — chevauchement de **18**, et ses 18 premiers logits d'action égalent les composantes
    46 à 63 de l'observation à 0,0025 près, vérifié composante par composante. Un agent FRAIS n'a pas
    le défaut (59 + 108 = 167 ≤ 172) : c'est propre à cette lignée. Conséquence directe : la sonde
    S2-BLIND-CHAMPION croyait « aveugler » le champion en annulant `W[:num_inputs, :]` — on ne
    supprime pas un chemin d'IDENTITÉ en annulant des poids, et son contrôle a échoué sans que la
    cause soit lisible.

    À appeler par toute sonde qui prétend mesurer si une politique LIT l'observation (saillance,
    ablation de perception, aveuglement). Rend le nombre de slots partagés ; LÈVE si > 0, car dans ce
    cas la question « la politique lit-elle ? » n'a pas la même réponse pour les logits partagés et
    pour les autres."""
    for attr in ("num_inputs", "num_outputs", "num_nodes"):
        if not hasattr(genome, attr):
            raise PreflightError(
                "assert_no_io_overlap : %r n'expose pas %s -- passer un genome, pas un modele" %
                (label, attr))
    n_in, n_out, n = int(genome.num_inputs), int(genome.num_outputs), int(genome.num_nodes)
    overlap = n_in + n_out - n
    if overlap > 0:
        raise PreflightError(
            "%s : les blocs d'ENTREE et de SORTIE se CHEVAUCHENT sur %d noeud(s) "
            "(num_inputs=%d + num_outputs=%d = %d > num_nodes=%d). Les %d premiers logits d'action "
            "SONT l'observation, sans traverser un seul poids -- toute mesure de « la politique "
            "lit-elle l'observation ? » est confondue sur ces slots, et on ne peut pas aveugler ce "
            "sujet en annulant des poids. Classe E24, mesuree le 2026-09-08 sur le champion HoF "
            "(64+126 dans 172). Si le chevauchement est ASSUME, mesurer separement les logits "
            "partages et les autres, et le DIRE dans le record." %
            (label, overlap, n_in, n_out, n_in + n_out, n, overlap))
    return overlap


# ------------------------------------------------- E26. le CORPS est dérivé des mêmes paramètres que la POLITIQUE

class PhenotypeMismatch(PreflightError):
    """Deux sujets d'un contraste ENTRE sujets n'ont pas le même corps (classe E26)."""


def phenotype_of(genome):
    """Les trois grandeurs que le monde dérive de `W` — la formule de `src/agents/mamba_agent.py:47-50`,
    mot pour mot, PURE (aucun monde, aucun RNG) :

        hp_bonus     = 10 · Σ|W[0:5]|
        inv_capacity = max(3, int(Σ|W[5:10]|))
        energy_drain = 1 + hp_bonus/100 + 0,1 · inv_capacity (+0,5 si l'organe MCTS est actif)

    ⚠️ Les MÊMES lignes 0-9 de `W` portent l'observation dans le réseau : toute édition des lignes
    d'entrée (annuler, dérangér, amplifier) est AUSSI une intervention métabolique. C'est le fait neuf
    n° 2 du bloc « 🧭 2026-09-14 » du backlog (P1.7) : `make_blind` annonçait « corps identiques » et
    faisait tomber le drain de 46 % ; les contrôles câblés de S2-SUBJECT-VARIANCE sont morts de leur
    corps, pas de leur couplage.

    ⚠️ P2.166 (2026-10-13) — le monde lit le corps sur l'AGENT (`phenotype_*`, `world_1_stoneage.py` l. 375,
    388, 702), pas sur le génome : `from_genome` le dérive de W, puis l'agent le GARDE — l'apprentissage écrit W
    sans le recalculer, et le drapeau `isocaloric` le gèle au corps d'une référence. Passer un AGENT rend donc son
    corps AGISSANT (ses attributs) ; passer un génome rend la formule, comme avant. Sans cela, un contraste MIXTE
    (un bras isocalorique, l'autre non, même W) passait sur les génomes alors que les corps qui agissent diffèrent."""
    if all(hasattr(genome, a) for a in ("phenotype_hp_bonus", "phenotype_inv_capacity", "phenotype_energy_drain")):
        return {"hp_bonus": float(genome.phenotype_hp_bonus), "inv_capacity": int(genome.phenotype_inv_capacity),
                "energy_drain": float(genome.phenotype_energy_drain)}
    W = np.nan_to_num(np.asarray(genome.W))
    hp = float(np.sum(np.abs(W[0:5]))) * 10.0
    inv = max(3, int(np.sum(np.abs(W[5:10]))))
    organ = getattr(genome, "organ_genes", None)
    mcts = 0.5 if (organ is not None and len(organ) > 0 and bool(organ[0])) else 0.0
    return {"hp_bonus": hp, "inv_capacity": inv, "energy_drain": 1.0 + hp / 100.0 + inv * 0.1 + mcts}


def assert_phenotype_matched(subject, reference, tol=0.0, label="contraste entre sujets"):
    """Générateur E26 — un contraste ENTRE sujets (aveugle vs champion, câblé vs champion, sujet
    amplifié vs sujet) n'est lisible comme un contraste de POLITIQUE que si les deux corps sont
    identiques : sinon la survie compare des métabolismes. `tol` est EXPLICITE (défaut 0 : exact) —
    une tolérance implicite serait une constante fabriquée. Le within-subject (un sujet contre
    lui-même, obs dérangée) n'est PAS concerné : même génome, même corps. Passer des AGENTS juge les corps
    qui AGISSENT (P2.166, cf. `phenotype_of`) ; passer des génomes juge la formule sur W."""
    a, b = phenotype_of(subject), phenotype_of(reference)
    # `tol` borne l'écart de DRAIN (la grandeur métabolique qui agit à chaque tick ; hp_bonus y entre
    # par hp/100). `inv_capacity` est un ENTIER qui gate le craft et le portage : exigé ÉGAL.
    if (abs(float(a["energy_drain"]) - float(b["energy_drain"])) > float(tol)
            or int(a["inv_capacity"]) != int(b["inv_capacity"])):
        raise PhenotypeMismatch(
            f"{label} : les deux sujets n'ont PAS le même corps (classe E26) — "
            f"drain {a['energy_drain']:.4g} vs {b['energy_drain']:.4g}, hp_bonus {a['hp_bonus']:.4g} vs "
            f"{b['hp_bonus']:.4g}, inv_capacity {a['inv_capacity']} vs {b['inv_capacity']} (tol={tol}). "
            "Le monde dérive le corps des lignes 0-9 de W (mamba_agent.py:47-50) : éditer l'entrée édite "
            "le métabolisme. Lester le sujet (ballast_phenotype) ou comparer within-subject.")
    return True


def ballast_phenotype(genome, reference):
    """Rend à `genome` (typiquement un sujet ÉDITÉ : aveuglé) le corps EXACT de `reference`, par un
    canal INERTE sur la politique : la DIAGONALE des nœuds d'entrée. Pourquoi c'est inerte : l'état des
    nœuds d'entrée est écrasé par l'observation à chaque tick AVANT l'excitation
    (`mamba_agent.py:562`, `H[:, :max_I] = x`) et la diagonale ne nourrit jamais l'excitation
    (`W_no_diag`) ; `W[i, i]` pour `i < 10` ne change donc que l'état post-tick d'un nœud d'entrée, que
    personne ne lit — SAUF si une sortie chevauche une entrée (E24, cas du champion HoF) : REFUSÉ.

    Ne peut qu'AJOUTER du corps : si le sujet a déjà plus de corps que la référence, il faudrait
    retirer du poids hors diagonale, c'est-à-dire toucher la politique — REFUSÉ. Exactitude : sur un
    sujet dont les lignes 0-9 sont nulles hors diagonale (aveuglé), le résultat est EXACT (une seule
    entrée non nulle par bloc, aucune erreur d'arrondi) ; sinon l'égalité est VÉRIFIÉE après coup et
    refusée au-delà de 1e-6. Bit-identité sur la politique : `tests/sandbox/test_phenotype_guard.py`."""
    import copy as _copy
    g = _copy.deepcopy(genome)
    N = int(g.num_nodes)
    if int(g.num_inputs) + int(g.num_outputs) > N:
        raise PreflightError(
            f"ballast_phenotype : {g.num_inputs} entrées + {g.num_outputs} sorties dans {N} nœuds — les "
            "sorties CHEVAUCHENT les entrées (classe E24, cf. assert_no_io_overlap) : la diagonale d'un "
            "nœud d'entrée est alors un LOGIT, pas un canal inerte. Aucun lest possible sur ce génome.")
    if N < 10:
        raise PreflightError(f"ballast_phenotype : {N} nœuds < 10, le corps n'est pas défini sur ce génome.")
    ref_org = getattr(reference, "organ_genes", None); sub_org = getattr(g, "organ_genes", None)
    ref_mcts = bool(ref_org is not None and len(ref_org) > 0 and ref_org[0])
    sub_mcts = bool(sub_org is not None and len(sub_org) > 0 and sub_org[0])
    if ref_mcts != sub_mcts:
        raise PreflightError("ballast_phenotype : les organes MCTS diffèrent — le drain d'organe ne se leste pas.")
    Wr = np.nan_to_num(np.asarray(reference.W))
    W = np.nan_to_num(np.asarray(g.W)).copy()
    target = (float(np.sum(np.abs(Wr[0:5]))), float(np.sum(np.abs(Wr[5:10]))))
    current = (float(np.sum(np.abs(W[0:5]))), float(np.sum(np.abs(W[5:10]))))
    for blk, (t, c) in enumerate(zip(target, current)):
        if c > t + 1e-9:
            raise PreflightError(
                f"ballast_phenotype : le sujet a DÉJÀ plus de corps que la référence sur les lignes "
                f"{'0-4' if blk == 0 else '5-9'} (Σ|W| {c:.6g} > {t:.6g}) : il faudrait le réduire, donc "
                "retirer du poids hors diagonale, donc toucher la politique. Refusé — choisir une autre "
                "référence ou lester la référence.")
    for blk, (t, c) in enumerate(zip(target, current)):
        i = 0 if blk == 0 else 5
        d = t - c
        if d > 0.0:
            W[i, i] = W[i, i] + d if W[i, i] >= 0.0 else W[i, i] - d
    g.W = W.astype(g.W.dtype, copy=False)
    got, want = phenotype_of(g), phenotype_of(reference)
    if any(abs(float(got[k]) - float(want[k])) > 1e-6 for k in got):
        raise PreflightError(
            f"ballast_phenotype : lest posé mais corps NON reproduit (obtenu {got}, voulu {want}) — "
            "arrondi flottant sur un sujet non aveuglé ; ne pas publier ce contraste.")
    return g


def assert_control_family(cells, alpha_family=0.05, alpha_cell=None, method="bonferroni",
                          reason=None):
    """Générateur E23 — **une famille de contrôles n'est pas traitée comme une famille.**

    Un contrôle de manipulation appliqué à CHAQUE réplicat (chaque seed, chaque cellule, chaque bras)
    est une FAMILLE de tests. Si son seuil est celui d'un test unique, son taux de fausse alarme est
    celui de la famille — et un dispositif PARFAITEMENT CORRECT échoue régulièrement.

    Aurait attrapé (mesure du 2026-09-07, EVO-011-PREVOL) : le contrôle (i) appliquait une bande fixe
    (0,25 ; 0,75) à une proportion par seed, sur **24 cellules** (2 types × 12 seeds). Calcul exact aux
    n observés, sous un brouillage PARFAIT : **P(au moins une cellule hors bande) = 0,216**. Le premier
    run a donc rendu `INDÉTERMINÉ-HARNAIS` sur un harnais correct. Re-scellé en `-bis` avec Bonferroni
    0,05/24 — et la contrainte que le contrôle sache ENCORE refuser un brouilleur cassé, sans quoi
    corriger une fausse alarme fabrique un contrôle increvable (classe E1).

    L'autre sens du même défaut, le même jour : `run_s2` itérait sa famille de mondes DEUX FOIS, donc
    en itérateur la correction de Holm **disparaissait en silence** — la multiplicité n'était plus
    corrigée du tout. C'est pourquoi cette garde ne demande pas « as-tu corrigé ? » mais « COMBIEN de
    cellules ? » : le nombre est la seule chose que l'auteur sait et que le code ne peut pas deviner.

    Renvoie le seuil PAR CELLULE et la borne de fausse alarme de la famille, à joindre au record.
    `method='none'` reste possible — mais exige une RAISON ÉCRITE, qui sera publiée."""
    n = int(cells)
    if n < 1:
        raise PreflightError("cells doit être >= 1 (une famille vide n'est pas une famille)")
    if method not in _CORRECTIONS:
        raise PreflightError("method=%r inconnue (attendu %s)" % (method, _CORRECTIONS))
    if not (0.0 < float(alpha_family) < 1.0):
        raise PreflightError("alpha_family=%s hors (0, 1)" % (alpha_family,))

    if method == "none":
        if n > 1 and not (isinstance(reason, str) and reason.strip()):
            borne = min(1.0, n * float(alpha_cell if alpha_cell else alpha_family))
            raise PreflightError(
                "famille de %d cellules SANS correction et SANS raison declaree. Classe E23 "
                "(mesuree le 2026-09-07 : un harnais PARFAIT echouait 1 fois sur 5). Le taux de "
                "fausse alarme de la famille vaut ici jusqu'a %.3f. Pour l'assumer, passer "
                "reason='<pourquoi la multiplicite est sans objet ici>' ; la raison sera publiee "
                "avec le design." % (n, borne))
        cell = float(alpha_cell if alpha_cell is not None else alpha_family)
    else:
        cible = float(alpha_family) / n          # Bonferroni ; Holm est PLUS puissant, donc valide
        cell = cible if alpha_cell is None else float(alpha_cell)
        if cell > cible + 1e-12:
            raise PreflightError(
                "seuil par cellule alpha_cell=%.6g TROP LARGE pour une famille de %d cellules a "
                "alpha_family=%s (methode %s exige <= %.6g). Fausse alarme de la famille : jusqu'a "
                "%.3f -- classe E23. Soit corriger le seuil, soit declarer method='none' avec une "
                "raison ecrite." % (cell, n, alpha_family, method, cible, min(1.0, n * cell)))
    return {"cells": n, "alpha_family": float(alpha_family), "alpha_cell": cell,
            "method": method, "reason": (reason if method == "none" else None),
            "fwer_bound": min(1.0, n * cell) if method == "none" else float(alpha_family)}


def declare_design(question, replication_unit, n_independent, links, cost_estimate=None,
                   allow_inferred_reason=None, control_family=None):
    """Force la DÉCLARATION ÉCRITE de ce qu'aucun code ne peut décider : l'unité de réplication, et
    quels maillons sont MESURÉS vs INFÉRÉS. Renvoie un dict à joindre au record.

    `links` : dict {nom_du_maillon: "measured" | "inferred"}.

    Générateur B — Aurait attrapé : `sign_p=1.5e-05` calculé sur **16 AGENTS** partageant trajectoire
    oracle, augmentation DAgger, optimiseur ET mondes (corr inter-agents +0.345) -> n indépendant = 2
    seeds. Écrire « unité = agent » à côté de « les agents partagent l'entraînement » rend le conflit
    visible. (⚠️ L'idiome du projet, lui, réplique correctement sur l'ÈRE/le SEED — j'avais généralisé
    ce défaut local à tout le dépôt avant de devoir me rétracter : déclarer n'exempte pas de vérifier.)

    Générateur D — Aurait attrapé : dans WARM-008 j'ai INFÉRÉ le maillon final (gain de survie) au lieu
    de le mesurer, pour économiser ~7 h. La revue l'a mesuré NUL en 28 min. Une chaîne causale
    transporte son SIGNE, pas son AMPLITUDE : l'effet valait 55 % de la marge sur la population d'origine
    et 2-10 % sur celle du banc. **Règle : réduire le n, jamais supprimer le maillon.**"""
    bad = {k: v for k, v in links.items() if v not in (_MEASURED, _INFERRED)}
    if bad:
        raise PreflightError(f"links : valeurs invalides {bad} (attendu 'measured' ou 'inferred')")
    if int(n_independent) < 1:
        raise PreflightError("n_independent doit être >= 1")
    inferred = [k for k, v in links.items() if v == _INFERRED]
    # ⚠️ PROMOTION E8 (2026-09-02, brainstorm taxonomies M6) : 2 occurrences en `documente`
    # (WARM-008 : maillon final infere, mesure NUL en 28 min ; WARM-002 : seuil importe d'une autre
    # population, mesure FAUX) -- la 3e est interdite par le rituel du registre. L'avertissement seul
    # n'a pas empeche la 2e occurrence : un maillon INFERE leve desormais, sauf RAISON ECRITE
    # (regle « ne pas proxifier : faire DECLARER l'auteur »). La raison est renvoyee dans le design
    # -> elle atterrit dans le record, ou le lecteur peut la juger.
    if inferred and not (isinstance(allow_inferred_reason, str) and allow_inferred_reason.strip()):
        raise PreflightError(
            f"{len(inferred)} maillon(s) INFERE(S) sans raison declaree : {inferred}. Classe E8 "
            "(2 occurrences gravees : WARM-008 maillon nul, WARM-002 seuil faux) -- une chaine "
            "causale transporte son SIGNE, pas son amplitude : reduire le n, jamais supprimer le "
            "maillon. Pour maintenir l'inference, passer allow_inferred_reason='<pourquoi la mesure "
            "est impossible ici et ce qui borne le risque>' ; la raison sera publiee dans le design.")
    # GARDE E23 (2026-09-07) : des qu'il y a PLUS D'UN replicat, tout controle applique a chaque
    # replicat forme une FAMILLE -- et le nombre de cellules est la seule chose que l'auteur sait et
    # que le code ne peut pas deviner. Meme forme que la garde E8 juste au-dessus : on ne proxifie
    # pas, on REFUSE tant que ce n'est pas ecrit. Un run a n=1 n'a pas de famille : rien n'est exige.
    if int(n_independent) > 1 and control_family is None:
        raise PreflightError(
            "n_independent=%d > 1 et AUCUNE famille de controles declaree. Classe E23 : un controle "
            "applique a chaque replicat est une FAMILLE de tests ; a seuil de test unique, son taux "
            "de FAUSSE ALARME est celui de la famille. Mesure du 2026-09-07 (EVO-011) : bande fixe "
            "sur 24 cellules -> un harnais PARFAIT echouait 0.216 du temps, et le premier run a bien "
            "rendu INDETERMINE-HARNAIS. Passer control_family=assert_control_family("
            "cells=<nb de cellules de controle>, alpha_family=0.05) ; si la multiplicite est sans "
            "objet, assert_control_family(cells=1), ou method='none' avec une raison ecrite."
            % int(n_independent))
    if control_family is not None and not (isinstance(control_family, dict)
                                           and "cells" in control_family
                                           and "alpha_cell" in control_family):
        # Une declaration AMBIGUE est refusee en CRIANT, jamais avalee (lecon des cliquets 2026-09-01).
        raise PreflightError(
            "control_family=%r n'est pas une declaration valide : passer le dict rendu par "
            "assert_control_family(...), pas une valeur libre." % (control_family,))
    return {"question": question, "replication_unit": replication_unit,
            "n_independent": int(n_independent), "links": dict(links),
            "inferred_links": inferred, "cost_estimate": cost_estimate,
            "inferred_reason": (allow_inferred_reason if inferred else None),
            "control_family": (dict(control_family) if control_family else None),
            "warning": (f"{len(inferred)} maillon(s) INFÉRÉ(S) : {inferred}. Une chaîne causale "
                        "transporte son signe, pas son amplitude — vérifier que le régime place "
                        "l'effet au-dessus du bruit, ou mesurer à n réduit.") if inferred else None}


def assert_n_per_arm(arm_a, arm_b, max_ratio=1.5, label="bras"):
    """Les deux bras doivent porter des POPULATIONS comparables avant qu'on compare leurs médianes.

    Classe E15 du registre, promue `exécutable` le 2026-09-02. Occurrence fondatrice (EDR-095) : le
    rêve forcé multipliait `n_lived` par **13-16** entre bras ; la survie médiane « chutait de 55 % »
    (sign_p 0.0005, reproduit) alors que sur la cohorte fondatrice APPARIÉE l'effet était ABSENT.
    L'indice — le n ×16 — était publié DANS le record, en « effet secondaire ».

    ⚠️ Aucune garde de borne ne voit ça : aucun bras n'est au plancher ni au plafond. Une médiane est
    robuste aux valeurs extrêmes, PAS à un changement de population — si un bras fait naître 15× plus
    d'agents, sa médiane décrit une AUTRE population, pas le même monde mesuré deux fois."""
    na, nb = len(list(arm_a)), len(list(arm_b))
    if na == 0 or nb == 0:
        raise PreflightError(f"{label} : un bras est VIDE (n_a={na}, n_b={nb}) — rien à comparer.")
    ratio = max(na, nb) / min(na, nb)
    if ratio > max_ratio:
        raise PreflightError(
            f"{label} : populations INCOMPARABLES (n_a={na}, n_b={nb}, ratio {ratio:.1f}x > "
            f"{max_ratio}x). Comparer leurs médianes décrirait deux populations différentes, pas un "
            f"effet — apparier les cohortes (même naissance), ou expliquer le n AVANT le verdict "
            f"(cf. EDR-095, classe E15).")
    return True
