"""load.py — ETAPE L (Load) : chargement du modele en etoile dans PostgreSQL.

Pourquoi COPY plutot que to_sql() ou des INSERT ?
  - INSERT   : un aller-retour reseau par ligne -> lent
  - to_sql() : pratique, mais cree des types approximatifs (TEXT partout)
  - COPY     : flux cote serveur, 10 a 100x plus rapide, ET il respecte le schema
               que NOUS avons defini (types, CHECK, cles etrangeres).
Le schema reste maitre : si une donnee sale passe, PostgreSQL la REJETTE. C'est voulu.
Tout se fait dans UNE transaction : soit tout passe, soit rien (jamais de base a moitie chargee)."""
import io
import logging
import pandas as pd
import psycopg2
from psycopg2 import sql
from config import PG, SCHEMA_DW, SQL_DIR

log = logging.getLogger(__name__)

# ORDRE OBLIGATOIRE : les dimensions d'abord, car les faits pointent vers elles.
ORDRE_CHARGEMENT = ["dim_temps", "dim_salle", "dim_client", "dim_coach",
                    "dim_type_abonnement", "dim_equipement",
                    "fait_abonnement", "fait_seance", "journal_qualite"]


def connexion():
    c = psycopg2.connect(**PG)
    c.autocommit = False
    return c


def executer_script(conn, fichier: str) -> None:
    with conn.cursor() as cur:
        cur.execute((SQL_DIR / fichier).read_text(encoding="utf-8"))
    conn.commit()
    log.info("SQL : %s exécuté", fichier)


def _copier(cur, table: str, df: pd.DataFrame) -> None:
    """COPY ... FROM STDIN : le DataFrame est serialise en TSV en memoire."""
    tampon = io.StringIO()
    df.to_csv(tampon, index=False, header=False, sep="\t", na_rep="\\N", date_format="%Y-%m-%d")
    tampon.seek(0)
    req = sql.SQL(
        "COPY {}.{} ({}) FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t', NULL '\\N')"
    ).format(sql.Identifier(SCHEMA_DW), sql.Identifier(table),
             sql.SQL(", ").join(map(sql.Identifier, list(df.columns))))
    cur.copy_expert(req, tampon)


def charger(tables: dict, recreer_schema: bool = True) -> None:
    conn = connexion()
    try:
        if recreer_schema:
            executer_script(conn, "01_schema.sql")
        with conn.cursor() as cur:
            for nom in ORDRE_CHARGEMENT:
                if nom not in tables:
                    continue
                df = tables[nom].copy()
                cur.execute("SELECT column_name FROM information_schema.columns "
                            "WHERE table_schema=%s AND table_name=%s", (SCHEMA_DW, nom))
                cibles = {r[0] for r in cur.fetchall()}
                df = df[[c for c in df.columns if c in cibles]]   # colonnes de travail ignorees
                _copier(cur, nom, df)
                log.info("LOAD | %-20s : %6d lignes chargées", nom, len(df))
        conn.commit()
        log.info("LOAD : COMMIT — chargement réussi.")
        executer_script(conn, "02_vues_kpi.sql")
        verifier(conn)
    except Exception:
        conn.rollback()
        log.error("LOAD : ROLLBACK — rien n'a été écrit (transaction annulée).")
        raise
    finally:
        conn.close()


def verifier(conn) -> None:
    """Reconciliation : on relit ce qu'on vient d'ecrire."""
    with conn.cursor() as cur:
        log.info("--- VÉRIFICATION POST-CHARGEMENT ---")
        for nom in ORDRE_CHARGEMENT:
            cur.execute(sql.SQL("SELECT count(*) FROM {}.{}").format(
                sql.Identifier(SCHEMA_DW), sql.Identifier(nom)))
            log.info("CHECK | %-20s : %6d lignes en base", nom, cur.fetchone()[0])
        cur.execute(f"""
            SELECT (SELECT count(*) FROM {SCHEMA_DW}.fait_seance),
                   (SELECT count(DISTINCT id_client) FROM {SCHEMA_DW}.fait_seance),
                   (SELECT sum(revenu_seance) FROM {SCHEMA_DW}.fait_seance),
                   (SELECT sum(cout_abonnement) FROM {SCHEMA_DW}.fait_abonnement)""")
        ns, nc, cas, caa = cur.fetchone()
        log.info("CHECK | %s séances | %s clients | CA séances = %s MGA | CA abonnements = %s MGA",
                 ns, nc, f"{cas:,}".replace(",", " "), f"{caa:,}".replace(",", " "))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    from extract import extraire
    from transform import transformer
    charger(transformer(extraire()))
