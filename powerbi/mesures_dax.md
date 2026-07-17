# Mesures DAX — Projet BI Salles de sport

> **Où les mettre ?** Crée d'abord une table vide dédiée :
> `Accueil > Entrer des données` → nomme-la `_Mesures` → supprime la colonne → OK.
> Toutes les mesures ci-dessous se rangent dedans. C'est la convention pro :
> le modèle reste lisible, les mesures ne sont pas noyées dans les tables de faits.

> **Avant tout** : sélectionne `dim_temps` → `Outils de table` → **Marquer comme table de dates**
> (colonne `date`). Sans ça, aucune fonction de Time Intelligence (`SAMEPERIODLASTYEAR`,
> `TOTALYTD`…) ne fonctionnera correctement.

---

## 1. Activité et fréquentation

```dax
Nb Séances = COUNTROWS(fait_seance)

Nb Séances Présentes =
CALCULATE([Nb Séances], fait_seance[est_present] = TRUE())

Nb Absences = [Nb Séances] - [Nb Séances Présentes]

Taux de Présence % =
DIVIDE([Nb Séances Présentes], [Nb Séances])

Taux d'Absence % = 1 - [Taux de Présence %]

Taux d'Absence Justifiée % =
DIVIDE(
    CALCULATE([Nb Séances], fait_seance[absent_justifie] = "Oui"),
    [Nb Absences]
)

Nb Clients Actifs = DISTINCTCOUNT(fait_seance[id_client])

Nb Salles = DISTINCTCOUNT(fait_seance[id_salle])

Durée Moyenne (min) = AVERAGE(fait_seance[duree_minutes])

Heures d'Entraînement = DIVIDE(SUM(fait_seance[duree_minutes]), 60)

Séances par Client = DIVIDE([Nb Séances], [Nb Clients Actifs])
```

## 2. Occupation des salles

```dax
-- Moyenne SIMPLE des taux (chaque séance pèse pareil)
Taux d'Occupation Moyen % = AVERAGE(fait_seance[taux_occupation]) / 100

-- Taux PONDÉRÉ : le vrai remplissage global. À privilégier pour la direction,
-- car une grande salle à 50 % ne pèse pas comme une petite salle à 50 %.
Taux d'Occupation Pondéré % =
DIVIDE(
    SUM(fait_seance[nombre_participants]),
    SUM(fait_seance[capacite_salle])
)

Pic d'Occupation % = MAX(fait_seance[taux_occupation]) / 100

Places Perdues = SUM(fait_seance[places_libres])

-- Manque à gagner théorique si les places vides avaient été vendues au tarif séance
Manque à Gagner (MGA) = [Places Perdues] * 5000

Salles Sous-Occupées =
CALCULATE([Nb Séances], FILTER(fait_seance, fait_seance[taux_occupation] < 30))
```

## 3. Revenus  ⚠️ LA MESURE LA PLUS PIÉGEUSE DU PROJET

```dax
-- Revenu du "pay-per-use" : facturé à chaque séance.
CA Séances (MGA) = SUM(fait_seance[revenu_seance])

-- Revenu des abonnements : facturé UNE FOIS PAR CONTRAT.
-- Il vient de fait_abonnement, JAMAIS de fait_seance : dans le CSV d'origine,
-- cout_abonnement est répété sur chacune des séances du client. Le sommer
-- depuis fait_seance multiplierait le CA par le nombre de séances. Piège classique.
CA Abonnements (MGA) = SUM(fait_abonnement[cout_abonnement])

CA Total (MGA) = [CA Séances (MGA)] + [CA Abonnements (MGA)]

Nb Contrats = COUNTROWS(fait_abonnement)

Panier Moyen Contrat = DIVIDE([CA Abonnements (MGA)], [Nb Contrats])

-- ARPU : revenu moyen par client
ARPU = DIVIDE([CA Total (MGA)], [Nb Clients Actifs])

CA Encaissé =
CALCULATE([CA Séances (MGA)], fait_seance[statut_paiement] = "Payé")

CA à Risque =
CALCULATE(
    [CA Séances (MGA)],
    fait_seance[statut_paiement] IN {"En retard", "En attente"}
)

Taux de Recouvrement % =
DIVIDE(
    CALCULATE([Nb Séances], fait_seance[est_paye] = TRUE()),
    [Nb Séances]
)

Taux d'Impayés % =
DIVIDE(
    CALCULATE([Nb Séances], fait_seance[statut_paiement] IN {"En retard", "En attente", "Annulé"}),
    [Nb Séances]
)

Taux de Remboursement % =
DIVIDE(
    CALCULATE([Nb Séances], fait_seance[statut_paiement] = "Remboursé"),
    [Nb Séances]
)
```

## 4. Évolution dans le temps (Time Intelligence)

```dax
CA Total N-1 =
CALCULATE([CA Total (MGA)], SAMEPERIODLASTYEAR(dim_temps[date]))

Croissance CA % =
DIVIDE([CA Total (MGA)] - [CA Total N-1], [CA Total N-1])

CA Cumulé (YTD) =
TOTALYTD([CA Total (MGA)], dim_temps[date])

Séances N-1 =
CALCULATE([Nb Séances], SAMEPERIODLASTYEAR(dim_temps[date]))

Évolution Séances % =
DIVIDE([Nb Séances] - [Séances N-1], [Séances N-1])

Séances 12 Mois Glissants =
CALCULATE(
    [Nb Séances],
    DATESINPERIOD(dim_temps[date], MAX(dim_temps[date]), -12, MONTH)
)

Moyenne Mobile 3 Mois =
AVERAGEX(
    DATESINPERIOD(dim_temps[date], MAX(dim_temps[date]), -3, MONTH),
    [Nb Séances]
)
```

## 5. Satisfaction

```dax
Note Moyenne = AVERAGE(fait_seance[note_satisfaction])

Nb Avis = COUNT(fait_seance[note_satisfaction])

% Satisfaits =
DIVIDE(
    CALCULATE([Nb Séances], fait_seance[satisfaction_client] IN {"Satisfait", "Très satisfait"}),
    CALCULATE([Nb Séances], NOT ISBLANK(fait_seance[satisfaction_client]))
)

% Insatisfaits =
DIVIDE(
    CALCULATE([Nb Séances], fait_seance[satisfaction_client] IN {"Insatisfait", "Très insatisfait"}),
    CALCULATE([Nb Séances], NOT ISBLANK(fait_seance[satisfaction_client]))
)

-- Score net, dans l'esprit du NPS : promoteurs - détracteurs
Score Satisfaction Net = [% Satisfaits] - [% Insatisfaits]

Note Moyenne Avec Coach =
CALCULATE([Note Moyenne], dim_coach[est_coach_reel] = TRUE())

Note Moyenne Sans Coach =
CALCULATE([Note Moyenne], dim_coach[est_coach_reel] = FALSE())

-- LA mesure qui justifie (ou non) le budget coaching
Impact Coach sur Note = [Note Moyenne Avec Coach] - [Note Moyenne Sans Coach]
```

## 6. Clients, rétention et churn

```dax
Nb Clients = DISTINCTCOUNT(dim_client[id_client])

Clients Abonnement Actif =
CALCULATE([Nb Clients], dim_client[statut_abonnement_actuel] = "Actif")

Taux de Churn % =
DIVIDE(
    CALCULATE([Nb Contrats], fait_abonnement[statut_abonnement] = "Expiré"),
    [Nb Contrats]
)

Taux d'Abonnements Actifs % =
DIVIDE(
    CALCULATE([Nb Contrats], fait_abonnement[statut_abonnement] = "Actif"),
    [Nb Contrats]
)

-- Clients revenus au moins une 2e fois
Clients Fidèles =
COUNTROWS(
    FILTER(
        VALUES(fait_seance[id_client]),
        CALCULATE([Nb Séances]) >= 2
    )
)

Taux de Fidélisation % = DIVIDE([Clients Fidèles], [Nb Clients Actifs])

-- Clients dont c'est la 1re séance sur la période affichée
Nouveaux Clients =
VAR PeriodeActuelle = VALUES(dim_temps[date])
VAR ClientsAvant =
    CALCULATETABLE(
        VALUES(fait_seance[id_client]),
        FILTER(ALL(dim_temps), dim_temps[date] < MIN(dim_temps[date]))
    )
RETURN
    COUNTROWS(EXCEPT(VALUES(fait_seance[id_client]), ClientsAvant))
```

## 7. Santé et performance sportive

```dax
Calories Totales = SUM(fait_seance[calories_brulees])

Calories Moyennes / Séance = AVERAGE(fait_seance[calories_brulees])

Intensité (kcal/min) = AVERAGE(fait_seance[calories_par_minute])

IMC Moyen = AVERAGE(dim_client[imc])

% Clients en Surpoids ou Obésité =
DIVIDE(
    CALCULATE(
        [Nb Clients],
        dim_client[categorie_imc] IN {"Surpoids", "Obésité modérée", "Obésité sévère"}
    ),
    [Nb Clients]
)
```

## 8. Coachs et équipements

```dax
Nb Coachs = CALCULATE(DISTINCTCOUNT(dim_coach[id_coach]), dim_coach[est_coach_reel] = TRUE())

Taux de Couverture Coach % =
DIVIDE(
    CALCULATE([Nb Séances], dim_coach[est_coach_reel] = TRUE()),
    [Nb Séances]
)

Séances par Coach =
DIVIDE(
    CALCULATE([Nb Séances], dim_coach[est_coach_reel] = TRUE()),
    [Nb Coachs]
)

% Équipement Dégradé =
DIVIDE(
    CALCULATE([Nb Séances], fait_seance[etat_equipement] IN {"Mauvais", "En réparation"}),
    [Nb Séances]
)

Note Moyenne sur Équipement Dégradé =
CALCULATE([Note Moyenne], fait_seance[etat_equipement] IN {"Mauvais", "En réparation"})

Note Moyenne sur Équipement Sain =
CALCULATE([Note Moyenne], fait_seance[etat_equipement] IN {"Excellent", "Bon"})

Coût de la Vétusté (points de note) =
[Note Moyenne sur Équipement Sain] - [Note Moyenne sur Équipement Dégradé]
```

## 9. Qualité des données

```dax
Taux d'Anomalie % =
DIVIDE(CALCULATE([Nb Séances], fait_seance[anomalie] = TRUE()), [Nb Séances])

Lignes Corrigées par l'ETL =
CALCULATE(
    [Nb Séances],
    FILTER(
        fait_seance,
        fait_seance[flag_heure_fin_corrigee] || fait_seance[flag_note_invalide]
            || fait_seance[flag_duree_corrigee] || fait_seance[flag_taux_recalcule]
    )
)

Score de Fiabilité % = 1 - DIVIDE([Lignes Corrigées par l'ETL], [Nb Séances])
```

## 10. Mise en forme conditionnelle (à coller dans « Format par > Champ »)

```dax
Couleur Occupation =
SWITCH(
    TRUE(),
    [Taux d'Occupation Pondéré %] >= 0.75, "#2E7D32",   -- vert : salle rentable
    [Taux d'Occupation Pondéré %] >= 0.50, "#F9A825",   -- ambre : à surveiller
    "#C62828"                                            -- rouge : sous-exploitée
)

Indicateur Churn =
SWITCH(
    TRUE(),
    [Taux de Churn %] <= 0.20, "▲ Sous contrôle",
    [Taux de Churn %] <= 0.40, "● À surveiller",
    "▼ Critique"
)
```
