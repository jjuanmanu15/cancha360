import logging

import pandas as pd


def validar_calidad(df: pd.DataFrame, nombre: str, llaves: list, rangos: dict) -> None:

    print(f"Validacion de calidad: {nombre}")

    duplicados = df.duplicated(subset=llaves).sum()

    #valores por fuera del rango
    fuera = {}
    for col, (minimo, maximo) in rangos.items():
        if col in df.columns:
            fuera[col] = int((df[col].notna() & ((df[col] < minimo) | (df[col] > maximo))).sum())

    pct_nulos = (df.isna().mean() * 100).round(1)

    print(f"Filas: {len(df)} | llaves duplicadas {llaves}: {duplicados}")
    print(f"Fuera de rango: {fuera}")
    print(f"% nulos por columna:\n{pct_nulos.to_string()}")
    logging.info(f"Calidad {nombre}: filas={len(df)} duplicados={duplicados} fuera_de_rango={fuera}")

    if duplicados > 0 or any(fuera.values()):
        raise ValueError(f"Calidad {nombre}: hay llaves duplicadas o valores fuera de rango")


def validar_gold(df_gold: pd.DataFrame, df_partidos: pd.DataFrame, ruta_reporte: str) -> None:

    print("Validacion final de la capa gold")

    suf = df_gold[df_gold["muestra_suficiente"]]

    def _ranking_ok(col_valor: str, col_rank: str) -> bool:
        #en cada posicion, el jugador con ranking 1 debe tener el valor maximo
        for _, d in suf.groupby("grupo_posicion"):
            if d[col_rank].min() != 1 or d.loc[d[col_rank] == 1, col_valor].iloc[0] != d[col_valor].max():
                return False
        return True

    resultados = {
        "Gold no esta vacio": len(df_gold) > 0,
        "Un solo registro por jugador": not df_gold["player_id"].duplicated().any(),
        "Minutos totales positivos": bool((df_gold["minutos_totales"] > 0).all()),
        "Porcentaje de pases completos entre 0 y 100": bool(df_gold["pct_pases_completos"].dropna().between(0, 100).all()),
        "Tiros a puerta no superan a los tiros": bool((df_gold["tiros_a_puerta"] <= df_gold["tiros"]).all()),
        "Goles no superan a los tiros": bool((df_gold["goles_sb"] <= df_gold["tiros"]).all()),
        "Rankings consistentes (1 = mayor valor en su posicion)": (
            len(suf) == 0 or all(_ranking_ok(c, f"ranking_{c}") for c in ["pases_p90", "tiros_p90", "presiones_p90"])
        ),
        "Todos los partidos de gold tienen contraparte en la API": bool(df_partidos["partido_id_api"].notna().all()),
    }

    #avisos: revisan que las dos fuentes cuenten la misma historia; si fallan no detienen el ETL (la API es de comunidad)
    avisos = {
        "Marcador de la API igual al de StatsBomb": bool(df_partidos["marcador_coincide_api_sb"].all()),
        "Marcador de la API igual a los goles de los eventos de StatsBomb": bool(df_partidos["marcador_coincide_eventos"].all()),
        "Todos los goles de la API se vincularon a un jugador": bool((df_partidos["goles_api_vinculados"] == df_partidos["goles_api_total"]).all()),
    }

    lineas = ["VALIDACION DE LA CAPA GOLD", f"Jugadores: {len(df_gold)}", f"Partidos integrados: {len(df_partidos)}", ""]
    lineas += [f"[{'OK' if ok else 'FALLO'}] {nombre}" for nombre, ok in resultados.items()]
    lineas += ["", "Comprobaciones cruzadas entre fuentes (no detienen el proceso):"]
    lineas += [f"[{'OK' if ok else 'AVISO'}] {nombre}" for nombre, ok in avisos.items()]

    with open(ruta_reporte, "w", encoding="utf-8") as archivo:
        archivo.write("\n".join(lineas))

    print("\n".join(lineas))
    logging.info(f"Validacion gold: {resultados} | avisos: {avisos}")

    if not all(resultados.values()):
        raise ValueError("La validacion de gold fallo, revisa el reporte")
