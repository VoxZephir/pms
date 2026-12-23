---
name: due-diligence
description: Refaire la due diligence de RSST (le fonds peut-il fermer ?) — taille, entrées et sorties, émetteur, équipe, structure, porteurs, frais — et mettre à jour le panneau « RSST peut-il fermer ? » d'Épargne. À utiliser quand l'utilisateur demande de vérifier le fonds, son risque de fermeture ou sa due diligence, ou quand le panneau dit qu'un rapport ou un dépôt est à relire.
---

# Refaire la due diligence de RSST

Le raisonnement : `docs/epargne.md`, « RSST peut-il fermer ? ». Deux moitiés.

## 1. Ce qui se lit seul

```bash
.venv/Scripts/python -m pms --fund
```

Taille et parts des huit fonds, page de RSST, suppléments déposés à la SEC. Dire ce qui a
bougé depuis la lecture d'avant (`data/fund.json`, un point par jour) et toute ligne « ! ».

## 2. Ce qui se lit dans les documents

Les constantes de `src/pms/fund.py` : `CHECKED`, `HISTORY`, `FAMILY_BEFORE`, `SOURCES`, et les
textes de `_answers`. Relire chaque document, et comparer à ce que le texte dit aujourd'hui :

| Document (`https://www.returnstackedetfs.com/wp-content/uploads/pdf/…`) | Ce qu'on y cherche |
|---|---|
| `return-PRO.pdf` (prospectus, fin avril) | gérants, « Fund Sponsors », frais, actifs de Tidal, Newfound et ReSolve |
| `return-SAI.pdf` | parts détenues par chaque gérant, « Principal Holders », dépositaire, auditeur |
| rapport annuel (31.01, paru en avril) et semestriel (31.07, paru en octobre) | actif net, parts, souscriptions et rachats de RSST, marge déposée chez les courtiers |
| commentaire trimestriel | tableau des actifs de toute la gamme (`FAMILY_BEFORE`) |

Les noms de fichiers datés changent : les prendre sur la page du fonds. `www.sec.gov` refuse
les lectures automatiques (403) : ne pas contourner, l'émetteur publie les mêmes documents.

Puis chercher sur le web, avec leur date : fermeture ou fusion d'un fonds Return Stacked,
départ d'un gérant, changement chez Tidal, procédure ou litige, et la dernière statistique
sur la taille des ETF fermés (`THRESHOLD`).

## 3. Écrire et rendre compte

- Un fait n'entre dans `fund.py` qu'avec un document dans `SOURCES`. Ce qu'on n'a pas trouvé
  va dans `UNKNOWN`, sans supposition.
- Avancer `CHECKED` seulement si tous les documents ont été relus : il efface les alertes
  de dépôts plus anciens.
- `pytest tests/test_fund.py`, puis commit et push comme d'habitude.
- Réponse : le verdict en une phrase, ce qui a changé depuis la dernière fois, les points
  faibles, ce qui n'a pas pu être vérifié, les liens. Des faits, pas un conseil d'achat ou de vente.
