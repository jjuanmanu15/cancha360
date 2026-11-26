import json
import logging
import os
import time

import pandas as pd
import requests


def _leer_json(ruta_relativa: str, cfg: dict, bronze_dir: str):
    """Devuelve el JSON de un archivo del repo. Si ya esta en bronze lo lee de ahi, si no lo descarga y lo guarda."""

    ruta_local = os.path.join(bronze_dir, "statsbomb", *ruta_relativa.split("/"))

    if cfg["reutilizar_bronze"] and os.path.exists(ruta_local):
        with open(ruta_local, "r", encoding="utf-8") as archivo:
            return json.load(archivo)

    url = f"{cfg['base_url']}/{ruta_relativa}"
    for intento in range(1, cfg["reintentos"] + 1):
        try:
            respuesta = requests.get(url, timeout=cfg["timeout"])
            respuesta.raise_for_status()
            datos = respuesta.json()
            break
        except requests.RequestException as error:
            logging.warning(f"Intento {intento}/{cfg['reintentos']} fallido ({ruta_relativa}): {error}")
            if intento == cfg["reintentos"]:
                raise
            time.sleep(2 * intento)

    #bronze: el JSON se guarda tal cual lo entrega el repositorio
    os.makedirs(os.path.dirname(ruta_local), exist_ok=True)
    with open(ruta_local, "w", encoding="utf-8") as archivo:
        json.dump(datos, archivo, ensure_ascii=False)
    time.sleep(cfg.get("pausa_seg", 0))
    return datos


def _fila_evento(e: dict, match_id: int) -> dict:
    return {
        "match_id": match_id,
        "event_id": e.get("id"),
        "index": e.get("index"),
        "period": e.get("period"),
        "minute": e.get("minute"),
        "second": e.get("second"),
        "tipo": (e.get("type") or {}).get("name"),
        "team_id": (e.get("team") or {}).get("id"),
        "team_name": (e.get("team") or {}).get("name"),
        "player_id": (e.get("player") or {}).get("id"),
        "player_name": (e.get("player") or {}).get("name"),
        "posicion": (e.get("position") or {}).get("name"),
        "bajo_presion": e.get("under_pressure", False),
        "pase_resultado": ((e.get("pass") or {}).get("outcome") or {}).get("name"),
        "tiro_resultado": ((e.get("shot") or {}).get("outcome") or {}).get("name"),
        "tiro_xg": (e.get("shot") or {}).get("statsbomb_xg"),
    }


def extraer_datos_statsbomb(config: dict) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:

    logging.info("Proceso de extraccion de datos desde el dataset de GitHub (StatsBomb Open Data)")

    cfg = config["sources"]["github_statsbomb"]
    bronze_dir = config["paths"]["bronze_dir"]
    comp, temp = cfg["competition_id"], cfg["season_id"]

    #se confirma que la competicion y temporada existen en el catalogo del repo
    catalogo = _leer_json("competitions.json", cfg, bronze_dir)
    existe = [c for c in catalogo if c["competition_id"] == comp and c["season_id"] == temp]
    if not existe:
        raise ValueError(f"competition_id={comp} season_id={temp} no aparece en competitions.json del repositorio")
    logging.info(f"Competicion: {existe[0]['competition_name']} {existe[0]['season_name']}")

    partidos = _leer_json(f"matches/{comp}/{temp}.json", cfg, bronze_dir)

    filas_partidos, filas_alin, filas_eventos = [], [], []
    for i, p in enumerate(partidos, start=1):
        mid = p["match_id"]
        filas_partidos.append({
            "match_id": mid,
            "match_date": p.get("match_date"),
            "kick_off": p.get("kick_off"),
            "match_week": p.get("match_week"),
            "match_status": p.get("match_status"),
            "home_team_id": p["home_team"]["home_team_id"],
            "home_team_name": p["home_team"]["home_team_name"],
            "away_team_id": p["away_team"]["away_team_id"],
            "away_team_name": p["away_team"]["away_team_name"],
            "home_score": p.get("home_score"),
            "away_score": p.get("away_score"),
        })

        for equipo in _leer_json(f"lineups/{mid}.json", cfg, bronze_dir):
            for j in equipo["lineup"]:
                filas_alin.append({
                    "match_id": mid,
                    "team_id": equipo["team_id"],
                    "team_name": equipo["team_name"],
                    "player_id": j["player_id"],
                    "player_name": j["player_name"],
                    "player_nickname": j.get("player_nickname"),
                    "jersey_number": j.get("jersey_number"),
                    "positions": j.get("positions") or [],
                })

        for e in _leer_json(f"events/{mid}.json", cfg, bronze_dir):
            filas_eventos.append(_fila_evento(e, mid))

        logging.info(f"StatsBomb partido {mid} ({i}/{len(partidos)}) procesado")

    df_partidos = pd.DataFrame(filas_partidos)
    df_alin = pd.DataFrame(filas_alin)
    df_eventos = pd.DataFrame(filas_eventos)

    logging.info(
        f"StatsBomb extraido: {df_partidos.shape[0]} partidos | {df_alin.shape[0]} filas de alineaciones | "
        f"{df_eventos.shape[0]} eventos"
    )

    return df_partidos, df_alin, df_eventos
