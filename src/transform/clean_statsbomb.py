import numpy as np
import pandas as pd

from src.transform.utils_nombres import normalizar_texto

#segundo del reloj oficial en el que arranca cada periodo (1.er tiempo, 2.o tiempo y prorroga)
_INICIO_PERIODO = {1: 0, 2: 45 * 60, 3: 90 * 60, 4: 105 * 60}


def _a_segundos(reloj) -> float:
    """'74:36' -> 4476 segundos"""
    if reloj is None or (isinstance(reloj, float) and np.isnan(reloj)):
        return np.nan
    m, s = str(reloj).split(":")[:2]
    return int(m) * 60 + int(s)


def _segundos_tramo(tramo: dict, fin_periodo: dict) -> float:
    """
    Segundos jugados en un tramo de la alineacion (una posicion con su inicio y fin).
    Si el tramo cruza de periodo se suma cada parte con el fin real de cada periodo, para no perder el tiempo anadido.
    """

    p_ini = int(tramo["from_period"])
    s_ini = _a_segundos(tramo["from"])
    if tramo.get("to") is None:                       #sigue en cancha hasta el final del partido
        p_fin = max(fin_periodo)
        s_fin = fin_periodo[p_fin]
    else:
        p_fin = int(tramo["to_period"])
        s_fin = _a_segundos(tramo["to"])

    if p_fin < p_ini:                                 #tramo incoherente en los datos de origen (termina antes de empezar)
        return np.nan

    if p_ini == p_fin:
        return max(s_fin - s_ini, 0)

    total = fin_periodo[p_ini] - s_ini
    for p in range(p_ini + 1, p_fin):
        total += fin_periodo[p] - _INICIO_PERIODO[p]
    total += s_fin - _INICIO_PERIODO[p_fin]
    return max(total, 0)


def _grupo_posicion(nombre, reglas: list) -> str:
    if nombre is None or (isinstance(nombre, float) and np.isnan(nombre)):
        return "Sin posicion"
    for palabra, grupo in reglas:
        if palabra in nombre:
            return grupo
    return "Sin posicion"


def limpiar_datos_statsbomb(
    df_partidos: pd.DataFrame, df_alin: pd.DataFrame, df_eventos: pd.DataFrame, config: dict
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:

    print("Proceso de limpieza de datos de StatsBomb")
    reglas = config["posiciones_grupo"]

    # ---------- partidos ----------
    p = df_partidos.drop_duplicates(subset="match_id").copy()
    p["fecha"] = pd.to_datetime(p["match_date"], errors="coerce").dt.strftime("%Y-%m-%d")
    for col in ["home_team_name", "away_team_name"]:
        p[col] = p[col].astype("string").str.strip()
    sin_jugar = (p["match_status"] != "available") | p["fecha"].isna() | p["home_score"].isna() | p["away_score"].isna()
    print(f"Partidos no disponibles o sin marcador eliminados: {sin_jugar.sum()}")
    p = p[~sin_jugar].copy()
    p["home_score"] = p["home_score"].astype(int)
    p["away_score"] = p["away_score"].astype(int)
    p = p[["match_id", "fecha", "kick_off", "match_week", "home_team_id", "home_team_name", "away_team_id", "away_team_name", "home_score", "away_score"]]
    p = p.sort_values(["fecha", "match_id"]).reset_index(drop=True)

    # ---------- eventos ----------
    e = df_eventos.copy()
    filas_antes = len(e)
    e = e.drop_duplicates(subset="event_id").reset_index(drop=True)
    print(f"Eventos duplicados eliminados: {filas_antes - len(e)}")

    e = e[e["match_id"].isin(p["match_id"])].copy()
    for col in ["period", "minute", "second"]:
        e[col] = pd.to_numeric(e[col], errors="coerce")
    sin_tiempo = e[["period", "minute", "second"]].isna().any(axis=1)
    print(f"Eventos sin periodo/minuto eliminados: {sin_tiempo.sum()}")
    e = e[~sin_tiempo].copy()
    e[["period", "minute", "second"]] = e[["period", "minute", "second"]].astype(int)

    e["bajo_presion"] = e["bajo_presion"].fillna(False).astype(bool)
    e["tiro_xg"] = pd.to_numeric(e["tiro_xg"], errors="coerce")
    xg_malo = e["tiro_xg"].notna() & ((e["tiro_xg"] < 0) | (e["tiro_xg"] > 1))
    print(f"tiro_xg: {xg_malo.sum()} valores fuera de rango")
    e.loc[xg_malo, "tiro_xg"] = np.nan

    #en StatsBomb un pase SIN resultado es un pase completo; los demas traen Incomplete, Out, Offside...
    es_pase = e["tipo"] == "Pass"
    e.loc[es_pase & e["pase_resultado"].isna(), "pase_resultado"] = "Completo"
    e["es_pase"] = es_pase
    e["es_pase_completo"] = es_pase & (e["pase_resultado"] == "Completo")
    e["es_tiro"] = e["tipo"] == "Shot"
    e["es_gol"] = e["es_tiro"] & (e["tiro_resultado"] == "Goal")
    #Saved cubre tambien 'Saved Off Target' y 'Saved to Post'
    e["es_tiro_a_puerta"] = e["es_tiro"] & (e["es_gol"] | e["tiro_resultado"].astype("string").str.startswith("Saved", na=False))
    e["es_presion"] = e["tipo"] == "Pressure"
    e["es_autogol_a_favor"] = e["tipo"] == "Own Goal For"   #lo registra el equipo al que le suman el gol

    e["team_name"] = e["team_name"].astype("string").str.strip()
    e["player_name"] = e["player_name"].astype("string").str.strip()
    e = e.sort_values(["match_id", "index"]).reset_index(drop=True)
    print(e[["player_id", "tipo", "team_id"]].isna().sum())

    # ---------- alineaciones: minutos jugados ----------
    fin = e.groupby(["match_id", "period"]).apply(lambda d: (d["minute"] * 60 + d["second"]).max(), include_groups=False)
    fin_por_partido = {}
    for (mid, per), seg in fin.items():
        fin_por_partido.setdefault(mid, {})[int(per)] = float(seg)

    a = df_alin[df_alin["match_id"].isin(p["match_id"])].drop_duplicates(subset=["match_id", "player_id"]).copy()
    filas, incoherentes = [], []
    for r in a.itertuples(index=False):
        tramos = r.positions or []
        if not tramos or r.match_id not in fin_por_partido:
            continue                                   #estaba en la lista pero no jugo (o no hay eventos del partido)
        fin_p = fin_por_partido[r.match_id]
        por_posicion = {}
        for t in tramos:
            seg = _segundos_tramo(t, fin_p)
            por_posicion[t["position"]] = por_posicion.get(t["position"], 0) + seg
        total = sum(por_posicion.values())
        if np.isnan(total) or total < 0 or total / 60 > 130:
            incoherentes.append(f"{r.player_name} (partido {r.match_id})")
            continue                                   #no se inventan minutos: se excluye y se reporta
        principal = max(por_posicion, key=por_posicion.get)
        primero = tramos[0]
        filas.append({
            "match_id": r.match_id, "team_id": r.team_id, "team_name": r.team_name,
            "player_id": r.player_id, "player_name": r.player_name, "player_nickname": r.player_nickname,
            "jersey_number": r.jersey_number,
            "posicion_principal": principal, "grupo_posicion": _grupo_posicion(principal, reglas),
            "segundos_jugados": total, "minutos_jugados": round(total / 60, 2),
            "titular": primero.get("start_reason") == "Starting XI",
            "nombre_norm": normalizar_texto(r.player_name),
            "apodo_norm": normalizar_texto(r.player_nickname),
        })
    al = pd.DataFrame(filas)
    print(f"Jugadores en la lista que no jugaron (eliminados): {len(a) - len(al) - len(incoherentes)}")
    print(f"minutos_jugados: {len(incoherentes)} jugadores-partido con tramos incoherentes en el origen (excluidos): {incoherentes[:10]}")
    al["team_name"] = al["team_name"].astype("string").str.strip()
    al = al.sort_values(["match_id", "team_id", "player_id"]).reset_index(drop=True)
    print(al.isna().sum())

    #exportar a silver:
    p.to_csv(config["paths"]["silver_sb_partidos_file"], index=False)
    al.to_csv(config["paths"]["silver_sb_alineaciones_file"], index=False)
    e.to_csv(config["paths"]["silver_sb_eventos_file"], index=False)

    return p, al, e
