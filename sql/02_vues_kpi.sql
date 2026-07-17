-- =============================================================================
-- 02_vues_kpi.sql — Vues d'analyse
-- Deux usages :
--   1) VALIDER les KPI en SQL avant de les recoder en DAX (tu compares les chiffres) ;
--   2) fournir à Power BI des agrégats prêts à l'emploi si le volume grossit.
-- =============================================================================
SET search_path TO dw;

-- 1. Table de faits « à plat », prête pour l'analyse ad hoc ---------------------
CREATE OR REPLACE VIEW v_seances_completes AS
SELECT f.id_seance, t.date, t.annee, t.nom_mois, t.annee_mois, t.nom_jour, t.est_weekend,
       t.saison, f.plage_horaire, f.heure_debut, f.heure_fin,
       s.nom_salle, s.ville, s.region, s.type_salle,
       c.genre_client, c.tranche_age, c.objectif_client, c.categorie_imc, c.imc,
       co.specialite_coach, co.est_coach_reel,
       e.equipement, e.famille_equipement, f.etat_equipement,
       f.type_seance, f.niveau_difficulte, f.type_abonnement,
       f.presence, f.est_present, f.absent_justifie, f.motif_absence,
       f.duree_minutes, f.calories_brulees, f.nombre_participants, f.capacite_salle,
       f.taux_occupation, f.revenu_seance, f.note_satisfaction, f.satisfaction_client,
       f.mode_paiement, f.statut_paiement, f.est_paye
FROM fait_seance f
JOIN dim_temps  t  ON t.date_key  = f.date_key
JOIN dim_salle  s  ON s.id_salle  = f.id_salle
JOIN dim_client c  ON c.id_client = f.id_client
JOIN dim_coach  co ON co.id_coach = f.id_coach
LEFT JOIN dim_equipement e ON e.id_equipement = f.id_equipement;

-- 2. KPI globaux : la carte de score de la direction ----------------------------
CREATE OR REPLACE VIEW v_kpi_global AS
SELECT count(*)                                                          AS nb_seances,
       count(DISTINCT id_client)                                         AS nb_clients_uniques,
       round(100.0 * count(*) FILTER (WHERE est_present) / count(*), 1)  AS taux_presence_pct,
       round(avg(taux_occupation), 1)                                    AS taux_occupation_moyen_pct,
       round(avg(duree_minutes), 1)                                      AS duree_moyenne_min,
       round(sum(duree_minutes) / 60.0, 0)                               AS total_heures_entrainement,
       round(avg(note_satisfaction), 2)                                  AS note_satisfaction_moyenne,
       round(100.0 * count(*) FILTER (WHERE satisfaction_client IN ('Satisfait','Très satisfait'))
             / nullif(count(*) FILTER (WHERE satisfaction_client IS NOT NULL), 0), 1) AS taux_satisfaction_pct,
       sum(revenu_seance)                                                AS ca_seances_mga,
       round(100.0 * count(*) FILTER (WHERE est_paye) / count(*), 1)     AS taux_paiement_pct,
       round(100.0 * count(*) FILTER (WHERE anomalie) / count(*), 2)     AS taux_anomalie_pct
FROM fait_seance;

-- 3. Performance par salle : le classement qui fait agir -------------------------
CREATE OR REPLACE VIEW v_kpi_salle AS
SELECT s.id_salle, s.nom_salle, s.ville, s.region, s.type_salle, s.capacite_salle,
       count(*)                                                            AS nb_seances,
       count(DISTINCT f.id_client)                                         AS nb_clients,
       round(avg(f.taux_occupation), 1)                                    AS taux_occupation_moyen,
       max(f.taux_occupation)                                              AS pic_occupation,
       round(100.0 * count(*) FILTER (WHERE f.est_present) / count(*), 1)  AS taux_presence,
       round(avg(f.note_satisfaction), 2)                                  AS note_moyenne,
       sum(f.revenu_seance)                                                AS ca_seances,
       round(100.0 * count(*) FILTER (WHERE f.etat_equipement IN ('Mauvais','En réparation'))
             / count(*), 1)                                                AS pct_equipement_degrade
FROM fait_seance f JOIN dim_salle s ON s.id_salle = f.id_salle
GROUP BY 1,2,3,4,5,6 ORDER BY nb_seances DESC;

-- 4. Revenus : la SEULE source de vérité du chiffre d'affaires -------------------
-- On additionne deux flux distincts, chacun à SON grain :
--   - abonnements : 1 fois par contrat  (fait_abonnement)
--   - à la séance : 1 fois par séance   (fait_seance.revenu_seance)
CREATE OR REPLACE VIEW v_kpi_revenus_mensuel AS
WITH abo AS (
    SELECT t.annee_mois, sum(a.cout_abonnement) AS ca_abonnements, count(*) AS nb_contrats
    FROM fait_abonnement a JOIN dim_temps t ON t.date_key = a.date_key_debut
    GROUP BY 1),
sea AS (
    SELECT t.annee_mois, sum(f.revenu_seance) AS ca_seances, count(*) AS nb_seances
    FROM fait_seance f JOIN dim_temps t ON t.date_key = f.date_key
    GROUP BY 1)
SELECT coalesce(abo.annee_mois, sea.annee_mois)                      AS annee_mois,
       coalesce(abo.ca_abonnements, 0)                               AS ca_abonnements,
       coalesce(sea.ca_seances, 0)                                   AS ca_seances,
       coalesce(abo.ca_abonnements, 0) + coalesce(sea.ca_seances, 0) AS ca_total,
       coalesce(abo.nb_contrats, 0)                                  AS nb_contrats,
       coalesce(sea.nb_seances, 0)                                   AS nb_seances
FROM abo FULL OUTER JOIN sea ON abo.annee_mois = sea.annee_mois
ORDER BY 1;

-- 5. Santé des abonnements (churn) ------------------------------------------------
CREATE OR REPLACE VIEW v_kpi_abonnements AS
SELECT a.type_abonnement, d.cout_abonnement,
       count(*)                                                    AS nb_contrats,
       count(*) FILTER (WHERE a.statut_abonnement = 'Actif')       AS nb_actifs,
       count(*) FILTER (WHERE a.statut_abonnement = 'Expiré')      AS nb_expires,
       count(*) FILTER (WHERE a.statut_abonnement = 'Suspendu')    AS nb_suspendus,
       round(100.0 * count(*) FILTER (WHERE a.statut_abonnement = 'Expiré') / count(*), 1) AS taux_churn_pct,
       sum(a.cout_abonnement)                                      AS ca_genere,
       round(avg(a.duree_reelle_jours), 0)                         AS duree_moyenne_jours
FROM fait_abonnement a JOIN dim_type_abonnement d ON d.type_abonnement = a.type_abonnement
GROUP BY 1,2 ORDER BY ca_genere DESC;

-- 6. Impact du coach : la question métier qui vaut de l'argent ---------------------
CREATE OR REPLACE VIEW v_kpi_impact_coach AS
SELECT CASE WHEN co.est_coach_reel THEN 'Avec coach' ELSE 'Sans coach' END AS segment,
       count(*)                                                            AS nb_seances,
       round(avg(f.note_satisfaction), 2)                                  AS note_moyenne,
       round(100.0 * count(*) FILTER (WHERE f.est_present) / count(*), 1)  AS taux_presence,
       round(avg(f.calories_brulees), 0)                                   AS calories_moyennes,
       round(avg(f.duree_minutes), 1)                                      AS duree_moyenne
FROM fait_seance f JOIN dim_coach co ON co.id_coach = f.id_coach
GROUP BY 1;

-- 7. Grille horaire : où sont les heures creuses ? ----------------------------------
CREATE OR REPLACE VIEW v_kpi_affluence_horaire AS
SELECT t.nom_jour, t.num_jour_semaine, f.plage_horaire,
       count(*)                         AS nb_seances,
       round(avg(f.taux_occupation), 1) AS taux_occupation_moyen
FROM fait_seance f JOIN dim_temps t ON t.date_key = f.date_key
GROUP BY 1,2,3 ORDER BY t.num_jour_semaine, f.plage_horaire;

-- 8. Absentéisme --------------------------------------------------------------------
CREATE OR REPLACE VIEW v_kpi_absenteisme AS
SELECT f.motif_absence, f.absent_justifie,
       count(*)                                          AS nb_absences,
       round(100.0 * count(*) / sum(count(*)) OVER (), 1) AS pct_des_absences
FROM fait_seance f WHERE NOT f.est_present
GROUP BY 1,2 ORDER BY nb_absences DESC;

-- 9. Qualité des données -------------------------------------------------------------
CREATE OR REPLACE VIEW v_kpi_qualite AS
          SELECT 'Anomalie signalée par la source' AS controle, count(*) FILTER (WHERE anomalie)                 AS nb FROM fait_seance
UNION ALL SELECT 'Heure de fin corrigée',                       count(*) FILTER (WHERE flag_heure_fin_corrigee)     FROM fait_seance
UNION ALL SELECT 'Durée de séance corrigée',                    count(*) FILTER (WHERE flag_duree_corrigee)          FROM fait_seance
UNION ALL SELECT 'Note de satisfaction invalidée',              count(*) FILTER (WHERE flag_note_invalide)          FROM fait_seance
UNION ALL SELECT 'Taux d''occupation recalculé',                count(*) FILTER (WHERE flag_taux_recalcule)         FROM fait_seance
UNION ALL SELECT 'Surbooking',                                  count(*) FILTER (WHERE flag_surbooking)             FROM fait_seance
UNION ALL SELECT 'IMC aberrant (outlier IQR)',                  count(*) FILTER (WHERE flag_imc_outlier)            FROM fait_seance
ORDER BY nb DESC;
