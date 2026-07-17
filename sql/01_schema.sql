-- =============================================================================
-- 01_schema.sql — Entrepôt de données (Data Warehouse) « Salles de sport »
-- Modèle en étoile : 6 dimensions + 2 tables de faits + 1 table qualité.
-- Lancement : psql -U postgres -d bi_salles_sport -f sql/01_schema.sql
-- Script IDEMPOTENT : relançable autant de fois que nécessaire.
-- =============================================================================
DROP SCHEMA IF EXISTS dw CASCADE;
CREATE SCHEMA dw;
SET search_path TO dw;

-- ------------------------------ DIMENSIONS -----------------------------------
CREATE TABLE dim_temps (
    date_key          INTEGER     PRIMARY KEY,      -- AAAAMMJJ
    date              DATE        NOT NULL UNIQUE,
    annee             SMALLINT    NOT NULL,
    trimestre         SMALLINT    NOT NULL,
    libelle_trimestre VARCHAR(2)  NOT NULL,
    mois              SMALLINT    NOT NULL,
    nom_mois          VARCHAR(12) NOT NULL,
    annee_mois        CHAR(7)     NOT NULL,
    jour              SMALLINT    NOT NULL,
    num_jour_semaine  SMALLINT    NOT NULL,
    nom_jour          VARCHAR(10) NOT NULL,
    semaine_iso       SMALLINT    NOT NULL,
    est_weekend       BOOLEAN     NOT NULL,
    saison            VARCHAR(10) NOT NULL
);
COMMENT ON TABLE dim_temps IS 'Calendrier continu sans trou : indispensable au Time Intelligence DAX';

CREATE TABLE dim_salle (
    id_salle       VARCHAR(10) PRIMARY KEY,
    nom_salle      VARCHAR(60) NOT NULL,
    ville          VARCHAR(40) NOT NULL,
    region         VARCHAR(40) NOT NULL,
    type_salle     VARCHAR(30) NOT NULL,
    capacite_salle SMALLINT    NOT NULL CHECK (capacite_salle > 0)
);

CREATE TABLE dim_client (
    id_client                VARCHAR(12) PRIMARY KEY,
    genre_client             VARCHAR(1)  CHECK (genre_client IN ('M','F')),
    age_client               SMALLINT    CHECK (age_client BETWEEN 10 AND 120),
    tranche_age              VARCHAR(15),
    poids_client             NUMERIC(5,1),
    taille_client            NUMERIC(3,2),
    imc                      NUMERIC(4,1),
    categorie_imc            VARCHAR(30),
    objectif_client          VARCHAR(30),
    frequence_visites        SMALLINT,
    frequentation_salle      VARCHAR(20),
    statut_abonnement_actuel VARCHAR(15)
);
COMMENT ON TABLE dim_client IS 'SCD type 1 : photo du client à sa dernière séance connue';

CREATE TABLE dim_coach (
    id_coach         VARCHAR(12) PRIMARY KEY,   -- COACH-000 = séance sans coach
    specialite_coach VARCHAR(30) NOT NULL,
    est_coach_reel   BOOLEAN     NOT NULL
);

CREATE TABLE dim_type_abonnement (
    type_abonnement       VARCHAR(20)   PRIMARY KEY,
    cout_abonnement       INTEGER       NOT NULL CHECK (cout_abonnement >= 0),  -- Ariary (MGA)
    duree_theorique_jours SMALLINT      NOT NULL,
    cout_par_jour         NUMERIC(10,0)
);

CREATE TABLE dim_equipement (
    id_equipement      SMALLINT    PRIMARY KEY,
    equipement         VARCHAR(40) NOT NULL UNIQUE,
    famille_equipement VARCHAR(20) NOT NULL
);

-- -------------------------------- FAITS ---------------------------------------
-- Grain : 1 ligne = 1 contrat d'abonnement.
-- Cette table existe pour NE PAS compter le CA d'abonnement autant de fois qu'il y a
-- de séances du client (sinon : surestimation massive du chiffre d'affaires).
CREATE TABLE fait_abonnement (
    id_abonnement              VARCHAR(12) PRIMARY KEY,
    id_client                  VARCHAR(12) NOT NULL REFERENCES dim_client(id_client),
    type_abonnement            VARCHAR(20) NOT NULL REFERENCES dim_type_abonnement(type_abonnement),
    cout_abonnement            INTEGER     NOT NULL,
    date_abonnement            DATE        NOT NULL,
    date_expiration_abonnement DATE,
    statut_abonnement          VARCHAR(15) NOT NULL,
    mode_paiement              VARCHAR(30),
    date_key_debut             INTEGER     NOT NULL REFERENCES dim_temps(date_key),
    date_key_fin               INTEGER     REFERENCES dim_temps(date_key),
    duree_reelle_jours         INTEGER
);

-- Grain : 1 ligne = 1 séance (1 client, 1 salle, 1 date).
CREATE TABLE fait_seance (
    id_seance           VARCHAR(15) PRIMARY KEY,
    date_key            INTEGER     NOT NULL REFERENCES dim_temps(date_key),
    id_salle            VARCHAR(10) NOT NULL REFERENCES dim_salle(id_salle),
    id_client           VARCHAR(12) NOT NULL REFERENCES dim_client(id_client),
    id_coach            VARCHAR(12) NOT NULL REFERENCES dim_coach(id_coach),
    type_abonnement     VARCHAR(20) NOT NULL REFERENCES dim_type_abonnement(type_abonnement),
    id_equipement       SMALLINT    REFERENCES dim_equipement(id_equipement),
    heure_debut         VARCHAR(5),
    heure_fin           VARCHAR(5),
    plage_horaire       VARCHAR(22),
    type_seance         VARCHAR(20),
    niveau_difficulte   VARCHAR(15),
    coach_present       VARCHAR(3),
    etat_equipement     VARCHAR(15),
    presence            VARCHAR(10),
    absent_justifie     VARCHAR(15),
    motif_absence       VARCHAR(20),
    satisfaction_client VARCHAR(20),
    mode_paiement       VARCHAR(30),
    statut_paiement     VARCHAR(15),
    duree_minutes       SMALLINT      CHECK (duree_minutes > 0),
    calories_brulees    NUMERIC(7,1),
    calories_par_minute NUMERIC(6,2),
    nombre_participants SMALLINT,
    capacite_salle      SMALLINT,
    places_libres       SMALLINT,
    taux_occupation     NUMERIC(5,1),
    revenu_seance       INTEGER,
    note_satisfaction   SMALLINT      CHECK (note_satisfaction BETWEEN 1 AND 5),
    est_present         BOOLEAN,
    est_paye            BOOLEAN,
    anomalie                    BOOLEAN,
    flag_heure_fin_corrigee     BOOLEAN,
    flag_duree_corrigee         BOOLEAN,
    flag_note_invalide          BOOLEAN,
    flag_taux_recalcule         BOOLEAN,
    flag_surbooking             BOOLEAN,
    flag_imc_outlier            BOOLEAN,
    flag_dates_abo_incoherentes BOOLEAN
);

CREATE TABLE journal_qualite (
    id                 SERIAL PRIMARY KEY,
    controle           TEXT    NOT NULL,
    nb_lignes_touchees INTEGER NOT NULL,
    action             TEXT    NOT NULL,
    date_execution     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- -------------------------------- INDEX ----------------------------------------
CREATE INDEX idx_fs_date      ON fait_seance(date_key);
CREATE INDEX idx_fs_salle     ON fait_seance(id_salle);
CREATE INDEX idx_fs_client    ON fait_seance(id_client);
CREATE INDEX idx_fs_coach     ON fait_seance(id_coach);
CREATE INDEX idx_fs_type      ON fait_seance(type_seance);
CREATE INDEX idx_fa_client    ON fait_abonnement(id_client);
CREATE INDEX idx_fa_datedebut ON fait_abonnement(date_key_debut);
