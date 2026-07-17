# Guide complet — Projet BI Salles de sport

Du CSV brut au rapport Power BI, en 8 étapes. Tout est fait pour être **rejoué de zéro**
sur une machine vierge en moins de 15 minutes.

- 🎯 **Objectif** : 12 000 séances → PostgreSQL (modèle en étoile) → 6 pages Power BI.
- ⏱️ **Temps** : 15 min pour le pipeline, 3 à 4 h pour construire le rapport.
- 📖 **Guides détaillés** : `powerbi/guide_powerbi.md` (clic par clic Power BI), ce fichier (tout le reste).

---

## Table des matières

1. [Ce que fait le projet](#1-ce-que-fait-le-projet)
2. [Structure du dépôt](#2-structure-du-dépôt)
3. [Installation](#3-installation)
4. [Ouvrir le projet dans VS Code](#4-ouvrir-le-projet-dans-vs-code)
5. [Lancer le pipeline](#5-lancer-le-pipeline)
6. [Vérifier que tout est juste](#6-vérifier-que-tout-est-juste)
7. [Construire le rapport Power BI](#7-construire-le-rapport-power-bi)
8. [Comprendre le code, fichier par fichier](#8-comprendre-le-code-fichier-par-fichier)
9. [Dépannage](#9-dépannage)
10. [Ce qu'il faut dire à l'oral](#10-ce-quil-faut-dire-à-loral)

---

## 1. Ce que fait le projet

```
data_les_salles_sportifs.csv          12 000 lignes brutes, 53 colonnes
        │
        ├── extract.py                lecture + profilage (que contient vraiment ce fichier ?)
        ├── transform.py              12 contrôles qualité + construction du modèle en étoile
        └── load.py                   COPY vers PostgreSQL, en une seule transaction
                │
                ▼
        PostgreSQL · schéma dw        6 dimensions + 2 tables de faits + 1 journal qualité
                │                     contraintes CHECK, clés étrangères, index
                ▼
        Power BI                      ~50 mesures DAX · 6 pages
```

### Le modèle en étoile

```
                       dim_temps (2 311 jours)
                              │
    dim_salle (10) ───────┐   │   ┌────── dim_coach (51)
                          ▼   ▼   ▼
    dim_client ──────►  fait_seance (12 000)  ◄────── dim_equipement (10)
      (4 538)                 │
         │                    └────► dim_type_abonnement (6)
         └──────────►  fait_abonnement (11 999 contrats)
```

**Pourquoi deux tables de faits ?** Parce qu'il y a **deux grains différents**.
Une séance n'est pas un contrat. Dans le CSV, `cout_abonnement` est répété sur chacune
des séances du client : le sommer depuis `fait_seance` compte le contrat une fois par visite.

| Méthode | Résultat |
|---|---|
| Depuis `fait_abonnement` (1 ligne = 1 contrat) | **1 569 265 000 Ar** ✅ |
| Depuis `fait_seance` (compté à chaque visite) | 1 569 385 000 Ar ❌ |

C'est **le** piège du projet. Le script `sql/03_controles.sql` en fait la démonstration.

### Ce que PostgreSQL a trouvé et que le nettoyage Python laissait passer

| Anomalie | Lignes | Comment elle a été détectée |
|---|---|---|
| Heure de fin `24:07` | 231 | expression régulière de validation |
| Note hors barème (`-1`, `0`, `6`, `10`) | 32 | `CHECK note BETWEEN 1 AND 5` |
| Durée de séance **`-30 min`** | 29 | `CHECK duree_minutes > 0` |
| Poids / taille impossibles | 44 | bornes métier |
| **Âge `-10 ans`** | 1+ | `CHECK age BETWEEN 10 AND 120` |
| Abonnement souscrit avant la 1re séance | — | clé étrangère `date_key → dim_temps` |

> **Aucune ligne n'est supprimée.** Les valeurs fausses sont mises à `NULL` (jamais imputées :
> inventer une note fausserait le KPI) et tracées dans la table `journal_qualite`.
> Les 12 000 lignes sont conservées.

---

## 2. Structure du dépôt

```
bi_salles_sport/
│
├── GUIDE_COMPLET.md          ← tu es ici
├── README.md                 ← résumé express du projet
├── requirements.txt          ← dépendances Python
├── .env.example              ← modèle de configuration (à copier en .env)
├── .gitignore                ← protège ton mot de passe et ignore les fichiers régénérables
│
├── .vscode/                  ← configuration VS Code (prête à l'emploi)
│   ├── settings.json         ← interpréteur, PYTHONPATH, connexion SQLTools
│   ├── extensions.json       ← les 5 extensions à installer
│   ├── launch.json           ← F5 = lancer l'ETL en mode débogage
│   └── tasks.json            ← Ctrl+Maj+B = lancer l'ETL
│
├── etl/                      ← LE CODE PYTHON
│   ├── config.py             ← chemins + connexion (zéro mot de passe en dur)
│   ├── extract.py            ← E : lecture du CSV, profilage
│   ├── transform.py          ← T : 12 contrôles qualité + modèle en étoile  ★ le cœur
│   ├── load.py               ← L : COPY vers PostgreSQL, 1 transaction, ROLLBACK si erreur
│   └── run_etl.py            ← orchestrateur : E → T → L
│
├── sql/                      ← LE SQL
│   ├── 01_schema.sql         ← DDL : tables, types, CHECK, clés étrangères, index
│   ├── 02_vues_kpi.sql       ← 9 vues d'analyse (pour vérifier les chiffres)
│   └── 03_controles.sql      ← 8 tests de recette : tout doit afficher OK
│
├── powerbi/                  ← LE DÉCISIONNEL
│   ├── guide_powerbi.md      ← guide clic par clic  ★ à suivre pour construire le rapport
│   ├── maquette_dashboard.html ← maquette interactive, vrais chiffres  ★ à ouvrir dans un navigateur
│   ├── mesures_dax.md        ← ~50 mesures DAX prêtes à coller
│   └── dashboards.md         ← spécification détaillée des 6 pages
│
└── data/
    ├── raw/                  ← le CSV source, jamais modifié (c'est la vérité)
    └── processed/            ← les CSV du modèle en étoile (filet de sécurité si PostgreSQL tombe)
```

**Les 3 fichiers à ouvrir en premier** : `etl/transform.py` (la logique métier),
`sql/01_schema.sql` (le modèle), `powerbi/maquette_dashboard.html` (la cible).

---

## 3. Installation

### 3.1 PostgreSQL

- **Windows** : installeur sur postgresql.org. Garde **pgAdmin 4** (coché par défaut).
- Note **le mot de passe du super-utilisateur `postgres`** : il sera redemandé partout.
- Vérifie que le service tourne : `services.msc` → `postgresql-x64-16` → *En cours d'exécution*.

### 3.2 Créer la base

Dans pgAdmin, ou en ligne de commande :

```bash
psql -U postgres -c "CREATE DATABASE bi_salles_sport;"
```

### 3.3 Python

```bash
cd bi_salles_sport

python -m venv .venv

# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# Windows (cmd)
.venv\Scripts\activate.bat
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

> Si PowerShell refuse d'activer le venv :
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` puis relance.

### 3.4 Configurer la connexion

Copie `.env.example` en `.env`, et mets **ton** mot de passe :

```ini
PG_HOST=localhost
PG_PORT=5432
PG_DATABASE=bi_salles_sport
PG_USER=postgres
PG_PASSWORD=ton_mot_de_passe
```

> Le `.env` est dans le `.gitignore` : ton mot de passe ne partira jamais sur GitHub.
> C'est exactement ce qu'on attend d'un projet professionnel.

---

## 4. Ouvrir le projet dans VS Code

1. **Fichier → Ouvrir le dossier** → sélectionne `bi_salles_sport`.
   ⚠️ Ouvre le **dossier**, pas un fichier isolé : sinon les imports Python et les chemins
   relatifs de `config.py` ne fonctionneront pas.
2. VS Code proposera les **extensions recommandées** (bandeau en bas à droite) → *Installer*.
   Ce sont : Python, Pylance, SQLTools, SQLTools PostgreSQL, Rainbow CSV.
3. **Sélectionner l'interpréteur** : `Ctrl+Maj+P` → « Python: Sélectionner l'interpréteur »
   → choisis celui du `.venv` (il porte la mention *Recommandé*).
   Vérification : en bas à droite de la fenêtre, tu dois lire `.venv`.

### Ce que la configuration VS Code te donne

| Raccourci | Effet |
|---|---|
| **F5** | Lance l'ETL complet en mode **débogage** (tu peux poser des points d'arrêt dans `transform.py`) |
| **Ctrl+Maj+B** | Lance l'ETL directement dans le terminal |
| **Ctrl+Maj+P** → *Exécuter la tâche* | Installer les dépendances · Lancer l'ETL · Tests de recette · Ouvrir la maquette |
| Barre latérale **SQLTools** | Se connecte à `bi_salles_sport` et exécute du SQL **sans quitter VS Code** |

> **Astuce débogage** : mets un point d'arrêt dans `transform.py` sur la ligne
> `df["flag_age_invalide"] = age_ko`, lance **F5**, et regarde le DataFrame se nettoyer en
> direct dans le panneau *Variables*. C'est le meilleur moyen de comprendre le T.

---

## 5. Lancer le pipeline

```bash
python etl/run_etl.py
```

Sortie attendue (les dernières lignes) :

```
LOAD | fait_seance          :  12000 lignes chargées
LOAD | journal_qualite      :     12 lignes chargées
LOAD : COMMIT — chargement réussi.
CHECK | 12000 séances | 4538 clients | CA séances = 9 985 000 MGA | CA abonnements = 1 569 265 000 MGA
SUCCÈS en 2.5 s
```

**Variante sans base de données** (produit uniquement les CSV du modèle en étoile) :

```bash
python etl/run_etl.py --csv-only
```

### Ce qui se passe pendant ces 2,5 secondes

1. `extract.py` lit le CSV et le profile (doublons, valeurs manquantes).
2. `transform.py` applique **12 contrôles qualité**, chacun écrit une ligne dans le journal,
   puis découpe les données en 6 dimensions et 2 tables de faits.
3. `load.py` exécute `01_schema.sql` (la base est reconstruite à neuf), charge les tables par
   `COPY` dans l'**ordre des dépendances** (dimensions d'abord, faits ensuite — sinon les clés
   étrangères sautent), puis crée les vues.

**Tout est dans une seule transaction.** Si une donnée sale passe au travers, PostgreSQL la
rejette et c'est `ROLLBACK` : la base reste vide plutôt que d'être à moitié chargée. C'est
non négociable en production, et c'est ce qui a révélé l'âge de −10 ans.

Le pipeline est **idempotent** : relance-le dix fois, tu obtiendras exactement la même base.

---

## 6. Vérifier que tout est juste

```bash
psql -U postgres -d bi_salles_sport -f sql/03_controles.sql
```

Les **8 tests doivent afficher OK** :

```
 T1 · Volumétrie des séances      | 12000  | OK
 T2 · Volumétrie des clients      | 4538   | OK
 T3 · Zéro séance orpheline       | 0      | OK
 T4 · Unicité de la clé de séance | 0      | OK
 T5 · Notes dans le barème 1-5    | 0      | OK
 T6 · Aucun âge / durée absurde   | 0      | OK
 T7 · Taux d'occupation <= 100 %  | 0      | OK
 T8 · Aucun contrat dupliqué      | 0      | OK
```

**Un seul ECHEC = ne construis pas le rapport.** Corrige d'abord l'ETL : un dashboard bâti sur
une base fausse est pire que pas de dashboard du tout.

Le script affiche ensuite la démonstration du piège du CA, et les **chiffres de référence**
que Power BI devra retrouver à l'identique.

---

## 7. Construire le rapport Power BI

> 📖 **Le guide clic par clic est dans `powerbi/guide_powerbi.md`.** Ne t'en passe pas :
> l'étape de connexion et l'étape « Marquer comme table de dates » sont les deux endroits
> où tout le monde se plante.

### La méthode en 4 temps

1. **Ouvre `powerbi/maquette_dashboard.html` dans ton navigateur.** C'est le rendu cible,
   alimenté par les vrais chiffres de ta base.
2. **Active son bouton « Mode plan »** (en bas à gauche). Chaque visuel affiche alors *le type
   de visuel à choisir, les champs à glisser dans quel puits, et la mesure DAX à écrire*.
   La maquette devient une notice de montage.
3. **Suis `guide_powerbi.md`** de l'étape 0 (connexion) à l'étape 7 (contrôle final).
4. **Colle les mesures de `mesures_dax.md`** dans une table `_Mesures` dédiée.

### Les 6 pages

| Page | Question | Visuel central |
|---|---|---|
| 1. Vue d'ensemble | Est-ce que ça va, oui ou non ? | Courbe CA vs N-1 |
| 2. Fréquentation | Quand mes salles sont-elles vides ? | **Matrice thermique jour × créneau** |
| 3. Revenus | D'où vient l'argent, et lequel n'est jamais encaissé ? | CA par formule + statut de paiement |
| 4. Clients & Santé | À qui je parle ? | Pyramide des âges |
| 5. Coachs & Équipements | Le coaching rapporte-t-il quelque chose ? | Avec coach / sans coach |
| 6. Qualité des données | Peut-on faire confiance aux 5 pages précédentes ? | Journal qualité |

### Les 3 réglages sans lesquels le rapport sera faux

1. **Ne coche aucune vue `v_*`** à l'import : elles servent à vérifier tes chiffres en SQL,
   pas à alimenter le modèle. Les importer le dupliquerait.
2. **`dim_temps` → Outils de table → Marquer comme table de dates** (colonne `date`).
   Sans ça, `SAMEPERIODLASTYEAR` et `TOTALYTD` renvoient n'importe quoi.
3. **`nom_mois` → Trier par colonne → `mois`.** Sinon tes mois s'affichent dans l'ordre
   alphabétique : Août, Avril, Décembre…

### Le test qui prouve que ton DAX est bon

Pose `CA Abonnements (MGA)` dans une carte :

- **1 569 265 000** → correct, tu as bien pointé `fait_abonnement`.
- **1 569 385 000** → tu es tombé dans le piège : tu l'as calculée depuis `fait_seance`.

---

## 8. Comprendre le code, fichier par fichier

### `etl/config.py` — la configuration

Centralise les chemins et la connexion. **Aucun mot de passe en dur** : tout vient du `.env`
via `load_dotenv()`. Si tu changes de machine, tu ne modifies qu'un seul fichier.

### `etl/extract.py` — le E

Lit le CSV et le **profile** : combien de doublons, quelles colonnes ont des trous. On ne
nettoie rien ici, on observe. C'est ce profilage qui a révélé les 5 959 séances sans coach.

### `etl/transform.py` — le T ★ le cœur du projet

La fonction `dq(libelle, masque, action)` est le mécanisme central : chaque contrôle qualité
compte les lignes touchées, les journalise, et applique la correction. À la fin, le journal
part en base — c'est lui qui alimente la page 6 du rapport.

Ordre des contrôles (il compte) :

1. doublons → 2. dates → 3. cohérence abonnement → 4. coachs absents →
5. **heures et durées qui se réparent l'une l'autre** → 6. âge, poids, taille →
7. taux d'occupation **recalculé** (on ne fait pas confiance à la colonne source) →
8. IMC recalculé + détection d'outliers par la méthode IQR.

Puis la construction des dimensions et des faits.

> **Le point subtil** : `groupby().last()` prend la dernière valeur **non nulle de chaque
> colonne indépendamment** — il mélangerait les attributs de séances différentes. On utilise
> `tail(1)`, qui prend la **dernière ligne entière**. C'est cohérent.

### `etl/load.py` — le L

Utilise `COPY FROM STDIN` (et non `INSERT` ligne à ligne) : c'est **100 fois plus rapide**.
Trois garanties :

- **une seule transaction** : `COMMIT` global ou `ROLLBACK` complet ;
- **l'ordre des dépendances** : dimensions avant faits, sinon les clés étrangères échouent ;
- **une vérification post-chargement** : le compte des lignes en base est réaffiché.

### `sql/01_schema.sql` — le modèle

Les `CHECK` ne sont pas décoratifs : ce sont **les tests unitaires de la base**. C'est
`CHECK (age_client BETWEEN 10 AND 120)` qui a fait remonter le client de −10 ans, et
`CHECK (duree_minutes > 0)` qui a trouvé la séance de −30 minutes.

### `sql/02_vues_kpi.sql` — les 9 vues

Elles servent à **valider les KPI en SQL avant de les recoder en DAX**. Tu compares les deux :
si Power BI n'affiche pas la même chose, c'est le DAX qui est faux.

---

## 9. Dépannage

| Symptôme | Cause | Solution |
|---|---|---|
| `ModuleNotFoundError: pandas` | venv non activé | Active le venv, ou choisis le bon interpréteur dans VS Code (en bas à droite) |
| `connection refused` port 5432 | PostgreSQL éteint | `services.msc` → démarre `postgresql-x64-16` |
| `password authentication failed` | mauvais `.env` | Vérifie `PG_PASSWORD` dans `.env` |
| `database "bi_salles_sport" does not exist` | base non créée | `psql -U postgres -c "CREATE DATABASE bi_salles_sport;"` |
| `FileNotFoundError` sur le CSV | mauvais dossier de travail | Lance depuis la **racine** du projet, pas depuis `etl/` |
| Power BI : « fournisseur non installé » | Npgsql absent | Installe-le **puis redémarre Power BI** |
| Power BI : mois dans le désordre | tri non configuré | `nom_mois` → Trier par colonne → `mois` |
| Power BI : CA à 1 569 **385** 000 | mesure prise sur la mauvaise table | Recalcule depuis `fait_abonnement` |
| L'ETL affiche `ROLLBACK` | une donnée viole une contrainte | **C'est le système qui fonctionne.** Lis le message : il te dit exactement quelle ligne et pourquoi |

---

## 10. Ce qu'il faut dire à l'oral

Trois phrases, dans cet ordre.

**1. Le modèle.**
« J'ai deux tables de faits parce qu'il y a deux grains : une séance n'est pas un contrat.
Dans le CSV source, le coût de l'abonnement est répété sur chaque séance du client. Le sommer
depuis la table des séances gonfle le chiffre d'affaires du nombre de visites. »

**2. La qualité.**
« PostgreSQL a rejeté des lignes que mon nettoyage Python laissait passer : un client de
−10 ans, une séance de −30 minutes. Les contraintes `CHECK` ne sont pas de la décoration,
ce sont les tests unitaires de la base. Un `to_csv()` aurait tout accepté sans broncher. »

**3. L'honnêteté.**
« Les données sont générées aléatoirement. La note est de 3,03 avec coach et 3,01 sans coach :
c'est du bruit, pas un effet. Je ne construis pas un récit qui n'existe pas. Ce que je livre,
c'est une chaîne fiable — détection, modélisation, chargement contraint, KPI non
double-comptés — pas une conclusion inventée. »

C'est la troisième qui fait la différence. Un candidat qui sait dire « il n'y a rien à
trouver ici, et voici comment je le prouve » a compris le métier.
