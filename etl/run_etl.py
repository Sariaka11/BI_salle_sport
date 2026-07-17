"""run_etl.py — ORCHESTRATEUR : E -> T -> L en une commande.
   python etl/run_etl.py             pipeline complet (PostgreSQL)
   python etl/run_etl.py --csv-only  s'arrete apres le Transform (sans base)"""
import argparse
import logging
import sys
from datetime import datetime

from extract import extraire
from transform import transformer


def main() -> int:
    p = argparse.ArgumentParser(description="Pipeline ETL — salles de sport")
    p.add_argument("--csv-only", action="store_true",
                   help="S'arrête après le Transform, sans connexion PostgreSQL")
    args = p.parse_args()

    logging.basicConfig(level=logging.INFO, datefmt="%H:%M:%S",
                        format="%(asctime)s | %(levelname)-5s | %(message)s")
    log = logging.getLogger("ETL")
    t0 = datetime.now()
    log.info("=" * 72)
    log.info("PIPELINE ETL — SALLES DE SPORT")
    log.info("=" * 72)
    try:
        tables = transformer(extraire())            # E puis T
        if args.csv_only:
            log.info("Mode --csv-only : chargement PostgreSQL ignoré.")
        else:
            from load import charger
            charger(tables)                          # L
        log.info("=" * 72)
        log.info("SUCCÈS en %.1f s", (datetime.now() - t0).total_seconds())
        return 0
    except Exception as e:
        log.exception("ÉCHEC du pipeline : %s", e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
