"""config.py — Parametres centraux du projet BI "Salles de sport".
Les identifiants viennent du fichier .env, jamais du code : bonne pratique attendue."""
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_RAW = BASE_DIR / "data" / "raw"
DATA_PROCESSED = BASE_DIR / "data" / "processed"
SQL_DIR = BASE_DIR / "sql"
FICHIER_SOURCE = DATA_RAW / "data_les_salles_sportifs.csv"
DATA_PROCESSED.mkdir(parents=True, exist_ok=True)

load_dotenv(BASE_DIR / ".env")

PG = {
    "host": os.getenv("PG_HOST", "localhost"),
    "port": int(os.getenv("PG_PORT", 5432)),
    "dbname": os.getenv("PG_DATABASE", "bi_salles_sport"),
    "user": os.getenv("PG_USER", "postgres"),
    "password": os.getenv("PG_PASSWORD", "postgres"),
}
PG_URL = (f"postgresql+psycopg2://{PG['user']}:{PG['password']}"
          f"@{PG['host']}:{PG['port']}/{PG['dbname']}")
SCHEMA_DW = "dw"
