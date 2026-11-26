import logging

import pandas as pd
from psycopg2.extras import execute_values

from src.load.db_connection import conectar


def _tipo_sql(serie: pd.Series, nombre: str) -> str:
    if nombre == "fecha":
        return "DATE"
    if pd.api.types.is_bool_dtype(serie):
        return "BOOLEAN"
    if pd.api.types.is_integer_dtype(serie):
        return "BIGINT"
    if pd.api.types.is_float_dtype(serie):
        return "DOUBLE PRECISION"
    return "TEXT"


def _filas(df: pd.DataFrame) -> list:
    """NaN -> None (NULL en Postgres) y tipos de numpy -> tipos nativos de Python."""
    filas = []
    for fila in df.itertuples(index=False, name=None):
        filas.append(tuple(
            None if pd.isna(v) else (v.item() if hasattr(v, "item") else v) for v in fila
        ))
    return filas


def _cargar_tabla(cur, esquema: str, tabla: str, df: pd.DataFrame, llave: list) -> None:
    columnas = ", ".join(f'"{c}" {_tipo_sql(df[c], c)}' for c in df.columns)
    pk = ", ".join(f'"{c}"' for c in llave)
    nombres = ", ".join(f'"{c}"' for c in df.columns)

    #carga completa: la tabla se reemplaza con lo que acaba de generar el ETL
    cur.execute(f'DROP TABLE IF EXISTS {esquema}."{tabla}"')
    cur.execute(f'CREATE TABLE {esquema}."{tabla}" ({columnas}, PRIMARY KEY ({pk}))')
    execute_values(cur, f'INSERT INTO {esquema}."{tabla}" ({nombres}) VALUES %s', _filas(df), page_size=1000)

    cur.execute(f'SELECT count(*) FROM {esquema}."{tabla}"')
    n = cur.fetchone()[0]
    print(f"{esquema}.{tabla}: {n} filas cargadas")
    logging.info(f"Carga {esquema}.{tabla}: {n} filas")


def cargar_datos(df_gold: pd.DataFrame, df_integrado: pd.DataFrame, config: dict) -> None:

    cfg = config["load"]

    if cfg["modo"] == "simulado":
        print("Simulando carga...")
        print(f"Se cargarian {df_gold.shape[0]} filas y {df_gold.shape[1]} columnas al datawarehouse")
        return

    esquema = cfg["esquema"]
    df_kpis = pd.read_csv(config["paths"]["kpis_file"], dtype=str)

    tablas = [
        ("gold_jugadores", df_gold, ["player_id"]),
        ("silver_jugador_partido", df_integrado, ["match_id", "player_id"]),
        ("kpis_resumen", df_kpis, ["kpi"]),
    ]

    conn = conectar()
    try:
        with conn:                          #si todo sale bien hace commit; si algo falla, rollback
            with conn.cursor() as cur:
                cur.execute(f"CREATE SCHEMA IF NOT EXISTS {esquema}")
                for tabla, df, llave in tablas:
                    _cargar_tabla(cur, esquema, tabla, df, llave)
    finally:
        conn.close()

    print("Carga a PostgreSQL finalizada")