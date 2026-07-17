# Projet BI — Salles de sport (Madagascar)

Pipeline **ETL complet** : CSV brut → nettoyage Python → **PostgreSQL** (modèle en étoile) → **Power BI**.

Ce dépôt reprend le travail d'exploration du notebook `PROJET_BI.ipynb` et le transforme
en projet industrialisable : rejouable, tracé, et testé (le pipeline a été exécuté de bout
en bout sur les 12 000 lignes du fichier source).

---

## 1. Ce que le pipeline a trouvé dans les données

Le notebook initial faisait l'essentiel du **T** (doublons, valeurs manquantes, dates, IQR).
En le rejouant contre les contraintes de PostgreSQL, **6 anomalies supplémentaires** sont sorties :

| Anomalie | Nb de lignes | Traitement |
|---|---|---|
| Heure de fin impossible (`24:07`, `24:55`…) | 231 | recalculée = `heure_debut + duree_minutes` |
| Note de satisfaction hors barème 1-5 (`-1`, `0`, `6`, `10`) | 32 | mise à `NULL` (aucune imputation : inventer une note fausserait le KPI) |
| Durée de séance négative (`-30 min`) | 29 | recalculée depuis les heures |
| Poids/taille implausibles | 44 | mis à `NULL`, IMC recalculé |
| **Âge négatif (`-10 ans`)** | 1+ | mis à `NULL` — détecté par la contrainte `CHECK` de PostgreSQL |
| Anomalie signalée par la source (`anomalie = True`) | 240 | conservée + flag (page « Qualité ») |

> C'est tout l'intérêt du **L** : une base bien contrainte **refuse** les données absurdes.
> Un simple `to_csv()` les aurait acceptées sans broncher, et le dashboard aurait affiché
> des clients de -10 ans.

### Le piège n°1 du dataset : le chiffre d'affaires
`cout_abonnement` est **répété sur chaque séance** du client. Le sommer depuis la table des
séances donne **1 569 385 000 MGA**… un chiffre qui ne veut rien dire.
D'où la table **`fait_abonnement`** (1 ligne = 1 contrat) :

- **CA abonnements** = 1 569 265 000 MGA (11 999 contrats)
- **CA séances** (formule « à la séance ») = 9 985 000 MGA
- **CA total** = somme des deux, chacun à son grain.

---

## 2. Architecture

```
CSV brut  ──►  extract.py  ──►  transform.py  ──►  load.py  ──►  PostgreSQL  ──►  Power BI
              (lecture)        (nettoyage +        (COPY,        (schéma dw)     (DAX)
                                étoile)            1 transaction)
```

**Modèle en étoile** (schéma `dw`) :

```
                  dim_temps (2 311 j)
                        │
 dim_salle (10) ────┐   │   ┌──── dim_coach (51)
                    ▼   ▼   ▼
 dim_client ────►  fait_seance (12 000)  ◄──── dim_equipement (10)
   (4 538)              │
        │               └──► dim_type_abonnement (6)
        └──────►  fait_abonnement (11 999)
```

Deux tables de faits car **deux grains différents** : une séance ≠ un contrat.

---

## 3. Installation pas à pas

### Étape 1 — Installer PostgreSQL
- Windows : télécharge l'installeur sur postgresql.org (garde **pgAdmin 4**, coché par défaut).
- Retiens le mot de passe du super-utilisateur `postgres` : il sera demandé partout.

### Étape 2 — Créer la base
Dans **pgAdmin** (ou en ligne de commande) :
```sql
CREATE DATABASE bi_salles_sport;
```
En ligne de commande :
```bash
psql -U postgres -c "CREATE DATABASE bi_salles_sport;"
```

### Étape 3 — Préparer Python
```bash
cd bi_salles_sport
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

### Étape 4 — Renseigner les identifiants
Copie `.env.example` en `.env` et mets **ton** mot de passe :
```ini
PG_HOST=localhost
PG_PORT=5432
PG_DATABASE=bi_salles_sport
PG_USER=postgres
PG_PASSWORD=ton_mot_de_passe
```

### Étape 5 — Lancer le pipeline
```bash
cd etl
python run_etl.py
```
Sortie attendue (dernière ligne) :
```
CHECK | 12000 séances | 4538 clients | CA séances = 9 985 000 MGA | CA abonnements = 1 569 265 000 MGA
SUCCÈS en 2.7 s
```

Variante sans base de données (produit uniquement les CSV du modèle en étoile) :
```bash
python run_etl.py --csv-only
```

### Étape 6 — Vérifier dans PostgreSQL
```sql
SELECT * FROM dw.v_kpi_global;
SELECT * FROM dw.v_kpi_salle;
SELECT * FROM dw.v_kpi_qualite;
```

---

## 4. Connexion à Power BI

> 📖 **La procédure complète, clic par clic, est dans `powerbi/guide_powerbi.md`.**
> 🎨 **Ouvre `powerbi/maquette_dashboard.html` dans ton navigateur** : c'est le rendu cible,
> alimenté par les vrais chiffres. Son bouton **Mode plan** affiche sur chaque visuel les
> champs à glisser et la mesure DAX correspondante.

Résumé :

1. **Obtenir les données** → **Base de données PostgreSQL**
   (au premier essai, Power BI proposera d'installer le pilote **Npgsql** : accepte, puis redémarre).
2. Serveur : `localhost:5432` · Base de données : `bi_salles_sport`
3. Mode : **Importer** (les volumes sont petits, l'import est plus rapide et permet tout le DAX).
   *DirectQuery ne se justifierait qu'avec des millions de lignes ou un besoin de temps réel.*
4. Authentification : **Base de données** → `postgres` / ton mot de passe.
5. Coche les **8 tables du schéma `dw`** :
   `dim_temps`, `dim_salle`, `dim_client`, `dim_coach`, `dim_type_abonnement`,
   `dim_equipement`, `fait_seance`, `fait_abonnement` (+ `journal_qualite` pour la page Qualité).
   ➜ **Ne coche pas les vues `v_*`** : elles servent à valider les chiffres en SQL,
   les mêmes calculs sont refaits en DAX (sinon tu doubles le modèle).
6. **Charger**.
7. Vue **Modèle** : vérifie les relations (voir `powerbi/dashboards.md`, page 0).
8. `dim_temps` → **Marquer comme table de dates** → colonne `date`.
9. Crée la table `_Mesures` et colle les mesures de `powerbi/mesures_dax.md`.
10. Construis les 6 pages décrites dans `powerbi/dashboards.md`.

---

## 5. Structure du dépôt

```
bi_salles_sport/
├── README.md                  ← ce fichier
├── requirements.txt
├── .env.example               ← modèle de configuration (à copier en .env)
├── etl/
│   ├── config.py              ← chemins + connexion (aucun mot de passe en dur)
│   ├── extract.py             ← E : lecture du CSV, profilage
│   ├── transform.py           ← T : nettoyage + journal qualité + modèle en étoile
│   ├── load.py                ← L : COPY vers PostgreSQL, 1 transaction, rollback si erreur
│   └── run_etl.py             ← orchestrateur (E → T → L)
├── sql/
│   ├── 01_schema.sql          ← DDL : tables, types, CHECK, clés étrangères, index
│   └── 02_vues_kpi.sql        ← 9 vues d'analyse pour valider les KPI en SQL
├── powerbi/
│   ├── guide_powerbi.md          ← GUIDE CLIC PAR CLIC : connexion → modèle → mesures → pages
│   ├── maquette_dashboard.html   ← MAQUETTE interactive (ouvre-la dans un navigateur)
│   ├── mesures_dax.md            ← ~50 mesures DAX prêtes à coller
│   └── dashboards.md             ← spécification détaillée des 6 pages
└── data/
    ├── raw/                   ← CSV source (jamais modifié)
    └── processed/             ← CSV du modèle en étoile (filet de sécurité)
```

---

## 6. Honnêteté sur les résultats

Le jeu de données est **généré aléatoirement**. Les KPI le montrent sans ambiguïté :
taux de présence à 49,9 %, note moyenne à 3,02/5, et surtout **aucun écart entre les
séances avec coach (3,03) et sans coach (3,01)**.

Autrement dit : **il n'y a pas de corrélation à découvrir**, parce qu'il n'y en a pas dans
les données. Ne construis pas un récit qui n'existe pas. Ce que le projet démontre —
et c'est ce qui est évalué — c'est la **chaîne** : détection d'anomalies, modélisation,
chargement contraint, KPI corrects et non double-comptés, dashboards actionnables.

Si tu veux des tendances visibles pour la démo, deux options honnêtes :
- l'assumer, et faire de la page « Qualité des données » ton argument central ;
- injecter volontairement une saisonnalité dans les données et **le dire** explicitement.
