"""Drapeau ISOCALORIQUE de MambaAgent — réintégré de feat/langage-ultime (3bb2cb11, lu à 40ae4ebc), P2.166.

Option C, décidée par robla le 2026-10-13 : allumé, le drapeau porte le CORPS d'une RÉFÉRENCE DÉCLARÉE (un dict aux
clés de `phenotype_of`), gelé ; il ne dérive plus de W, ni à la naissance, ni après `update_phenotype`, `mutate`,
`absorb_knowledge`, ni chez un clone. Éteint (défaut), le corps dérive de W exactement comme avant (E26 :
hp_bonus = 10·Σ|W[0:5]|, inv_capacity = max(3, int(Σ|W[5:10]|)), drain = 1 + hp/100 + 0,1·inv (+0,5 organe MCTS)).
La preuve au bit du chemin éteint sur les MONDES n'est pas ici (simulation sous bail) : elle accompagne le commit.
"""
import copy
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.agents.mamba_agent import MambaAgent  # noqa: E402
from src.seed_ai.mutation import Genome  # noqa: E402
from tools.experiment_preflight import phenotype_of  # noqa: E402

CHAMPION_FICTIF = {"hp_bonus": 758.0, "inv_capacity": 5, "energy_drain": 1.0 + 7.58 + 0.5}


def _corps(agent):
    return (agent.phenotype_hp_bonus, agent.phenotype_inv_capacity, agent.phenotype_energy_drain)


def _formule(agent):
    p = phenotype_of(agent.genome)
    return (p["hp_bonus"], p["inv_capacity"], p["energy_drain"])


def _declare(c):
    return (float(c["hp_bonus"]), int(c["inv_capacity"]), float(c["energy_drain"]))


def _proche(x, y):
    """L'agent fait le produit ×10 en float32 (`float(np.sum(..) * 10.0)`), `phenotype_of` en float64 : ~1e-7 relatif.
    Même tolérance que `tools/evo_runs/s2_bassin_fragility.py` (1e-6 relatif) ; la capacité, entière, est EXACTE."""
    rel = lambda u, v: abs(u - v) / max(abs(v), 1e-12)  # noqa: E731
    return x[1] == y[1] and rel(x[0], y[0]) <= 1e-6 and rel(x[2], y[2]) <= 1e-6


def test_ETEINT_par_defaut_et_le_corps_suit_W_comme_avant():
    np.random.seed(11)
    a = MambaAgent()
    assert a.isocaloric is None
    assert _proche(_corps(a), _formule(a))
    a.genome.W[0:10] *= 7.0                                  # un corps qui DOIT changer avec W
    avant = _corps(a)
    a.update_phenotype()
    assert _proche(_corps(a), _formule(a)) and not _proche(_corps(a), avant)


def test_ETEINT_ne_consomme_aucun_tirage_de_plus_et_False_vaut_eteint():
    """Le drapeau ne tire rien : même graine, même W, même corps, même état du générateur, qu'on le passe ou non.
    `isocaloric=False` (l'API de la version d'origine) reste un drapeau ÉTEINT."""
    np.random.seed(5)
    a = MambaAgent()
    etat_a = np.random.get_state()[1].copy()
    for eteint in (None, False):
        np.random.seed(5)
        b = MambaAgent(isocaloric=eteint)
        assert b.isocaloric is None
        assert np.array_equal(a.genome.W, b.genome.W) and _corps(a) == _corps(b)
        assert np.array_equal(etat_a, np.random.get_state()[1])


def test_True_est_REFUSE_un_corps_se_DECLARE():
    """Option C : pas de corps implicite. Le corps « nu » de la version d'origine reste disponible, DÉCLARÉ."""
    with pytest.raises(ValueError, match="CORPS d'une référence"):
        MambaAgent(isocaloric=True)
    nu = phenotype_of(Genome(np.zeros((172, 172), dtype=np.float32), 59, 108))
    assert nu == {"hp_bonus": 0.0, "inv_capacity": 3, "energy_drain": 1.3}
    assert _corps(MambaAgent(isocaloric=nu)) == (0.0, 3, 1.3)


@pytest.mark.parametrize("corps, motif", [
    ({"hp_bonus": 0.0, "inv_capacity": 3}, "clés manquantes"),
    ({"hp_bonus": 0.0, "inv_capacity": 2, "energy_drain": 1.3}, "inv_capacity"),
    ({"hp_bonus": 0.0, "inv_capacity": 3.5, "energy_drain": 1.3}, "inv_capacity"),
    ({"hp_bonus": float("nan"), "inv_capacity": 3, "energy_drain": 1.3}, "hp_bonus"),
    ({"hp_bonus": -1.0, "inv_capacity": 3, "energy_drain": 1.3}, "hp_bonus"),
    ({"hp_bonus": 0.0, "inv_capacity": 3, "energy_drain": 0.0}, "energy_drain"),
    ({"hp_bonus": 0.0, "inv_capacity": 3, "energy_drain": float("inf")}, "energy_drain"),
])
def test_un_corps_INVALIDE_est_refuse_a_la_construction(corps, motif):
    with pytest.raises(ValueError, match=motif):
        MambaAgent(isocaloric=corps)


def test_ALLUME_le_corps_est_celui_DECLARE_et_ne_depend_plus_de_W():
    np.random.seed(3)
    a = MambaAgent(isocaloric=CHAMPION_FICTIF)
    np.random.seed(4)
    b = MambaAgent(isocaloric=CHAMPION_FICTIF)
    assert not np.array_equal(a.genome.W[0:10], b.genome.W[0:10])
    assert _corps(a) == _corps(b) == _declare(CHAMPION_FICTIF)
    a.genome.W[0:10] = 0.0                                    # « aveuglé »
    b.genome.W[0:10] *= 50.0                                  # amplifié
    a.update_phenotype()
    b.update_phenotype()
    assert _corps(a) == _corps(b) == _declare(CHAMPION_FICTIF)
    # contrôle positif : sans le drapeau, les mêmes éditions séparent les deux corps
    np.random.seed(3)
    c = MambaAgent()
    np.random.seed(4)
    d = MambaAgent()
    c.genome.W[0:10] = 0.0
    d.genome.W[0:10] *= 50.0
    c.update_phenotype()
    d.update_phenotype()
    assert _corps(c) != _corps(d)


def test_ALLUME_le_corps_est_GELE_contre_l_original_et_from_genome():
    corps = dict(CHAMPION_FICTIF)
    a = MambaAgent(isocaloric=corps)
    corps["energy_drain"] = 99.0                              # éditer l'original après coup ne change rien
    assert _corps(a) == _declare(CHAMPION_FICTIF)
    g = Genome(np.random.RandomState(0).uniform(-1, 1, (172, 172)).astype(np.float32), 59, 108)
    a.from_genome(g)                                          # recharge un génome : le corps reste déclaré
    assert _corps(a) == _declare(CHAMPION_FICTIF)
    assert _corps(a) != tuple(phenotype_of(g)[k] for k in ("hp_bonus", "inv_capacity", "energy_drain"))


def test_ALLUME_survit_a_mutate_absorb_et_clone():
    np.random.seed(9)
    a = MambaAgent(isocaloric=CHAMPION_FICTIF)
    ref = _corps(a)
    a.mutate()
    assert _corps(a) == ref
    np.random.seed(10)
    mentor = MambaAgent()
    mentor.genome.W[0:10] *= 30.0
    a.absorb_knowledge(mentor.genome, learning_rate=0.5)
    assert _corps(a) == ref
    enfant = a.clone()
    assert enfant.isocaloric == a.isocaloric and enfant.isocaloric is not a.isocaloric
    assert _corps(enfant) == ref


def test_un_agent_d_avant_le_drapeau_reste_sur_le_chemin_historique():
    """Un agent dépicklé d'avant le drapeau n'a pas l'attribut : `update_phenotype` suit W, sans lever."""
    np.random.seed(2)
    a = MambaAgent()
    del a.__dict__["isocaloric"]
    a.genome.W[0:5] *= 3.0
    a.update_phenotype()
    assert _proche(_corps(a), _formule(a))
    assert copy.copy(a).clone().isocaloric is None
