import numpy as np
import pandas as pd


def _por_90(valor: pd.Series, minutos: pd.Series) -> pd.Series:
    return valor / minutos.where(minutos > 0) * 90


def _mas_frecuente_por_minutos(df: pd.DataFrame, col: str) -> pd.Series:
    """Valor de una columna en el que el jugador acumulo mas minutos (equipo o posicion principal)."""

    s = df.groupby(["player_id", col])["minutos_jugados"].sum().reset_index()
    s = s.sort_values(["player_id", "minutos_jugados", col], ascending=[True, False, True]).drop_duplicates("player_id")
    return s.set_index("player_id")[col]


def crear_gold(df: pd.DataFrame, df_partidos: pd.DataFrame, config: dict) -> pd.DataFrame:

    print("Proceso de creación de la capa gold")
    cfg = config["gold"]
    df = df.sort_values(["player_id", "fecha"])

    #Resumen por jugador (todos los partidos integrados en silver)
    g = df.groupby("player_id").agg(
        jugador=("jugador", "first"),
        partidos=("match_id", "nunique"),
        titularidades=("titular", "sum"),
        minutos_totales=("minutos_jugados", "sum"),
        pases=("pases", "sum"),
        pases_completos=("pases_completos", "sum"),
        tiros=("tiros", "sum"),
        tiros_a_puerta=("tiros_a_puerta", "sum"),
        goles_sb=("goles_sb", "sum"),
        xg_total=("xg", "sum"),
        presiones=("presiones", "sum"),
        eventos_totales=("eventos_totales", "sum"),
        goles_api=("goles_api", "sum"),
        autogoles_api=("autogoles_api", "sum"),
        #contexto del equipo en los partidos que jugo: esto solo lo aporta la API (marcador oficial)
        ppp_con_jugador=("puntos_equipo", "mean"),
        goles_favor_pp=("goles_equipo", "mean"),
        goles_contra_pp=("goles_rival", "mean"),
        pct_victorias=("resultado_equipo", lambda s: (s == "Ganado").mean() * 100),
    )
    g["equipo"] = _mas_frecuente_por_minutos(df, "equipo")
    g["posicion_principal"] = _mas_frecuente_por_minutos(df, "posicion_principal")
    g["grupo_posicion"] = _mas_frecuente_por_minutos(df, "grupo_posicion")
    g = g.reset_index()

    #indicadores de negocio
    g["pct_pases_completos"] = g["pases_completos"] / g["pases"].where(g["pases"] > 0) * 100
    g["pases_p90"] = _por_90(g["pases"], g["minutos_totales"])
    g["tiros_p90"] = _por_90(g["tiros"], g["minutos_totales"])
    g["presiones_p90"] = _por_90(g["presiones"], g["minutos_totales"])
    g["eventos_p90"] = _por_90(g["eventos_totales"], g["minutos_totales"])
    g["xg_p90"] = _por_90(g["xg_total"], g["minutos_totales"])
    g["dif_goles_api_vs_sb"] = g["goles_api"] - g["goles_sb"]

    #constancia: que tanto varia su participacion (eventos por 90) de un partido a otro. Menor = mas constante
    v = df[df["minutos_jugados"] >= cfg["min_minutos_partido"]].copy()
    v["eventos_p90_partido"] = v["eventos_totales"] / v["minutos_jugados"] * 90
    c = v.groupby("player_id")["eventos_p90_partido"].agg(["count", "mean", "std"])
    c["cv_eventos_p90"] = c["std"] / c["mean"].where(c["mean"] > 0)
    c.loc[c["count"] < cfg["min_partidos_constancia"], "cv_eventos_p90"] = np.nan
    g = g.merge(c[["cv_eventos_p90"]], left_on="player_id", right_index=True, how="left")

    #solo con minutos suficientes se compara contra otros (con 1 partido los promedios engañan)
    g["muestra_suficiente"] = g["minutos_totales"] >= cfg["min_minutos_ranking"]
    suf = g[g["muestra_suficiente"]]

    #rankings dentro de la posicion (1 = mayor valor)
    for col in ["pases_p90", "tiros_p90", "presiones_p90"]:
        g[f"ranking_{col}"] = suf.groupby("grupo_posicion")[col].rank(method="min", ascending=False)

    #comparacion contra el promedio de su posicion (como Colombia vs Latinoamerica en el proyecto verde)
    prom_grupo = suf.groupby("grupo_posicion")["eventos_p90"].mean()
    g["prom_posicion_eventos_p90"] = g["grupo_posicion"].map(prom_grupo)
    g["dif_vs_posicion"] = g["eventos_p90"] - g["prom_posicion_eventos_p90"]

    #perfil de juego segun tiros y presiones por 90, comparado con la mediana de los jugadores de campo con muestra suficiente
    campo = suf[suf["grupo_posicion"] != "Portero"]
    med_tiros = campo["tiros_p90"].median()
    med_pres = campo["presiones_p90"].median()
    tira = g["tiros_p90"] >= med_tiros
    presiona = g["presiones_p90"] >= med_pres
    g["perfil_juego"] = np.select(
        [g["grupo_posicion"] == "Portero", ~g["muestra_suficiente"], tira & presiona, tira & ~presiona, ~tira & presiona],
        ["Portero", "Muestra insuficiente", "Mixto", "Ofensivo", "Presionador"],
        default="Bajo volumen",
    )

    g = g[[
        "player_id", "jugador", "equipo", "grupo_posicion", "posicion_principal", "partidos", "titularidades", "minutos_totales",
        "pases", "pases_completos", "pct_pases_completos", "tiros", "tiros_a_puerta", "goles_sb", "xg_total", "presiones", "eventos_totales",
        "pases_p90", "tiros_p90", "presiones_p90", "eventos_p90", "xg_p90", "cv_eventos_p90",
        "ppp_con_jugador", "goles_favor_pp", "goles_contra_pp", "pct_victorias",
        "goles_api", "autogoles_api", "dif_goles_api_vs_sb",
        "muestra_suficiente", "perfil_juego", "ranking_pases_p90", "ranking_tiros_p90", "ranking_presiones_p90",
        "prom_posicion_eventos_p90", "dif_vs_posicion",
    ]]
    g = g.round(2).sort_values(["minutos_totales", "player_id"], ascending=[False, True]).reset_index(drop=True)

    g.to_csv(config["paths"]["gold_file"], index=False)

    _guardar_kpis(g, df_partidos, config["paths"]["kpis_file"])

    return g


def _top5(df: pd.DataFrame, col: str, ascendente: bool = False, formato: str = "{:.1f}") -> str:
    t = df.dropna(subset=[col]).sort_values([col, "minutos_totales"], ascending=[ascendente, False]).head(5)
    return "; ".join(f"{r.jugador} ({formato.format(getattr(r, col))})" for r in t.itertuples())


def _guardar_kpis(g: pd.DataFrame, df_partidos: pd.DataFrame, ruta: str) -> None:

    kpis = {}
    suf = g[g["muestra_suficiente"]]

    kpis["jugadores_en_gold"] = len(g)
    kpis["jugadores_con_muestra_suficiente"] = len(suf)
    kpis["partidos_integrados"] = len(df_partidos)
    kpis["equipos_en_gold"] = g["equipo"].nunique()
    kpis["partidos_marcador_api_igual_statsbomb"] = f"{int(df_partidos['marcador_coincide_api_sb'].sum())} de {len(df_partidos)}"
    total_g = int(df_partidos["goles_api_total"].sum())
    kpis["goles_api_vinculados_a_jugador"] = f"{int(df_partidos['goles_api_vinculados'].sum())} de {total_g}"
    for perfil, n in suf["perfil_juego"].value_counts().items():
        kpis[f"jugadores_perfil_{perfil.lower().replace(' ', '_')}"] = int(n)

    kpis["top5_pases_p90"] = _top5(suf, "pases_p90")
    kpis["top5_tiros_p90"] = _top5(suf, "tiros_p90", formato="{:.2f}")
    kpis["top5_presiones_p90"] = _top5(suf, "presiones_p90")
    kpis["top5_goles"] = _top5(suf, "goles_sb", formato="{:.0f}")
    kpis["top5_mas_constantes_menor_cv"] = _top5(suf, "cv_eventos_p90", ascendente=True, formato="{:.2f}")

    pd.DataFrame({"kpi": list(kpis), "valor": list(kpis.values())}).to_csv(ruta, index=False)
