import json
import logging
import os
import time

import pandas as pd
import requests


def _pedir_json(url: str, timeout: int, reintentos: int):

    for intento in range(1, reintentos + 1):
        try:
            respuesta = requests.get(url, timeout=timeout)
            respuesta.raise_for_status()
            return respuesta.json()
        except requests.RequestException as error:
            logging.warning(f"Intento {intento}/{reintentos} fallido: {error}")
            if intento == reintentos:
                raise
            time.sleep(2 * intento)


def _guardar_bronze(datos, ruta: str) -> None:

    #esta es la respuesta de la API tal cual, para el dataset bronze
    with open(ruta, "w", encoding="utf-8") as archivo:
        json.dump(datos, archivo, ensure_ascii=False)


def extraer_datos_api(config: dict) -> tuple[pd.DataFrame, pd.DataFrame]:

    logging.info("Proceso de extraccion de datos desde la API REST (OpenLigaDB)")

    api = config["sources"]["api_openligadb"]
    bronze_dir = config["paths"]["bronze_dir"]

    #una sola llamada: todos los partidos de la liga y temporada, con goles incluidos
    url = f"{api['base_url']}/getmatchdata/{api['liga']}/{api['temporada']}"
    datos = _pedir_json(url, api["timeout"], api["reintentos"])

    if not isinstance(datos, list) or len(datos) == 0:
        raise ValueError(f"Respuesta inesperada de la API (se esperaba una lista de partidos): {str(datos)[:200]}")

    _guardar_bronze(datos, os.path.join(bronze_dir, f"api_{api['liga']}_{api['temporada']}.json"))
    logging.info(f"Partidos recibidos de la API: {len(datos)}")

    #formato plano: una fila por partido y una fila por gol (sin corregir nada, eso es del silver)
    partidos, goles = [], []
    for p in datos:
        partidos.append({
            "matchID": p.get("matchID"),
            "matchDateTime": p.get("matchDateTime"),
            "matchDateTimeUTC": p.get("matchDateTimeUTC"),
            "leagueSeason": p.get("leagueSeason"),
            "groupOrderID": (p.get("group") or {}).get("groupOrderID"),
            "team1Id": (p.get("team1") or {}).get("teamId"),
            "team1Name": (p.get("team1") or {}).get("teamName"),
            "team2Id": (p.get("team2") or {}).get("teamId"),
            "team2Name": (p.get("team2") or {}).get("teamName"),
            "matchIsFinished": p.get("matchIsFinished"),
            "matchResults": p.get("matchResults") or [],
        })
        for g in p.get("goals") or []:
            goles.append({
                "matchID": p.get("matchID"),
                "goalID": g.get("goalID"),
                "scoreTeam1": g.get("scoreTeam1"),
                "scoreTeam2": g.get("scoreTeam2"),
                "matchMinute": g.get("matchMinute"),
                "goalGetterID": g.get("goalGetterID"),
                "goalGetterName": g.get("goalGetterName"),
                "scoringTeamId": g.get("scoringTeamId"),
                "isPenalty": g.get("isPenalty"),
                "isOwnGoal": g.get("isOwnGoal"),
            })

    df_partidos = pd.DataFrame(partidos)
    df_goles = pd.DataFrame(goles)

    logging.info(f"API extraida: {df_partidos.shape[0]} partidos | {df_goles.shape[0]} goles")

    return df_partidos, df_goles
