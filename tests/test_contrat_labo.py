"""docs/CONTRAT_LABO.md : l'exemple de la page est un labo que les outils du dépôt lisent sans problème, et les clés
qu'elle déclare sont celles du parseur."""
import pathlib
import re

import pytest

from tools import consolidate_records as cr
from tools import preregister as pr

PAGE = pathlib.Path(__file__).resolve().parents[1] / "docs" / "CONTRAT_LABO.md"
_BLOCK = re.compile(r"^```(?:markdown|json) (\S+)\n(.+?)^```", re.M | re.S)


@pytest.fixture
def lab(tmp_path):
    for path, text in _BLOCK.findall(PAGE.read_text(encoding="utf-8")):
        f = tmp_path / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    return tmp_path


def test_l_exemple_est_un_labo_sans_probleme(lab):
    records = cr.scan_records(str(lab))
    assert [r["id"] for r in records] == ["EDR-LAB-001", "SDR-G0"]
    assert all(r["linked"] for r in records)
    assert cr.validate_graph(records) == [] and cr.find_duplicate_ids(records) == []
    assert {(e["from"], e["to"]) for e in cr.build_graph(records)["edges"]} == {
        ("SDR-G0", "EDR-LAB-001"), ("EDR-LAB-001", "SDR-G0")}
    assert cr.roadmap_state(records)["G0"]["tested_by"] == ["EDR-LAB-001"]


def test_un_lien_vers_une_fiche_absente_est_signale(lab):
    f = lab / "docs/EDR/LAB-001_transfert.md"
    f.write_text(f.read_text(encoding="utf-8").replace("[SDR-G0]", "[SDR-G9]"), encoding="utf-8")
    assert [p["kind"] for p in cr.validate_graph(cr.scan_records(str(lab)))] == ["broken_link"]


def test_le_sceau_de_l_exemple_est_juste_et_une_retouche_se_voit(lab):
    d = lab / "docs/preregistrations"
    assert pr.verify("LAB-001", _dir=str(d))["threshold"] == 0.5
    f = d / "LAB-001.json"
    f.write_text(f.read_text(encoding="utf-8").replace("0.5", "0.4"), encoding="utf-8")
    with pytest.raises(pr.PreregistrationTampered):
        pr.verify("LAB-001", _dir=str(d))


def test_la_page_declare_toutes_les_cles_de_liens():
    page = PAGE.read_text(encoding="utf-8")
    row = next(line for line in page.splitlines() if line.startswith("| `motivates`"))
    assert re.findall(r"`(\w+)`", row.split("|")[1]) == [
        "motivates", "triggers", "tests", "rediscovered_by", "supersedes", "adopt_for", "grounds"]
    assert set(re.findall(r"`(\w+)`", row.split("|")[1])) == set(cr._LIST_KEYS)
