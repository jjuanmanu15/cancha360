"""Prueba del pipeline SIN internet: en lugar de llamar a la API y a GitHub, sirve archivos guardados en tests/fixtures.

- tests/fixtures/api_bl1_2023_muestra.json: 12 partidos REALES de la respuesta de OpenLigaDB (recortada a los campos que usa el ETL).
  7 tienen contraparte en StatsBomb y 5 no; incluye casos sucios reales (fila de gol vacia, gol sin minuto, autogoles, nombres en distintos formatos).
- tests/fixtures/statsbomb/: 7 partidos REALES de StatsBomb Open Data (eventos recortados a los campos que usa el ETL).
Se ejecuta en una carpeta temporal, asi que no toca tu data/ real.

Uso (desde la raiz del proyecto):  python tests/prueba_offline.py
"""
import json
import os
import shutil
import sys
import tempfile

import pandas as pd

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

import requests  #noqa: E402

FIX = os.path.join(RAIZ, "tests", "fixtures")


class _Resp:
    def __init__(self, cuerpo):
        self._c = cuerpo

    def raise_for_status(self):
        pass

    def json(self):
        return self._c


def _get_falso(url, params=None, timeout=None):
    if "api.openligadb.de" in url:
        ruta = os.path.join(FIX, "api_bl1_2023_muestra.json")
    else:
        rel = url.split("/open-data/master/data/")[1]               #competitions.json | matches/9/281.json | lineups/ID.json | events/ID.json
        ruta = os.path.join(FIX, "statsbomb", rel.replace("matches/9/281", "matches/9_281"))
    with open(ruta, "r", encoding="utf-8") as f:
        return _Resp(json.load(f))


def main():
    tmp = tempfile.mkdtemp()
    shutil.copytree(os.path.join(RAIZ, "config"), os.path.join(tmp, "config"))
    os.chdir(tmp)
    requests.get = _get_falso

    import main as pipeline
    pipeline.main()

    print("\nArchivos generados en", tmp)
    for carpeta in ("bronze", "silver", "gold"):
        print(carpeta, sorted(os.listdir(os.path.join("data", carpeta))))
    print(pd.read_csv("data/gold/gold_final.csv").head(8).T.to_string())
    print(pd.read_csv("data/gold/kpis_resumen.csv").to_string())


if __name__ == "__main__":
    main()
