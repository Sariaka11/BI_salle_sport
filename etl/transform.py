"""transform.py — ETAPE T (Transform)
1) Nettoyage avec journal de qualite : chaque correction est tracee et chiffree.
2) Modelisation en SCHEMA EN ETOILE : le format que Power BI attend."""
import logging
import numpy as np
import pandas as pd
from config import DATA_PROCESSED

log = logging.getLogger(__name__)


# ============================ OUTILS DE NETTOYAGE ============================
def _heure_valide(s: pd.Series) -> pd.Series:
    """Le dataset contient des heures de fin type '24:07' -> invalides."""
    return s.str.match(r"^([01]\d|2[0-3]):[0-5]\d$", na=False)


def _minutes_depuis_minuit(s: pd.Series) -> pd.Series:
    p = s.str.split(":", expand=True)
    return pd.to_numeric(p[0], errors="coerce") * 60 + pd.to_numeric(p[1], errors="coerce")


def _tranche_age(age):
    return pd.cut(age, bins=[0, 24, 34, 44, 54, 64, 200],
                  labels=["18-24", "25-34", "35-44", "45-54", "55-64", "65+"]).astype("string")


def _categorie_imc(imc):
    """Classification OMS."""
    return pd.cut(imc, bins=[0, 18.5, 25, 30, 35, 100],
                  labels=["Insuffisance pondérale", "Corpulence normale", "Surpoids",
                          "Obésité modérée", "Obésité sévère"], right=False).astype("string")


def _plage_horaire(m):
    cond = [m < 6*60, m < 12*60, m < 14*60, m < 18*60, m < 22*60]
    lib = ["Nuit (00h-06h)", "Matin (06h-12h)", "Midi (12h-14h)",
           "Après-midi (14h-18h)", "Soirée (18h-22h)"]
    return pd.Series(np.select(cond, lib, default="Nuit (22h-24h)"), index=m.index, dtype="string")


def _saison_australe(mois):
    """Madagascar = hemisphere sud : Dec-Fev = Ete, Juin-Aout = Hiver."""
    mp = {12: "Été", 1: "Été", 2: "Été", 3: "Automne", 4: "Automne", 5: "Automne",
          6: "Hiver", 7: "Hiver", 8: "Hiver", 9: "Printemps", 10: "Printemps", 11: "Printemps"}
    return mois.map(mp).astype("string")


# ================================ NETTOYAGE =================================
def nettoyer(df: pd.DataFrame):
    journal = []

    def dq(controle, masque, action):
        n = int(masque.sum())
        journal.append({"controle": controle, "nb_lignes_touchees": n, "action": action})
        log.info("DQ | %-44s : %5d lignes -> %s", controle, n, action)

    df = df.copy()

    # 1. Doublons
    dup = df.duplicated(subset=["id_seance"], keep="first")
    dq("Doublons sur id_seance", dup, "suppression")
    df = df[~dup].copy()

    # 2. Texte : on enleve les espaces parasites
    for c in df.select_dtypes(include=["object", "string"]).columns:
        df[c] = df[c].astype("string").str.strip()

    # 3. Typage numerique
    for c in ["duree_minutes", "age_client", "frequence_visites", "capacite_salle",
              "nombre_participants", "cout_abonnement", "revenu_seance", "note_satisfaction",
              "calories_brulees", "poids_client", "taille_client", "imc", "taux_occupation"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")

    # 4. Dates
    for c in ["date_seance", "date_abonnement", "date_expiration_abonnement"]:
        df[c] = pd.to_datetime(df[c], format="mixed", errors="coerce")
    dq("Date de séance illisible", df["date_seance"].isna(), "ligne rejetée")
    df = df[df["date_seance"].notna()].copy()
    inc = (df["date_expiration_abonnement"] < df["date_abonnement"])
    dq("Expiration < souscription", inc, "flag qualité")
    df["flag_dates_abo_incoherentes"] = inc

    # 5. Heures et durées : deux colonnes qui doivent se confirmer l'une l'autre.
    #    La source contient des heures de fin type '24:07' ET des durées négatives (-30 min).
    #    Stratégie : chaque colonne répare l'autre quand elle est fiable.
    debut = _minutes_depuis_minuit(df["heure_debut"])
    df["minutes_debut"] = debut
    h_fin_ok = _heure_valide(df["heure_fin"])
    duree_depuis_heures = (_minutes_depuis_minuit(df["heure_fin"]) - debut) % (24 * 60)
    duree_depuis_heures = duree_depuis_heures.where(h_fin_ok)

    # 5a. Durée implausible (<= 0 ou > 300 min) -> on la reconstruit depuis les heures
    d_ko = df["duree_minutes"].isna() | ~df["duree_minutes"].between(5, 300)
    dq("Durée de séance implausible (ex: -30 min)", d_ko,
       "recalculée depuis heure_debut/heure_fin, sinon NULL")
    df["flag_duree_corrigee"] = d_ko
    df["duree_minutes"] = df["duree_minutes"].where(~d_ko, duree_depuis_heures)
    df.loc[df["duree_minutes"].notna() & ~df["duree_minutes"].between(5, 300),
           "duree_minutes"] = pd.NA

    # 5b. Heure de fin invalide -> on la reconstruit depuis heure_debut + durée
    h_ko = ~h_fin_ok
    dq("Heure de fin invalide (ex: 24:07)", h_ko, "recalculée = début + durée")
    df["flag_heure_fin_corrigee"] = h_ko
    fin = (debut + df["duree_minutes"]) % (24 * 60)
    propre = ((fin // 60).astype("Int64").astype(str).str.zfill(2) + ":"
              + (fin % 60).astype("Int64").astype(str).str.zfill(2))
    df["heure_fin"] = df["heure_fin"].where(~h_ko, propre)

    # 6. Note hors bareme 1-5 (le dataset contient -1, 0, 6, 10)
    ko = df["note_satisfaction"].notna() & ~df["note_satisfaction"].between(1, 5)
    dq("Note de satisfaction hors barème 1-5", ko, "mise à NULL (aucune imputation)")
    df["flag_note_invalide"] = ko
    df.loc[ko, "note_satisfaction"] = pd.NA

    # 6 bis. Âge implausible : le dataset contient des âges négatifs (-10 ans !).
    #        C'est PostgreSQL qui l'a révélé via la contrainte CHECK (age BETWEEN 10 AND 120).
    age_ko = df["age_client"].notna() & ~df["age_client"].between(10, 120)
    dq("Âge implausible (hors 10-120 ans)", age_ko, "mis à NULL")
    df["flag_age_invalide"] = age_ko
    df.loc[age_ko, "age_client"] = pd.NA

    # 6 ter. Poids / taille implausibles
    pt_ko = (~df["poids_client"].between(30, 250).fillna(False)
             | ~df["taille_client"].between(1.20, 2.30).fillna(False))
    dq("Poids ou taille implausible", pt_ko, "mis à NULL (IMC recalculé sur NULL)")
    df.loc[pt_ko, ["poids_client", "taille_client"]] = pd.NA

    # 7. Taux d'occupation : on RECALCULE, on ne fait pas confiance a la source
    taux = (df["nombre_participants"] / df["capacite_salle"] * 100).round(1)
    ecart = ((taux - df["taux_occupation"]).abs() > 1).fillna(False)
    dq("Taux d'occupation incohérent (>1 pt)", ecart, "remplacé par le taux recalculé")
    df["flag_taux_recalcule"] = ecart
    df["taux_occupation"] = taux
    surb = df["nombre_participants"] > df["capacite_salle"]
    dq("Participants > capacité (surbooking)", surb, "flag qualité")
    df["flag_surbooking"] = surb

    # 8. IMC recalcule + outliers IQR
    imc = (df["poids_client"] / (df["taille_client"] ** 2)).round(1)
    dq("IMC incohérent avec poids/taille", ((imc - df["imc"]).abs() > 0.5).fillna(False), "recalculé")
    df["imc"] = imc
    q1, q3 = df["imc"].quantile([0.25, 0.75])
    iqr = q3 - q1
    out = ((df["imc"] < q1 - 1.5*iqr) | (df["imc"] > q3 + 1.5*iqr)).fillna(False)
    dq("IMC hors bornes IQR (outlier)", out, "conservé + flag (valeur plausible)")
    df["flag_imc_outlier"] = out

    # 9. Manquants : imputation METIER, pas aveugle.
    #    Pas de coach n'est pas une donnee manquante : c'est une information.
    df["id_coach"] = df["id_coach"].fillna("COACH-000")
    df["specialite_coach"] = df["specialite_coach"].fillna("Sans coach")
    df = df.drop(columns=["nom_coach"], errors="ignore")  # corrompu : 102 noms pour 1 id_coach
    present = df["presence"].eq("Présent")
    df["absent_justifie"] = df["absent_justifie"].fillna(
        pd.Series(np.where(present, "Non applicable", "Non renseigné"), index=df.index))
    df["motif_absence"] = df["motif_absence"].fillna(
        pd.Series(np.where(present, "Non applicable", "Non renseigné"), index=df.index))

    # 10. RGPD (identites nominatives inutiles aux KPI) + colonnes redondantes
    df = df.drop(columns=["nom_client", "prenom_client", "jour", "mois", "annee", "saison",
                          "musculation_cardio_yoga_crossfit",
                          "perte_poids_musculation_endurance"], errors="ignore")
    df["anomalie"] = df["anomalie"].astype("string").str.lower().isin(["true", "1", "oui"])

    # 11. Colonnes calculees exploitees dans les dashboards
    df["plage_horaire"] = _plage_horaire(df["minutes_debut"])
    df["tranche_age"] = _tranche_age(df["age_client"]).fillna("Non renseigné")
    df["categorie_imc"] = _categorie_imc(df["imc"]).fillna("Non renseigné")
    df["calories_par_minute"] = (df["calories_brulees"] / df["duree_minutes"]).round(2)
    df["est_present"] = present
    df["est_paye"] = df["statut_paiement"].eq("Payé")
    df["places_libres"] = df["capacite_salle"] - df["nombre_participants"]

    log.info("TRANSFORM : %s lignes propres conservées", len(df))
    return df, pd.DataFrame(journal)


# ========================= MODELISATION EN ETOILE ===========================
def construire_etoile(df: pd.DataFrame) -> dict:
    t = {}

    # --- DIM_TEMPS : calendrier CONTINU (obligatoire pour la Time Intelligence DAX)
    # Le calendrier doit couvrir TOUTES les dates du modèle, pas seulement les séances :
    # certains abonnements sont souscrits AVANT la première séance (dès 2021) et expirent
    # après la dernière. Sinon PostgreSQL rejette la clé étrangère date_key -> dim_temps.
    d0 = min(df["date_seance"].min(), df["date_abonnement"].min()).normalize()
    d1 = max(df["date_seance"].max(), df["date_expiration_abonnement"].max()).normalize()
    cal = pd.DataFrame({"date": pd.date_range(d0, d1, freq="D")})
    mfr = {1: "Janvier", 2: "Février", 3: "Mars", 4: "Avril", 5: "Mai", 6: "Juin", 7: "Juillet",
           8: "Août", 9: "Septembre", 10: "Octobre", 11: "Novembre", 12: "Décembre"}
    jfr = {0: "Lundi", 1: "Mardi", 2: "Mercredi", 3: "Jeudi", 4: "Vendredi", 5: "Samedi", 6: "Dimanche"}
    cal["date_key"] = cal["date"].dt.strftime("%Y%m%d").astype(int)
    cal["annee"] = cal["date"].dt.year
    cal["trimestre"] = cal["date"].dt.quarter
    cal["libelle_trimestre"] = "T" + cal["trimestre"].astype(str)
    cal["mois"] = cal["date"].dt.month
    cal["nom_mois"] = cal["mois"].map(mfr)
    cal["annee_mois"] = cal["date"].dt.strftime("%Y-%m")
    cal["jour"] = cal["date"].dt.day
    cal["num_jour_semaine"] = cal["date"].dt.weekday + 1
    cal["nom_jour"] = cal["date"].dt.weekday.map(jfr)
    cal["semaine_iso"] = cal["date"].dt.isocalendar().week.astype(int)
    cal["est_weekend"] = cal["date"].dt.weekday >= 5
    cal["saison"] = _saison_australe(cal["mois"])
    t["dim_temps"] = cal

    # --- DIM_SALLE
    t["dim_salle"] = (df[["id_salle", "nom_salle", "ville", "region", "type_salle", "capacite_salle"]]
                      .drop_duplicates("id_salle").sort_values("id_salle").reset_index(drop=True))

    # --- DIM_CLIENT : age/poids varient d'une seance a l'autre dans la source.
    #     Convention : PHOTO A LA DERNIERE SEANCE CONNUE (SCD type 1).
    # ATTENTION : groupby().last() prend la dernière valeur NON NULLE colonne par colonne
    # -> il mélangerait des attributs issus de séances différentes. tail(1) prend la
    # dernière LIGNE ENTIÈRE : c'est cohérent.
    dern = df.sort_values("date_seance").groupby("id_client", as_index=False).tail(1)
    t["dim_client"] = dern[["id_client", "genre_client", "age_client", "tranche_age",
                            "poids_client", "taille_client", "imc", "categorie_imc",
                            "objectif_client", "frequence_visites", "frequentation_salle",
                            "statut_abonnement"]].rename(
        columns={"statut_abonnement": "statut_abonnement_actuel"}).reset_index(drop=True)

    # --- DIM_COACH (specialite majoritaire : la source est bruitee)
    co = df.groupby("id_coach")["specialite_coach"].agg(lambda s: s.mode().iat[0]).reset_index()
    co["est_coach_reel"] = co["id_coach"].ne("COACH-000")
    t["dim_coach"] = co.sort_values("id_coach").reset_index(drop=True)

    # --- DIM_TYPE_ABONNEMENT
    duree = {"À la séance": 1, "Mensuel": 30, "Trimestriel": 90, "Semestriel": 180,
             "Annuel": 365, "Illimité": 30}
    ab = (df[["type_abonnement", "cout_abonnement"]]
          .drop_duplicates("type_abonnement").sort_values("cout_abonnement"))
    ab["duree_theorique_jours"] = ab["type_abonnement"].map(duree).fillna(30).astype(int)
    ab["cout_par_jour"] = (ab["cout_abonnement"] / ab["duree_theorique_jours"]).round(0)
    t["dim_type_abonnement"] = ab.reset_index(drop=True)

    # --- DIM_EQUIPEMENT
    fam = {"Tapis de course": "Cardio", "Vélo elliptique": "Cardio", "Rameur": "Cardio",
           "Corde à sauter": "Cardio", "Haltères": "Musculation",
           "Banc de musculation": "Musculation", "Machine à press": "Musculation",
           "Kettlebells": "Cross-training", "Sac de boxe": "Cross-training",
           "Tapis de yoga": "Bien-être"}
    eq = pd.DataFrame({"equipement": sorted(df["equipement_utilise"].dropna().unique())})
    eq.insert(0, "id_equipement", range(1, len(eq) + 1))
    eq["famille_equipement"] = eq["equipement"].map(fam).fillna("Autre")
    t["dim_equipement"] = eq

    # --- FAIT_ABONNEMENT  <<< POINT CLE DU PROJET >>>
    # cout_abonnement est repete sur CHAQUE seance du client. Le sommer dans fait_seance
    # gonflerait le CA (1,57 milliard MGA au lieu du montant reel). On isole donc
    # 1 ligne = 1 contrat (client + type + date de souscription + date d'expiration).
    ct = (df[["id_client", "type_abonnement", "cout_abonnement", "date_abonnement",
              "date_expiration_abonnement", "statut_abonnement", "mode_paiement"]]
          .dropna(subset=["date_abonnement"])
          .drop_duplicates(subset=["id_client", "type_abonnement", "date_abonnement",
                                   "date_expiration_abonnement"]).reset_index(drop=True))
    ct.insert(0, "id_abonnement", ["ABO-" + str(i).zfill(6) for i in range(1, len(ct) + 1)])
    ct["date_key_debut"] = ct["date_abonnement"].dt.strftime("%Y%m%d").astype(int)
    ct["date_key_fin"] = ct["date_expiration_abonnement"].dt.strftime("%Y%m%d").astype("Int64")
    ct["duree_reelle_jours"] = (ct["date_expiration_abonnement"] - ct["date_abonnement"]).dt.days
    t["fait_abonnement"] = ct

    # --- FAIT_SEANCE
    f = df.merge(eq, left_on="equipement_utilise", right_on="equipement", how="left")
    f["date_key"] = f["date_seance"].dt.strftime("%Y%m%d").astype(int)
    t["fait_seance"] = f[["id_seance", "date_key", "id_salle", "id_client", "id_coach",
                          "type_abonnement", "id_equipement",
                          "heure_debut", "heure_fin", "plage_horaire", "type_seance",
                          "niveau_difficulte", "coach_present", "etat_equipement", "presence",
                          "absent_justifie", "motif_absence", "satisfaction_client",
                          "mode_paiement", "statut_paiement",
                          "duree_minutes", "calories_brulees", "calories_par_minute",
                          "nombre_participants", "capacite_salle", "places_libres",
                          "taux_occupation", "revenu_seance", "note_satisfaction",
                          "est_present", "est_paye",
                          "anomalie", "flag_heure_fin_corrigee", "flag_duree_corrigee", "flag_note_invalide",
                          "flag_taux_recalcule", "flag_surbooking", "flag_imc_outlier",
                          "flag_dates_abo_incoherentes"]].reset_index(drop=True)

    for n, tab in t.items():
        log.info("ÉTOILE | %-20s : %6d lignes x %2d colonnes", n, len(tab), tab.shape[1])
    return t


def transformer(df_brut: pd.DataFrame) -> dict:
    df, journal = nettoyer(df_brut)
    tables = construire_etoile(df)
    tables["journal_qualite"] = journal
    for nom, tab in tables.items():
        tab.to_csv(DATA_PROCESSED / f"{nom}.csv", index=False, encoding="utf-8-sig")
    log.info("TRANSFORM : CSV du modèle en étoile écrits dans %s", DATA_PROCESSED)
    return tables


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    from extract import extraire
    transformer(extraire())
