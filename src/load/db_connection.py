import os

import psycopg2
from dotenv import load_dotenv

VARIABLES = ("PGHOST", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD")


def conectar():
    load_dotenv()   #lee el archivo .env de la carpeta desde donde ejecutas python

    faltan = [v for v in VARIABLES if not os.getenv(v)]
    if faltan:
        raise EnvironmentError(f"Faltan variables en el .env: {faltan}")

    conn = psycopg2.connect(
        host=os.environ["PGHOST"],
        port=os.environ["PGPORT"],
        dbname=os.environ["PGDATABASE"],
        user=os.environ["PGUSER"],
        password=os.environ["PGPASSWORD"],
    )
    print("Conexion exitosa")
    return conn