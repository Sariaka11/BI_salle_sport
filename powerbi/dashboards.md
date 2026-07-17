# Spécification des dashboards Power BI

6 pages. Chacune répond à **une question métier**, pas « affichons ce qu'on a ».
Règle de conception : en haut les cartes KPI (le quoi), au milieu les graphiques
(le pourquoi), en bas le détail (le qui/où).

---

## Page 0 — Modèle de données (à faire AVANT tout visuel)

Dans la vue **Modèle**, vérifie ces relations (Power BI en devine une partie, mais
contrôle-les une par une — sens de la flèche compris) :

| De (plusieurs) | Vers (un) | Cardinalité | Filtre |
|---|---|---|---|
| fait_seance[date_key] | dim_temps[date_key] | * → 1 | Unique |
| fait_seance[id_salle] | dim_salle[id_salle] | * → 1 | Unique |
| fait_seance[id_client] | dim_client[id_client] | * → 1 | Unique |
| fait_seance[id_coach] | dim_coach[id_coach] | * → 1 | Unique |
| fait_seance[id_equipement] | dim_equipement[id_equipement] | * → 1 | Unique |
| fait_seance[type_abonnement] | dim_type_abonnement[type_abonnement] | * → 1 | Unique |
| fait_abonnement[id_client] | dim_client[id_client] | * → 1 | Unique |
| fait_abonnement[date_key_debut] | dim_temps[date_key] | * → 1 | **Active** |
| fait_abonnement[type_abonnement] | dim_type_abonnement[type_abonnement] | * → 1 | Unique |

⚠️ `fait_abonnement[date_key_fin]` créerait une **2e relation vers dim_temps** :
Power BI la rendra automatiquement **inactive** (trait pointillé). Laisse-la inactive.
Pour l'utiliser ponctuellement : `CALCULATE([...], USERELATIONSHIP(fait_abonnement[date_key_fin], dim_temps[date_key]))`.

Puis : `dim_temps` → **Marquer comme table de dates** → colonne `date`.

**Segments communs à toutes les pages** (à synchroniser via `Affichage > Synchroniser les segments`) :
`dim_temps[annee]`, `dim_temps[nom_mois]`, `dim_salle[ville]`, `dim_salle[nom_salle]`, `fait_seance[type_seance]`.

---

## Page 1 — Vue d'ensemble (Direction)
**Question : est-ce que ça va, oui ou non ?**

| Zone | Visuel | Champs |
|---|---|---|
| Bandeau KPI | 6 cartes | `CA Total (MGA)`, `Nb Séances`, `Nb Clients Actifs`, `Taux d'Occupation Pondéré %`, `Taux de Présence %`, `Note Moyenne` |
| Centre gauche | Courbe | Axe `dim_temps[annee_mois]` · Valeurs `CA Total (MGA)` et `CA Total N-1` |
| Centre droit | Carte géographique (ou Treemap si la géo ne résout pas les villes malgaches) | `dim_salle[ville]` · Taille `Nb Séances` · Couleur `Taux d'Occupation Pondéré %` |
| Bas gauche | Histogramme groupé | Axe `dim_salle[nom_salle]` · Valeur `CA Total (MGA)` |
| Bas droit | Jauge | `Taux d'Occupation Pondéré %` · Cible 0,75 |

---

## Page 2 — Fréquentation & Occupation
**Question : quand mes salles sont-elles vides, et lesquelles ?**

| Visuel | Configuration |
|---|---|
| **Matrice thermique** (le visuel clé) | Lignes `dim_temps[nom_jour]` (trié par `num_jour_semaine`) · Colonnes `fait_seance[plage_horaire]` · Valeur `Taux d'Occupation Pondéré %` · Mise en forme conditionnelle : dégradé rouge→vert |
| Barres horizontales | `dim_salle[nom_salle]` · `Taux d'Occupation Pondéré %` · ligne de référence à 75 % |
| Courbe | `dim_temps[annee_mois]` · `Nb Séances` + `Moyenne Mobile 3 Mois` |
| Camembert / anneau | `fait_seance[type_seance]` · `Nb Séances` |
| Barres empilées | `dim_temps[saison]` · `Nb Séances` par `fait_seance[type_seance]` |
| Cartes | `Places Perdues`, `Manque à Gagner (MGA)`, `Séances par Client` |

👉 **Action attendue** : identifier les créneaux creux et y placer des cours collectifs
ou des tarifs réduits (« happy hours »).

---

## Page 3 — Revenus & Abonnements
**Question : d'où vient l'argent, et lequel n'est jamais encaissé ?**

| Visuel | Configuration |
|---|---|
| Cartes | `CA Total (MGA)`, `CA Abonnements (MGA)`, `CA Séances (MGA)`, `ARPU`, `Croissance CA %` |
| Graphique en cascade | Catégorie `fait_abonnement[type_abonnement]` · Valeur `CA Abonnements (MGA)` |
| Barres empilées 100 % | Axe `dim_temps[annee_mois]` · Légende `fait_seance[statut_paiement]` · Valeur `Nb Séances` |
| Anneau | `fait_seance[mode_paiement]` · `Nb Séances` |
| Cartes rouges | `CA à Risque`, `Taux d'Impayés %`, `Taux de Remboursement %` |
| Tableau | `dim_type_abonnement[type_abonnement]`, `Nb Contrats`, `Panier Moyen Contrat`, `Taux de Churn %`, `CA Abonnements (MGA)` |
| Courbe | `dim_temps[annee_mois]` · `CA Cumulé (YTD)` |

👉 **Action attendue** : relancer les impayés et pousser le mix vers les abonnements
longs (meilleur `Panier Moyen Contrat`).

---

## Page 4 — Clients & Santé
**Question : à qui je parle, et qu'est-ce qu'ils viennent chercher ?**

| Visuel | Configuration |
|---|---|
| Cartes | `Nb Clients`, `Taux de Fidélisation %`, `IMC Moyen`, `% Clients en Surpoids ou Obésité` |
| Pyramide des âges | Barres horizontales · Axe `dim_client[tranche_age]` · Légende `dim_client[genre_client]` |
| Barres | `dim_client[objectif_client]` · `Nb Clients` |
| Anneau | `dim_client[categorie_imc]` · `Nb Clients` |
| Nuage de points | X `dim_client[imc]` · Y `Calories Moyennes / Séance` · Taille `Nb Séances` · Légende `dim_client[objectif_client]` |
| Matrice | Lignes `dim_client[objectif_client]` · Colonnes `fait_seance[type_seance]` · Valeur `Nb Séances` |
| Entonnoir | `dim_client[statut_abonnement_actuel]` · `Nb Clients` |

👉 **Action attendue** : vérifier que les clients « Perte de poids » suivent bien du
cardio/HIIT ; sinon, le programme de coaching est mal orienté.

---

## Page 5 — Coachs, Satisfaction & Équipements
**Question : le coaching et l'entretien du matériel rapportent-ils quelque chose ?**

| Visuel | Configuration |
|---|---|
| Cartes | `Note Moyenne`, `Score Satisfaction Net`, `Impact Coach sur Note`, `Taux de Couverture Coach %` |
| Barres comparées | Axe `dim_coach[est_coach_reel]` · Valeurs `Note Moyenne` et `Taux de Présence %` |
| Barres | `dim_coach[specialite_coach]` · `Nb Séances` et `Note Moyenne` |
| Barres empilées 100 % | Axe `dim_salle[nom_salle]` · Légende `fait_seance[satisfaction_client]` |
| Matrice + mise en forme conditionnelle | Lignes `dim_equipement[equipement]` · Colonnes `fait_seance[etat_equipement]` · Valeur `Nb Séances` |
| Cartes | `% Équipement Dégradé`, `Coût de la Vétusté (points de note)` |
| Tableau (top/flop) | `dim_coach[id_coach]`, `Nb Séances`, `Note Moyenne` — filtre Top 10 par `Note Moyenne` |

👉 **Action attendue** : si `Coût de la Vétusté` est significatif, le budget maintenance
se justifie tout seul auprès de la direction.

---

## Page 6 — Qualité des données (la page qui fait la différence en soutenance)

| Visuel | Configuration |
|---|---|
| Cartes | `Score de Fiabilité %`, `Taux d'Anomalie %`, `Lignes Corrigées par l'ETL` |
| Barres horizontales | Table `journal_qualite` · Axe `controle` · Valeur `nb_lignes_touchees` |
| Tableau | `journal_qualite[controle]`, `[nb_lignes_touchees]`, `[action]`, `[date_execution]` |
| Barres | `fait_seance[type_seance]` · `Taux d'Anomalie %` (les anomalies sont-elles concentrées quelque part ?) |

👉 **Le message** : « Voici ce que la source contenait de faux, voici ce que j'ai corrigé,
et voici pourquoi vous pouvez faire confiance aux 5 pages précédentes. »

---

## Finitions qui font gagner des points

1. **Info-bulles personnalisées** : crée une page taille « Info-bulle », coche
   `Format de page > Informations sur l'outil`, puis assigne-la à un visuel.
2. **Extraction (drill-through)** : page de détail filtrée sur `dim_salle[nom_salle]`
   → clic droit sur une salle → « Explorer les données ».
3. **Signets + boutons** : pour basculer entre « Vue CA » et « Vue Volume » sur un même visuel.
4. **Questions & Réponses** : ajoute le visuel Q&A sur la page 1, avec des synonymes
   (« chiffre d'affaires » → `CA Total (MGA)`).
5. **Thème** : `Affichage > Thèmes` → un thème sobre, 2 couleurs d'accent maximum.
