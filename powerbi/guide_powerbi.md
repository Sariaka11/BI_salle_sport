# Guide de réalisation — de la base PostgreSQL au rapport Power BI

Guide **clic par clic**. À faire dans l'ordre : chaque étape suppose la précédente.
Ouvre `maquette_dashboard.html` dans un navigateur et garde-le à côté : c'est la cible à
reproduire. Active son **Mode plan** (bouton en bas à gauche) pour voir, sur chaque visuel,
le type de visuel et les champs exacts à glisser.

Compte **3 à 4 h** pour les 6 pages. Les étapes 0 à 4 sont incontournables : si tu les
bâcles, tout le reste sera faux.

---

## Prérequis

- Le pipeline a tourné : `python run_etl.py` affiche `SUCCÈS`.
- Power BI Desktop est installé (gratuit, Microsoft Store).
- Vérification en 5 secondes dans pgAdmin — si ça ne renvoie pas 12 000, **arrête-toi ici** :

```sql
SELECT count(*) FROM dw.fait_seance;   -- 12000
SELECT * FROM dw.v_kpi_global;         -- la carte de score complète
```

---

## Étape 0 — Connexion (le seul endroit où ça coince vraiment)

1. Power BI Desktop → **Accueil** → **Obtenir les données** → **Plus…** → **Base de données** → **Base de données PostgreSQL** → **Connecter**.
2. Si Power BI réclame le fournisseur **Npgsql** : accepte, installe, **puis redémarre Power BI**. C'est le piège classique — l'installation ne prend effet qu'au redémarrage.
3. Serveur : `localhost:5432` — Base de données : `bi_salles_sport`
4. **Mode : Importer.** (Pas DirectQuery : 12 000 lignes tiennent en mémoire, l'import est plus rapide et donne accès à tout le DAX.)
5. Authentification → onglet **Base de données** → utilisateur `postgres` + ton mot de passe → **Connecter**.
6. Dans le Navigateur, déplie le schéma `dw` et coche **9 tables** :

   `dim_temps` · `dim_salle` · `dim_client` · `dim_coach` · `dim_type_abonnement` ·
   `dim_equipement` · `fait_seance` · `fait_abonnement` · `journal_qualite`

   > ⚠️ **Ne coche AUCUNE vue `v_*`.** Elles servent à vérifier tes chiffres en SQL, pas à
   > alimenter le rapport. Les importer dupliquerait le modèle et fausserait les totaux.

7. **Charger**.

### Si ça échoue

| Message | Cause | Solution |
|---|---|---|
| « Le fournisseur de données n'est pas installé » | Npgsql absent | Installe-le, **redémarre Power BI** |
| « Connexion refusée » | PostgreSQL éteint | Démarre le service (`services.msc` → `postgresql-x64-16`) |
| « Authentification échouée » | Mauvais mot de passe | Fichier → Options → Paramètres de la source de données → Modifier les autorisations |
| Rien sous `dw` | Pipeline pas exécuté | Relance `python run_etl.py` |

---

## Étape 1 — Vérifier le modèle (5 min qui sauvent 3 h)

Vue **Modèle** (icône de gauche). Power BI a deviné des relations : **vérifie-les une par une**.
Double-clic sur chaque trait pour lire la cardinalité.

| De (côté *plusieurs*) | Vers (côté *un*) | Cardinalité | Sens du filtre |
|---|---|---|---|
| `fait_seance[date_key]` | `dim_temps[date_key]` | * → 1 | Unique |
| `fait_seance[id_salle]` | `dim_salle[id_salle]` | * → 1 | Unique |
| `fait_seance[id_client]` | `dim_client[id_client]` | * → 1 | Unique |
| `fait_seance[id_coach]` | `dim_coach[id_coach]` | * → 1 | Unique |
| `fait_seance[id_equipement]` | `dim_equipement[id_equipement]` | * → 1 | Unique |
| `fait_seance[type_abonnement]` | `dim_type_abonnement[type_abonnement]` | * → 1 | Unique |
| `fait_abonnement[id_client]` | `dim_client[id_client]` | * → 1 | Unique |
| `fait_abonnement[date_key_debut]` | `dim_temps[date_key]` | * → 1 | Unique (**active**) |
| `fait_abonnement[type_abonnement]` | `dim_type_abonnement[type_abonnement]` | * → 1 | Unique |

**Trois règles à faire respecter :**

- **Une seule relation active** entre `fait_abonnement` et `dim_temps` : celle sur
  `date_key_debut`. Si Power BI en a créé une deuxième sur `date_key_fin`, elle apparaîtra
  en **pointillés** (inactive). Laisse-la ainsi. Pour l'utiliser ponctuellement :
  `CALCULATE([...], USERELATIONSHIP(fait_abonnement[date_key_fin], dim_temps[date_key]))`.
- **Jamais de filtre bidirectionnel** dans un modèle en étoile. Toujours *Unique*.
- **Aucune relation entre les deux tables de faits.** `fait_seance` et `fait_abonnement`
  communiquent *via* les dimensions. C'est tout l'intérêt de l'étoile.

**Masque le bruit** (clic droit sur le champ → *Masquer dans la vue Rapport*) : toutes les
clés techniques `date_key`, `id_salle`, `id_client`, `id_coach`, `id_equipement`,
`date_key_debut`, `date_key_fin`. Elles ne servent qu'aux relations — un utilisateur ne
doit jamais les voir dans le volet Données.

---

## Étape 2 — Marquer la table de dates (sans ça, la Time Intelligence est fausse)

1. Volet **Données** → clic sur `dim_temps`.
2. Ruban **Outils de table** → **Marquer comme table de dates** → colonne **`date`** → OK.

**Puis règle les tris** (sinon tes mois s'afficheront par ordre alphabétique — Août, Avril, Décembre…) :

- `dim_temps[nom_mois]` → **Outils de colonne** → **Trier par colonne** → `mois`
- `dim_temps[nom_jour]` → **Trier par colonne** → `num_jour_semaine`
- `dim_client[tranche_age]` → **Trier par colonne** → `age_client` (approximatif mais suffisant)

---

## Étape 3 — Créer la table des mesures

1. **Accueil** → **Entrer des données** → nomme la table `_Mesures` → **Charger**.
2. Volet Données → déplie `_Mesures` → clic droit sur la colonne `Colonne1` → **Supprimer**.
   (La table reste, vide : c'est normal et voulu.)
3. Clic droit sur `_Mesures` → **Nouvelle mesure** → colle la première mesure de
   `mesures_dax.md` → **Entrée**. Recommence pour chacune.

> L'underscore fait remonter `_Mesures` en tête du volet. Toutes les mesures au même
> endroit : c'est la convention pro, et le correcteur la reconnaîtra.

**Formate-les tout de suite** (ruban *Outils de mesure*, mesure sélectionnée) :

| Type de mesure | Format |
|---|---|
| `CA …`, `ARPU`, `Manque à Gagner` | Nombre décimal, **0 décimale**, séparateur de milliers ✔ |
| Toutes les mesures en `… %` | **Pourcentage**, 1 décimale |
| `Note Moyenne`, `Impact Coach` | Nombre décimal, 2 décimales |
| `Nb …` | Nombre entier, séparateur de milliers ✔ |

**Ordre conseillé** — crée d'abord les 8 mesures de base, elles servent à toutes les autres :
`Nb Séances` → `Nb Séances Présentes` → `Taux de Présence %` → `Nb Clients Actifs` →
`CA Séances (MGA)` → `CA Abonnements (MGA)` → `CA Total (MGA)` → `Note Moyenne`.

**Test immédiat** : pose `CA Abonnements (MGA)` dans une carte. Tu dois lire
**1 569 265 000**. Si tu lis **1 569 385 000**, tu l'as calculée depuis `fait_seance` :
c'est le piège du projet, recommence.

---

## Étape 4 — Construire une page (méthode, à répéter 6 fois)

Prends la page 1 de la maquette. La méthode est toujours la même :

1. **Ruban Insertion** → **Zone de texte** → titre de la page, en haut à gauche.
2. **Bandeau KPI** : clique sur une zone vide du canevas → volet *Visualisations* → icône
   **Carte** → glisse la mesure dans *Champs*. Duplique (Ctrl+C / Ctrl+V) pour les suivantes,
   et change juste le champ. Aligne-les : sélectionne-les toutes → **Format** → **Aligner** →
   *Aligner en haut* + *Distribuer horizontalement*.
3. **Graphiques** : un visuel = un clic sur l'icône, puis on glisse les champs dans les puits
   (*Axe*, *Légende*, *Valeurs*). Le **Mode plan** de la maquette te donne exactement quoi
   mettre où.
4. **Segments** (filtres) : icône **Segment** → glisse `dim_temps[annee]`. Fais-en 3 :
   `annee`, `dim_salle[ville]`, `fait_seance[type_seance]`. Place-les en haut ou dans un
   panneau latéral.
5. **Synchronise-les sur toutes les pages** : sélectionne le segment → ruban **Affichage** →
   coche **Synchroniser les segments** → coche *Synchroniser* et *Visible* pour les 6 pages.

### Les 3 visuels qui demandent une manipulation particulière

**La matrice thermique (page 2)** — le visuel qui rapporte le plus :
- Visuel **Matrice**. Lignes : `dim_temps[nom_jour]`. Colonnes : `fait_seance[plage_horaire]`. Valeurs : `[Taux d'Occupation Pondéré %]`.
- Volet **Format** → **Éléments de cellule** → active **Couleur d'arrière-plan** → *Format par : Dégradé de couleurs* → Minimum **rouge**, Maximum **vert**.
- Résultat : les créneaux creux sautent aux yeux. C'est la page qui débouche sur une décision.

**La jauge d'occupation (page 1)** :
- Visuel **Jauge**. Valeur : `[Taux d'Occupation Pondéré %]`. Valeur cible : crée une mesure `Cible Occupation = 0.75`.

**Les barres empilées 100 % (pages 3 et 5)** :
- Visuel **Histogramme empilé 100 %**. Axe : `dim_temps[annee_mois]`. Légende : `fait_seance[statut_paiement]`. Valeur : `[Nb Séances]`.

---

## Étape 5 — Répéter pour les 6 pages

Renomme chaque onglet en bas (double-clic) :

| Page | Question à laquelle elle répond | Visuel central |
|---|---|---|
| 1. Vue d'ensemble | Est-ce que ça va, oui ou non ? | Courbe CA vs N-1 |
| 2. Fréquentation | Quand mes salles sont-elles vides ? | **Matrice thermique jour × créneau** |
| 3. Revenus | D'où vient l'argent, et lequel n'est jamais encaissé ? | CA par formule + statut de paiement |
| 4. Clients & Santé | À qui je parle ? | Pyramide des âges |
| 5. Coachs & Équipements | Le coaching rapporte-t-il quelque chose ? | Avec coach / sans coach |
| 6. Qualité des données | Peut-on faire confiance aux 5 pages précédentes ? | Journal qualité |

Le détail visuel par visuel est dans `dashboards.md` et, en plus lisible, dans le
**Mode plan** de la maquette.

---

## Étape 6 — Les finitions qui font gagner des points

1. **Extraction (drill-through)** : nouvelle page « Détail salle » → glisse
   `dim_salle[nom_salle]` dans le puits *Extraction* → ajoute-y un tableau détaillé.
   Sur les autres pages, clic droit sur une salle → *Explorer les données* → tu atterris sur
   la page filtrée. Effet garanti en démonstration.
2. **Info-bulle personnalisée** : nouvelle page → **Format de page** → Taille : *Info-bulle* →
   coche *Autoriser l'utilisation comme info-bulle* → construis-y 2-3 cartes. Puis, sur un
   visuel : **Format** → **Info-bulles** → *Type : Page de rapport*.
3. **Thème** : ruban **Affichage** → **Thèmes** → un thème sobre. Deux couleurs d'accent, pas dix.
4. **Q&R** : sur la page 1, visuel **Questions et réponses**. Ajoute des synonymes
   (Modélisation → *Termes linguistiques*) : « chiffre d'affaires » → `CA Total (MGA)`.
5. **Publier** : **Accueil** → **Publier** → *Mon espace de travail*. Nécessite un compte
   Microsoft professionnel ou scolaire.

---

## Étape 7 — Le contrôle final (fais-le AVANT la soutenance)

Compare tes visuels aux chiffres sortis directement de PostgreSQL. Si un écart apparaît, le
DAX est faux — pas la base.

```sql
SELECT * FROM dw.v_kpi_global;            -- cartes de la page 1
SELECT * FROM dw.v_kpi_salle;             -- classement des salles
SELECT * FROM dw.v_kpi_revenus_mensuel;   -- courbe de CA
SELECT * FROM dw.v_kpi_impact_coach;      -- page 5
SELECT * FROM dw.v_kpi_qualite;           -- page 6
```

| Ce que doit afficher ton rapport | Valeur attendue |
|---|---|
| `Nb Séances` | 12 000 |
| `Nb Clients Actifs` | 4 538 |
| `CA Abonnements (MGA)` | **1 569 265 000** (⚠️ pas 1 569 385 000) |
| `CA Séances (MGA)` | 9 985 000 |
| `Taux de Présence %` | 49,9 % |
| `Note Moyenne` | 3,02 |
| `Impact Coach sur Note` | +0,02 (soit : aucun effet) |

---

## Ce qu'il faut dire à l'oral

Trois phrases, dans cet ordre :

1. **Le modèle** — « Deux tables de faits, parce qu'il y a deux grains : une séance n'est pas
   un contrat. Sommer `cout_abonnement` depuis les séances gonfle le CA du nombre de visites. »
2. **La qualité** — « PostgreSQL a rejeté des lignes que mon nettoyage Python laissait passer :
   un âge de −10 ans, une séance de −30 minutes. Les contraintes `CHECK` ne sont pas de la
   décoration, ce sont les tests unitaires de la base. »
3. **L'honnêteté** — « Les données sont générées aléatoirement : 3,03 avec coach contre 3,01
   sans coach, c'est du bruit. Je ne construis pas un récit qui n'existe pas ; ce que je livre,
   c'est une chaîne fiable, pas une conclusion inventée. »

C'est la troisième qui fait la différence.
