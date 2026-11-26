import numpy as np
import pandas as pd

from src.transform.utils_nombres import coincide_nombre


def _cruzar_partidos(p_api: pd.DataFrame, p_sb: pd.DataFrame, eventos: pd.DataFrame, config: dict) -> pd.DataFrame:
    """JOIN de partidos: StatsBomb y la API no comparten id, se cruzan por fecha + equipo local + equipo visitante."""

    llaves = config["join"]["llaves"]
    tipo = config["join"]["tipo"]
    alias = config["equipos_alias"]

    #los nombres de equipos son distintos en cada fuente: se traducen los de StatsBomb a los de la API
    equipos_sb = set(p_sb["home_team_name"]) | set(p_sb["away_team_name"])
    faltan = sorted(equipos_sb - set(alias))
    if faltan:
        raise KeyError(f"Equipos de StatsBomb sin alias en config/config.yaml (equipos_alias): {faltan}")
    equipos_api = set(p_api["local"]) | set(p_api["visitante"])
    no_en_api = sorted({alias[x] for x in equipos_sb} - equipos_api)
    if no_en_api:
        raise KeyError(f"Alias que no existen como equipo en la API: {no_en_api}. Revisa equipos_alias en config/config.yaml")

    sb = p_sb.copy()
    sb["local_api"] = sb["home_team_name"].map(alias)
    sb["visitante_api"] = sb["away_team_name"].map(alias)
    api = p_api.rename(columns={"local": "local_api", "visitante": "visitante_api"})

    df = sb.merge(api, on=llaves, how=tipo)

    sin_par_sb = len(p_sb) - df["match_id"].nunique()
    sin_par_api = len(p_api) - df["partido_id_api"].nunique()
    print(f"Partidos solo en la API: {sin_par_api} | solo en StatsBomb: {sin_par_sb}")
    if df["match_id"].duplicated().any() or df["partido_id_api"].duplicated().any():
        raise ValueError("El cruce de partidos genero duplicados: la llave fecha + local + visitante no es unica")
    if len(df) == 0:
        raise ValueError("El cruce de partidos quedo vacio: revisa fechas y equipos_alias")

    #goles por equipo calculados con los eventos de StatsBomb (tiros con resultado Goal + autogoles a favor)
    goles_ev = eventos.groupby(["match_id", "team_id"]).apply(
        lambda d: int(d["es_gol"].sum() + d["es_autogol_a_favor"].sum()), include_groups=False
    ).rename("goles_ev").reset_index()
    df = df.merge(goles_ev.rename(columns={"team_id": "home_team_id", "goles_ev": "goles_eventos_local"}), on=["match_id", "home_team_id"], how="left")
    df = df.merge(goles_ev.rename(columns={"team_id": "away_team_id", "goles_ev": "goles_eventos_visitante"}), on=["match_id", "away_team_id"], how="left")
    df[["goles_eventos_local", "goles_eventos_visitante"]] = df[["goles_eventos_local", "goles_eventos_visitante"]].fillna(0).astype(int)

    #comprobacion cruzada: el marcador de la API debe ser el mismo que el de StatsBomb y el de sus eventos
    df["marcador_coincide_api_sb"] = (df["goles_local"] == df["home_score"]) & (df["goles_visitante"] == df["away_score"])
    df["marcador_coincide_eventos"] = (df["goles_local"] == df["goles_eventos_local"]) & (df["goles_visitante"] == df["goles_eventos_visitante"])
    print(f"Marcador API = StatsBomb en {int(df['marcador_coincide_api_sb'].sum())} de {len(df)} partidos")
    return df


def _agregar_eventos(eventos: pd.DataFrame, config: dict) -> pd.DataFrame:
    """De eventos (una fila por accion) a una fila por jugador y partido."""

    ev = eventos[eventos["player_id"].notna()].copy()
    ev["player_id"] = ev["player_id"].astype(int)

    base = ev.groupby(["match_id", "player_id"]).agg(
        pases=("es_pase", "sum"),
        pases_completos=("es_pase_completo", "sum"),
        tiros=("es_tiro", "sum"),
        tiros_a_puerta=("es_tiro_a_puerta", "sum"),
        goles_sb=("es_gol", "sum"),
        xg=("tiro_xg", "sum"),
        presiones=("es_presion", "sum"),
    ).reset_index()

    #participacion = acciones de juego del jugador, sin contar eventos administrativos (alineacion, cambios...)
    juego = ev[~ev["tipo"].isin(config["eventos_no_participacion"])]
    part = juego.groupby(["match_id", "player_id"]).agg(
        eventos_totales=("event_id", "count"),
        tipos_evento=("tipo", "nunique"),
    ).reset_index()

    return base.merge(part, on=["match_id", "player_id"], how="outer")


def _vincular_goles_api(g_api: pd.DataFrame, partidos: pd.DataFrame, alin: pd.DataFrame):
    """
    Une cada gol de la API con el jugador de StatsBomb que lo marco (mismo partido y mismo equipo).
    La API escribe los nombres como 'L. Sane', 'Leroy Sane' o 'Bauer, Maximilian'; StatsBomb usa el nombre completo.
    """

    info = partidos.set_index("partido_id_api")
    candidatos = {}
    for (mid, tid), d in alin.groupby(["match_id", "team_id"]):
        candidatos[(mid, tid)] = list(zip(d["player_id"], d["nombre_norm"], d["apodo_norm"]))

    vinculos, no_vinculados = [], 0
    totales = {}
    ok = {}
    for gol in g_api.itertuples(index=False):
        if gol.partido_id_api not in info.index:
            continue
        m = info.loc[gol.partido_id_api]
        beneficia_local = gol.equipo_beneficiado_id == m["local_id"]
        #en un autogol el jugador pertenece al equipo contrario del que recibe el gol
        es_local = (not beneficia_local) if gol.es_autogol else beneficia_local
        team_sb = m["home_team_id"] if es_local else m["away_team_id"]

        totales[gol.partido_id_api] = totales.get(gol.partido_id_api, 0) + 1
        cands = [pid for pid, nom, apo in candidatos.get((m["match_id"], team_sb), []) if coincide_nombre(gol.jugador_api_norm, [nom, apo])]
        if len(cands) == 1:
            vinculos.append({"match_id": m["match_id"], "player_id": cands[0], "es_autogol": gol.es_autogol})
            ok[gol.partido_id_api] = ok.get(gol.partido_id_api, 0) + 1
        else:
            no_vinculados += 1
            print(f"Gol sin vincular ({'ambiguo' if len(cands) > 1 else 'sin coincidencia'}): {gol.jugador_api} partido_api={gol.partido_id_api}")

    v = pd.DataFrame(vinculos, columns=["match_id", "player_id", "es_autogol"])
    por_jugador = v.assign(g=~v["es_autogol"], a=v["es_autogol"]).groupby(["match_id", "player_id"]).agg(
        goles_api=("g", "sum"), autogoles_api=("a", "sum")
    ).reset_index()
    return por_jugador, totales, ok


def integrar_fuentes(
    p_api: pd.DataFrame, g_api: pd.DataFrame, p_sb: pd.DataFrame, alin: pd.DataFrame, eventos: pd.DataFrame, config: dict
) -> tuple[pd.DataFrame, pd.DataFrame]:

    print("Integracion de ambas fuentes con JOIN")

    partidos = _cruzar_partidos(p_api, p_sb, eventos, config)

    #goles de la API vinculados a jugadores
    alin_i = alin[alin["match_id"].isin(partidos["match_id"])]
    goles_jugador, totales, ok = _vincular_goles_api(g_api, partidos, alin_i)
    partidos["goles_api_total"] = partidos["partido_id_api"].map(totales).fillna(0).astype(int)
    partidos["goles_api_vinculados"] = partidos["partido_id_api"].map(ok).fillna(0).astype(int)
    print(f"Goles de la API vinculados a un jugador de StatsBomb: {partidos['goles_api_vinculados'].sum()} de {partidos['goles_api_total'].sum()}")

    #una fila por jugador y partido: alineaciones + acciones agregadas + goles de la API
    acciones = _agregar_eventos(eventos, config)
    df = alin_i.merge(acciones, on=["match_id", "player_id"], how="left").merge(goles_jugador, on=["match_id", "player_id"], how="left")
    cols_num = ["pases", "pases_completos", "tiros", "tiros_a_puerta", "goles_sb", "xg", "presiones", "eventos_totales", "tipos_evento", "goles_api", "autogoles_api"]
    df[cols_num] = df[cols_num].fillna(0)
    for c in cols_num:
        if c != "xg":
            df[c] = df[c].astype(int)

    #contexto del partido que solo aporta la API (jornada, marcador oficial, puntos del equipo)
    ctx = partidos[[
        "match_id", "partido_id_api", "fecha", "jornada", "home_team_id", "away_team_id", "local_api", "visitante_api",
        "goles_local", "goles_visitante", "puntos_local", "puntos_visitante",
    ]]
    df = df.merge(ctx, on="match_id", how="inner")
    es_local = df["team_id"] == df["home_team_id"]
    df["condicion"] = np.where(es_local, "Local", "Visitante")
    df["equipo"] = np.where(es_local, df["local_api"], df["visitante_api"])
    df["rival"] = np.where(es_local, df["visitante_api"], df["local_api"])
    df["goles_equipo"] = np.where(es_local, df["goles_local"], df["goles_visitante"])
    df["goles_rival"] = np.where(es_local, df["goles_visitante"], df["goles_local"])
    df["puntos_equipo"] = np.where(es_local, df["puntos_local"], df["puntos_visitante"])
    df["resultado_equipo"] = np.select([df["puntos_equipo"] == 3, df["puntos_equipo"] == 1], ["Ganado", "Empatado"], default="Perdido")

    df = df.rename(columns={"player_name": "jugador", "team_id": "team_id_sb"})
    df = df[[
        "match_id", "partido_id_api", "fecha", "jornada", "player_id", "jugador", "team_id_sb", "equipo", "rival", "condicion",
        "titular", "posicion_principal", "grupo_posicion", "minutos_jugados",
        "pases", "pases_completos", "tiros", "tiros_a_puerta", "goles_sb", "xg", "presiones", "eventos_totales", "tipos_evento",
        "goles_api", "autogoles_api", "goles_equipo", "goles_rival", "puntos_equipo", "resultado_equipo",
    ]].sort_values(["fecha", "match_id", "equipo", "jugador"]).reset_index(drop=True)
    df["xg"] = df["xg"].round(4)

    print(f"Filas integradas (jugador-partido): {len(df)} | partidos integrados: {df['match_id'].nunique()} | jugadores: {df['player_id'].nunique()}")

    #exportar a silver:
    df.to_csv(config["paths"]["silver_file"], index=False)
    partidos.drop(columns=["kick_off"], errors="ignore").to_csv(config["paths"]["silver_partidos_integrados_file"], index=False)

    return df, partidos
