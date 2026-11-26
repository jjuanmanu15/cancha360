import numpy as np
import pandas as pd

from src.transform.utils_nombres import nombre_api_normalizado


def _marcador(resultados: list, tipo: str):
    """Busca en la lista de resultados del partido el de un tipo (HalfTime, After90Minutes) y devuelve (local, visitante)."""

    for r in resultados or []:
        if r.get("resultTypeKind") == tipo:
            return r.get("pointsTeam1"), r.get("pointsTeam2")
    return None, None


def limpiar_datos_api(df_partidos: pd.DataFrame, df_goles: pd.DataFrame, config: dict) -> tuple[pd.DataFrame, pd.DataFrame]:

    print("Proceso de limpieza de datos de la API")
    p = df_partidos.copy()
    g = df_goles.copy()

    # ---------- partidos ----------
    filas_antes = len(p)
    p = p.drop_duplicates(subset="matchID").reset_index(drop=True)
    print(f"Partidos duplicados eliminados: {filas_antes - len(p)}")

    #la fecha local (sin hora) es la que sirve para cruzar con StatsBomb
    p["fecha"] = pd.to_datetime(p["matchDateTime"], errors="coerce").dt.strftime("%Y-%m-%d")
    p["fecha_utc"] = pd.to_datetime(p["matchDateTimeUTC"], errors="coerce", utc=True).dt.strftime("%Y-%m-%d %H:%M")

    #marcador final (a los 90 min) y de medio tiempo, sacados de la lista de resultados
    final = p["matchResults"].apply(lambda r: _marcador(r, "After90Minutes"))
    medio = p["matchResults"].apply(lambda r: _marcador(r, "HalfTime"))
    p["goles_local"] = pd.to_numeric(final.str[0], errors="coerce")
    p["goles_visitante"] = pd.to_numeric(final.str[1], errors="coerce")
    p["goles_local_ht"] = pd.to_numeric(medio.str[0], errors="coerce")
    p["goles_visitante_ht"] = pd.to_numeric(medio.str[1], errors="coerce")

    #solo partidos jugados y con marcador final (los futuros no tienen resultado)
    no_jugado = (~p["matchIsFinished"].fillna(False).astype(bool)) | p["goles_local"].isna() | p["goles_visitante"].isna() | p["fecha"].isna()
    print(f"Partidos no jugados o sin marcador eliminados: {no_jugado.sum()}")
    p = p[~no_jugado].copy()

    for col in ["goles_local", "goles_visitante", "goles_local_ht", "goles_visitante_ht"]:
        p[col] = p[col].astype("Int64")

    p["local"] = p["team1Name"].astype("string").str.strip()
    p["visitante"] = p["team2Name"].astype("string").str.strip()
    p["resultado"] = np.select(
        [p["goles_local"] > p["goles_visitante"], p["goles_local"] < p["goles_visitante"]], ["L", "V"], default="E"
    )
    p["puntos_local"] = np.select([p["resultado"] == "L", p["resultado"] == "E"], [3, 1], default=0)
    p["puntos_visitante"] = np.select([p["resultado"] == "V", p["resultado"] == "E"], [3, 1], default=0)

    p = p.rename(columns={"matchID": "partido_id_api", "groupOrderID": "jornada", "team1Id": "local_id", "team2Id": "visitante_id"})
    p["temporada"] = p["leagueSeason"]
    p = p[[
        "partido_id_api", "fecha", "fecha_utc", "temporada", "jornada", "local_id", "local", "visitante_id", "visitante",
        "goles_local", "goles_visitante", "goles_local_ht", "goles_visitante_ht", "resultado", "puntos_local", "puntos_visitante",
    ]].sort_values(["fecha", "partido_id_api"]).reset_index(drop=True)
    print(p.isna().sum())

    # ---------- goles ----------
    g = g.drop_duplicates(subset="goalID").copy()

    #solo goles de partidos que quedaron en silver
    g = g[g["matchID"].isin(p["partido_id_api"])].copy()

    #la API trae filas vacias (sin goleador, id 0 y sin equipo) que no son goles reales
    g["goalGetterName"] = g["goalGetterName"].astype("string").str.strip()
    basura = g["goalGetterName"].isna() | (g["goalGetterName"] == "") | (g["goalGetterID"] == 0) | g["scoringTeamId"].isna()
    print(f"Filas de gol vacias/invalidas eliminadas: {basura.sum()}")
    g = g[~basura].copy()

    #hay goles reales sin minuto: se conservan con el minuto nulo
    g["matchMinute"] = pd.to_numeric(g["matchMinute"], errors="coerce")
    print(f"Goles sin minuto (se conservan): {g['matchMinute'].isna().sum()}")
    fuera = g["matchMinute"].notna() & ((g["matchMinute"] < 0) | (g["matchMinute"] > 130))
    print(f"matchMinute: {fuera.sum()} valores fuera de rango")
    g.loc[fuera, "matchMinute"] = np.nan

    g["es_penal"] = g["isPenalty"].fillna(False).astype(bool)
    g["es_autogol"] = g["isOwnGoal"].fillna(False).astype(bool)
    g["jugador_api"] = g["goalGetterName"]
    g["jugador_api_norm"] = g["jugador_api"].apply(nombre_api_normalizado)

    #scoringTeamId es el equipo al que se le suma el gol; en un autogol el jugador es del equipo contrario
    g = g.rename(columns={"matchID": "partido_id_api", "goalID": "gol_id", "matchMinute": "minuto", "goalGetterID": "jugador_id_api", "scoringTeamId": "equipo_beneficiado_id"})
    g = g[["gol_id", "partido_id_api", "minuto", "jugador_id_api", "jugador_api", "jugador_api_norm", "equipo_beneficiado_id", "es_penal", "es_autogol"]]
    g = g.sort_values(["partido_id_api", "gol_id"]).reset_index(drop=True)
    print(g.isna().sum())

    #exportar a silver:
    p.to_csv(config["paths"]["silver_api_partidos_file"], index=False)
    g.to_csv(config["paths"]["silver_api_goles_file"], index=False)

    return p, g
