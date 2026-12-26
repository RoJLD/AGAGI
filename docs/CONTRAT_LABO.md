# Contrat d'un labo : ce qu'un autre labo doit fournir pour prendre la place d'AGAGI

> **Contrat v1.** AGAGI est un labo de recherche empirique. D'autres outils lisent ses résultats sans connaître son
> code : l'importeur du [Brain](https://github.com/RoJLD/brain) (`brain graph import`, format `md-records` v1), et les
> outils du dépôt (`tools/consolidate_records.py`). Ils ne lisent que **des fiches Markdown** et **des règles
> pré-enregistrées**. Un labo qui fournit les deux, comme décrit ici, remplace AGAGI sans que ces lecteurs changent.
> `tests/test_contrat_labo.py` exécute l'exemple de cette page contre les outils du dépôt.

Ce qui n'est **pas** dans le contrat : le langage, les simulations, les backends, les tableaux de bord, la façon de
lancer un run. Un labo humide qui tient ses fiches convient autant qu'un simulateur.

## 1. Les fiches

Un dépôt git, lisible par clone, avec un dossier par type de fiche. Chaque fiche est un fichier `*.md`, directement dans
son dossier, qui s'ouvre par un en-tête YAML.

| Type | Dossier | Ce qu'elle porte |
|---|---|---|
| `SDR` | `docs/SDR` | une question du programme, avec sa porte (`gate`) |
| `ADR` | `docs/ADR` | une décision prise à cause d'un résultat |
| `EDR` | `docs/EDR` | une expérience : sa question, sa méthode, son verdict |
| `REF` | `docs/REF` | un point d'ancrage : littérature, méthode, registre |

L'en-tête :

| Clé | Obligatoire | Règle |
|---|---|---|
| `id` | oui | unique dans tout le labo, **jamais réutilisé ni renommé** : les autres fiches et les lecteurs le citent |
| `type` | oui | `SDR`, `ADR`, `EDR` ou `REF` |
| `title` | oui | une phrase ; entre guillemets si elle contient « : » |
| `status` | oui (sauf `REF`) | voir plus bas |
| `gate` | oui pour `SDR` ; conseillé ailleurs | la porte : `G0` à `G4` ici, d'autres noms ailleurs. Une seule `SDR` par porte. `foundational` : hors porte |
| `verdict` | oui pour une `EDR` conclue | le résultat en un mot ou une phrase, **négatif compris** |
| `motivates`, `triggers`, `tests`, `rediscovered_by`, `supersedes`, `adopt_for`, `grounds` | non | une liste d'ids qui existent : chacun est un lien du graphe |

- **Statuts.** `open` : question ouverte. `active` : en cours. `accepted` ou `validated` : conclue. `retracted` :
  retirée, la fiche reste. `legacy` : d'avant la convention. Un lecteur garde un statut inconnu tel quel.
- **Une clé inconnue n'est jamais une erreur** : un lecteur la garde ou l'ignore. Ajouter une clé ne change donc pas la
  version du contrat. En retirer une, la renommer ou changer son sens, si.
- **Une fiche ne s'efface pas.** Un résultat corrigé donne une nouvelle fiche ; l'ancienne passe à `retracted` ou est
  citée par `supersedes`.

Exemple, le plus petit labo valide :

```markdown docs/SDR/G0_transfert.md
---
id: SDR-G0
type: SDR
title: Une compétence apprise dans un monde sert-elle dans un autre
status: open
gate: G0
motivates: [EDR-LAB-001]
---
```

```markdown docs/EDR/LAB-001_transfert.md
---
id: EDR-LAB-001
type: EDR
title: Transfert du monde A vers le monde B, 12 graines
status: accepted
gate: G0
tests: [SDR-G0]
verdict: PAS_DE_TRANSFERT
---
```

## 2. Les règles pré-enregistrées

Avant de lancer un run coûteux, le labo écrit la règle qui lira son résultat, dans `docs/preregistrations/<nom>.json` :

```json docs/preregistrations/LAB-001.json
{
  "name": "LAB-001",
  "rule": {
    "claim": "transfert de A vers B",
    "design": "12 graines, l'unité de réplication est la graine",
    "threshold": 0.5
  },
  "seal": "680daf1211ee478e6a18289b4a78990fc9637bcd151790a23118c0196e77b81c"
}
```

- `rule` : libre, mais elle dit au moins **la grandeur mesurée, le seuil et l'unité de réplication**.
- `seal` : le SHA-256, en hexadécimal, de `rule` écrite en JSON UTF-8, clés triées, sans échappement des accents,
  séparateurs `", "` et `": "`. Un autre langage le recalcule à l'octet près.
- Une règle déjà enregistrée **ne se modifie pas** : une règle différente prend un nouveau nom (`LAB-001-bis`) et
  l'ancienne reste.
- Le sceau prouve que la règle n'a pas changé depuis, **pas** qu'elle date d'avant le run : c'est l'historique git qui
  le montre. La règle est donc commitée avant le run.

Ici, `tools/preregister.py` écrit (`preregister`) et vérifie (`verify`).

## 3. Ce que le labo garantit

Aucun lecteur ne peut le vérifier depuis les fiches ; le labo s'y engage.

1. **Un résultat négatif ou retiré est publié** au même titre qu'un positif.
2. **Une conclusion dit son unité de réplication** et son nombre de répétitions.
3. **Un instrument est confronté à une réponse connue** avant de servir à conclure, ou la fiche dit qu'il ne l'a pas
   été. AGAGI ne tient pas encore ce point partout : `tools/check_instrument_calibration.py` gèle la dette existante et
   refuse qu'elle grandisse.
4. **Un résultat est reproductible** : la fiche nomme le commit, les graines et la commande.

## 4. Brancher un autre labo

1. Vérifier les fiches. Avec les outils de ce dépôt : `python tools/consolidate_records.py --root <labo>` ; zéro
   problème attendu (liens cassés, porte validée sans expérience validée).
2. Le déclarer chez le lecteur. Pour le Brain, un adaptateur `md-records` v1 dans `config.json` nomme le dossier du
   labo (`select.from`), ses dossiers de fiches (`dirs`) et ses clés de liens (`links`) ; voir
   [la page de l'importeur](https://github.com/RoJLD/brain/blob/main/packages/brain/docs/graph-import.md). Des noms de
   dossiers ou de types différents s'y déclarent : ceux du §1 sont ceux d'AGAGI, pas une obligation pour ce lecteur.
3. Lire à blanc avant d'écrire : `brain graph import <adaptateur> --from <labo> --dry-run`. Le rapport liste les
   fiches sans id, les ids en double et les liens qui ne mènent nulle part.

Le lecteur ouvre les fiches en lecture seule et n'écrit rien dans le labo.

## 5. Version

Ce contrat est en **v1**. Une v2 n'arrive que si une clé du §1 ou le calcul du sceau change de sens, et cette page dit
alors comment lire les fiches v1.
