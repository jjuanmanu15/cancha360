import logging
import os

import yaml

import src.extract.extract_api as extraer_api
import src.extract.extract_statsbomb as extraer_statsbomb
import src.transform.clean_api as limpieza_api
import src.transform.clean_statsbomb as limpieza_statsbomb
import src.transform.join_silver as integrar
import src.transform.gold_data as gold
import src.quality.quality_checks as calidad
import src.load.load_datawarehouse as cargar


def main():

    with open("config/config.yaml", "r", encoding="utf-8") as file:
        config = yaml.safe_load(file)

    for carpeta in ("bronze_dir", "silver_dir", "gold_dir"):
        os.makedirs(config["paths"][carpeta], exist_ok=True)
    os.makedirs(os.path.dirname(config["paths"]["log_file"]), exist_ok=True)

    logging.basicConfig(
        filename=config["paths"]["log_file"],
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s"
    )

    logging.info("Inicio del proceso ETL")

    try:

        #1 Extraccion / Bronze
        print("\n=== 01 · EXTRACCIÓN / BRONZE ===")
        logging.info("Inicio del proceso de extraccion")

        df_partidos_api, df_goles_api = extraer_api.extraer_datos_api(config)
        df_partidos_sb, df_alin_sb, df_eventos_sb = extraer_statsbomb.extraer_datos_statsbomb(config)

        logging.info(
            f"API: {df_partidos_api.shape[0]} partidos, {df_goles_api.shape[0]} goles | "
            f"StatsBomb: {df_partidos_sb.shape[0]} partidos, {df_eventos_sb.shape[0]} eventos"
        )

        #2 Transformacion / Silver
        print("\n=== 02 · TRANSFORMACIÓN / SILVER ===")
        logging.info("Inicio del proceso de limpieza")

        p_api, g_api = limpieza_api.limpiar_datos_api(df_partidos_api, df_goles_api, config)
        p_sb, alin_sb, ev_sb = limpieza_statsbomb.limpiar_datos_statsbomb(df_partidos_sb, df_alin_sb, df_eventos_sb, config)

        calidad.validar_calidad(
            p_api, "silver API partidos", ["partido_id_api"],
            {"goles_local": (0, 30), "goles_visitante": (0, 30), "jornada": (1, 60)}
        )
        calidad.validar_calidad(
            g_api, "silver API goles", ["gol_id"],
            {"minuto": (0, 130)}
        )
        calidad.validar_calidad(
            p_sb, "silver StatsBomb partidos", ["match_id"],
            {"home_score": (0, 30), "away_score": (0, 30)}
        )
        calidad.validar_calidad(
            alin_sb, "silver StatsBomb alineaciones", ["match_id", "player_id"],
            {"minutos_jugados": (0, 130)}
        )
        calidad.validar_calidad(
            ev_sb, "silver StatsBomb eventos", ["event_id"],
            {"minute": (0, 130), "tiro_xg": (0, 1)}
        )

        df_integrado, df_partidos_int = integrar.integrar_fuentes(p_api, g_api, p_sb, alin_sb, ev_sb, config)

        logging.info(
            f"Filas despues de limpieza: API {p_api.shape[0]} partidos | StatsBomb {p_sb.shape[0]} partidos | "
            f"integrado {df_integrado.shape[0]} filas jugador-partido ({df_partidos_int.shape[0]} partidos)"
        )

        #3 Gold
        print("\n=== 03 · CAPA GOLD ===")
        logging.info("Inicio de la creacion de la capa gold")

        df_gold = gold.crear_gold(df_integrado, df_partidos_int, config)

        logging.info(f"Filas generadas en gold: {df_gold.shape[0]}")

        #4 Validacion y entrega
        print("\n=== 04 · VALIDACIÓN Y ENTREGA ===")
        calidad.validar_gold(df_gold, df_partidos_int, config["paths"]["validation_file"])

        #Carga
        logging.info("Inicio del proceso de carga")

        cargar.cargar_datos(df_gold, df_integrado, config)
        
        logging.info("Proceso ETL finalizado correctamente")

    except Exception as error:

        logging.exception(
            f"Error durante la ejecucion del ETL: {error}"
        )

        raise




if __name__ == "__main__":
    main()
