-- =============================================================================
-- 03_controles.sql — Tests de recette du datawarehouse
-- À lancer APRÈS run_etl.py. Chaque ligne doit afficher OK.
-- Un seul ECHEC = ne construis pas le rapport Power BI, corrige d'abord l'ETL.
-- Usage : psql -U postgres -d bi_salles_sport -f sql/03_controles.sql
-- =============================================================================
SET search_path TO dw;

\echo '=========================== TESTS DE RECETTE ==========================='

SELECT 'T1 · Volumétrie des séances'          AS test,
       count(*)::text                          AS mesure,
       CASE WHEN count(*) = 12000 THEN 'OK' ELSE 'ECHEC' END AS resultat
FROM fait_seance
UNION ALL
SELECT 'T2 · Volumétrie des clients', count(*)::text,
       CASE WHEN count(*) = 4538 THEN 'OK' ELSE 'ECHEC' END
FROM dim_client
UNION ALL
-- Aucune séance ne doit pointer vers une salle/un client/un coach inexistant.
-- Les clés étrangères le garantissent déjà : ce test vérifie qu'elles existent bien.
SELECT 'T3 · Zéro séance orpheline', count(*)::text,
       CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ECHEC' END
FROM fait_seance f
LEFT JOIN dim_salle s  ON s.id_salle  = f.id_salle
LEFT JOIN dim_client c ON c.id_client = f.id_client
LEFT JOIN dim_coach co ON co.id_coach = f.id_coach
LEFT JOIN dim_temps t  ON t.date_key  = f.date_key
WHERE s.id_salle IS NULL OR c.id_client IS NULL OR co.id_coach IS NULL OR t.date_key IS NULL
UNION ALL
SELECT 'T4 · Unicité de la clé de séance', count(*)::text,
       CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ECHEC' END
FROM (SELECT id_seance FROM fait_seance GROUP BY 1 HAVING count(*) > 1) d
UNION ALL
SELECT 'T5 · Notes dans le barème 1-5', count(*)::text,
       CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ECHEC' END
FROM fait_seance WHERE note_satisfaction IS NOT NULL AND note_satisfaction NOT BETWEEN 1 AND 5
UNION ALL
SELECT 'T6 · Aucun âge / durée absurde', count(*)::text,
       CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ECHEC' END
FROM fait_seance f JOIN dim_client c ON c.id_client = f.id_client
WHERE (c.age_client IS NOT NULL AND c.age_client NOT BETWEEN 10 AND 120)
   OR (f.duree_minutes IS NOT NULL AND f.duree_minutes <= 0)
UNION ALL
SELECT 'T7 · Taux d''occupation <= 100 %', count(*)::text,
       CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ECHEC' END
FROM fait_seance WHERE taux_occupation > 100
UNION ALL
-- Le grain de fait_abonnement : 1 ligne = 1 contrat. Un doublon ici gonflerait le CA.
SELECT 'T8 · Aucun contrat dupliqué', count(*)::text,
       CASE WHEN count(*) = 0 THEN 'OK' ELSE 'ECHEC' END
FROM (SELECT id_client, type_abonnement, date_key_debut
      FROM fait_abonnement GROUP BY 1,2,3 HAVING count(*) > 1) d
ORDER BY 1;

\echo ''
\echo '================= DÉMONSTRATION DU PIÈGE DU DATASET ===================='
-- La même question posée de deux façons. Une seule réponse est juste.
SELECT 'CA abonnements — CORRECT (depuis fait_abonnement, 1 ligne = 1 contrat)' AS methode,
       to_char(sum(cout_abonnement), 'FM999 999 999 999') || ' Ar' AS montant
FROM fait_abonnement
UNION ALL
SELECT 'CA abonnements — FAUX (depuis fait_seance : compté 1 fois par visite)',
       to_char(sum(a.cout_abonnement), 'FM999 999 999 999') || ' Ar'
FROM fait_seance f
JOIN dim_type_abonnement a ON a.type_abonnement = f.type_abonnement;

\echo ''
\echo '======================= LES CHIFFRES DE RÉFÉRENCE ======================'
\echo 'Ces valeurs doivent être identiques dans Power BI. Sinon, le DAX est faux.'
SELECT * FROM v_kpi_global;
