"""extract.py — ETAPE E (Extract).
Lit le CSV source tel quel et journalise un profil brut.
Regle d'or : on n'ecrit JAMAIS dans le fichier source."""
import logging
import pandas as pd
from config import FICHIER_SOURCE

log = logging.getLogger(__name__)


def extraire() -> pd.DataFrame:
    """Charge le CSV en forcant tout en texte : le typage est le role du Transform."""
    if not FICHIER_SOURCE.exists():
        raise FileNotFoundError(f"Fichier source introuvable : {FICHIER_SOURCE}")
    df = pd.read_csv(FICHIER_SOURCE, dtype=str, keep_default_na=True)
    log.info("EXTRACT : %s lignes x %s colonnes lues depuis %s",
             df.shape[0], df.shape[1], FICHIER_SOURCE.name)
    log.info("EXTRACT : doublons id_seance = %s", df["id_seance"].duplicated().sum())
    log.info("EXTRACT : valeurs manquantes = %s", df.isna().sum()[lambda s: s > 0].to_dict())
    return df


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    print(extraire().head())
