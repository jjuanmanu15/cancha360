from __future__ import annotations

import json
import os
import re
import shutil
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pendulum
from airflow.sdk import DAG, get_current_context, task

PROJECT_DIR = Path("/opt/airflow/medallon")
sys.path.insert(0, str(PROJECT_DIR))


def _preparar_entorno():
    """Entra a la carpeta del proyecto y carga el config (rutas relativas)."""
    import yaml

    os.chdir(PROJECT_DIR)
    with open("config/config.yaml", "r", encoding="utf-8") as file:
        config = yaml.safe_load(file)
    for carpeta in ("bronze_dir", "silver_dir", "gold_dir"):
        os.makedirs(config["paths"][carpeta], exist_ok=True)
    return config


def _carpeta_corrida() -> Path:
    """Carpeta de bronze propia de esta corrida (run_id sin caracteres invalidos en Windows)."""
    run_id = re.sub(r"[^A-Za-z0-9_-]", "_", get_current_context()["run_id"])
    ruta = PROJECT_DIR / "data" / "bronze" / "runs" / run_id
    ruta.mkdir(parents=True, exist_ok=True)
    return ruta


with DAG(
    dag_id="medallon_etl_futbol",
    description="ETL Medallion futbol: Bronze -> Silver -> Gold -> Load",
    start_date=pendulum.datetime(2026, 10, 1, tz="America/Bogota"),
    schedule="0 * * * *",
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=5)},
    tags=["etl", "medallion", "futbol"],
) as dag:



    @task
    def extract_api_bronze():
        import pandas as pd

        config = _preparar_entorno()
        import src.extract.extract_api as extraer_api

        corrida = _carpeta_corrida()
        df_partidos, df_goles = extraer_api.extraer_datos_api(config)

        api = config["sources"]["api_openligadb"]
        origen = Path(config["paths"]["bronze_dir"]) / f"api_{api['liga']}_{api['temporada']}.json"
        shutil.copy2(origen, corrida / origen.name)
        pd.to_pickle((df_partidos, df_goles), corrida / "api_df.pkl")

        print(f"API: {len(df_partidos)} partidos, {len(df_goles)} goles")
        print(f"Bronze de esta corrida: {corrida / origen.name}")
        return {"pkl": str(corrida / "api_df.pkl"), "partidos": len(df_partidos), "goles": len(df_goles)}

    @task
    def extract_statsbomb_bronze():
        import pandas as pd

        config = _preparar_entorno()
        import src.extract.extract_statsbomb as extraer_statsbomb

        corrida = _carpeta_corrida()
        df_partidos, df_alin, df_eventos = extraer_statsbomb.extraer_datos_statsbomb(config)
        pd.to_pickle((df_partidos, df_alin, df_eventos), corrida / "statsbomb_df.pkl")

        cfg = config["sources"]["github_statsbomb"]
        manifiesto = {
            "fuente": cfg["base_url"],
            "competition_id": cfg["competition_id"],
            "season_id": cfg["season_id"],
            "extraido_en": datetime.now().isoformat(timespec="seconds"),
            "partidos": len(df_partidos),
            "alineaciones": len(df_alin),
            "eventos": len(df_eventos),
        }
        (corrida / "statsbomb_manifiesto.json").write_text(json.dumps(manifiesto, indent=2), encoding="utf-8")

        print(f"StatsBomb: {manifiesto}")
        return {"pkl": str(corrida / "statsbomb_df.pkl"), **{k: manifiesto[k] for k in ("partidos", "alineaciones", "eventos")}}

    @task
    def transform_silver(api: dict, statsbomb: dict):
        import pandas as pd

        config = _preparar_entorno()

        import src.transform.clean_api as limpieza_api
        import src.transform.clean_statsbomb as limpieza_statsbomb
        import src.transform.join_silver as integrar
        import src.quality.quality_checks as calidad

        df_partidos_api, df_goles_api = pd.read_pickle(api["pkl"])
        df_partidos_sb, df_alin_sb, df_eventos_sb = pd.read_pickle(statsbomb["pkl"])
        print(
            f"Entrada: API {len(df_partidos_api)} partidos / {len(df_goles_api)} goles | "
            f"StatsBomb {len(df_partidos_sb)} partidos / {len(df_alin_sb)} alineaciones / {len(df_eventos_sb)} eventos"
        )

        print("Limpiando (silver)...")
        p_api, g_api = limpieza_api.limpiar_datos_api(
            df_partidos_api, df_goles_api, config
        )
        p_sb, alin_sb, ev_sb = limpieza_statsbomb.limpiar_datos_statsbomb(
            df_partidos_sb, df_alin_sb, df_eventos_sb, config
        )
        print(
            "Descartados en limpieza: "
            f"API partidos {len(df_partidos_api) - len(p_api)}, API goles {len(df_goles_api) - len(g_api)}, "
            f"SB partidos {len(df_partidos_sb) - len(p_sb)}, SB alineaciones {len(df_alin_sb) - len(alin_sb)}, "
            f"SB eventos {len(df_eventos_sb) - len(ev_sb)}"
        )

        calidad.validar_calidad(
            p_api, "silver API partidos", ["partido_id_api"],
            {"goles_local": (0, 30), "goles_visitante": (0, 30), "jornada": (1, 60)},
        )
        calidad.validar_calidad(
            g_api, "silver API goles", ["gol_id"], {"minuto": (0, 130)}
        )
        calidad.validar_calidad(
            p_sb, "silver StatsBomb partidos", ["match_id"],
            {"home_score": (0, 30), "away_score": (0, 30)},
        )
        calidad.validar_calidad(
            alin_sb, "silver StatsBomb alineaciones", ["match_id", "player_id"],
            {"minutos_jugados": (0, 130)},
        )
        calidad.validar_calidad(
            ev_sb, "silver StatsBomb eventos", ["event_id"],
            {"minute": (0, 130), "tiro_xg": (0, 1)},
        )

        print("Integrando fuentes (JOIN)...")
        df_integrado, df_partidos_int = integrar.integrar_fuentes(
            p_api, g_api, p_sb, alin_sb, ev_sb, config
        )
        print(f"Salida silver: {len(df_integrado)} filas jugador-partido, {len(df_partidos_int)} partidos")
        print(f"Archivo: {config['paths']['silver_file']}")
        return {"silver": config["paths"]["silver_file"], "filas": len(df_integrado), "partidos": len(df_partidos_int)}

    @task
    def build_gold(silver: dict):
        import pandas as pd

        config = _preparar_entorno()

        import src.transform.gold_data as gold

        df_integrado = pd.read_csv(silver["silver"])
        df_partidos_int = pd.read_csv(config["paths"]["silver_partidos_integrados_file"])
        print(f"Entrada gold: {len(df_integrado)} filas jugador-partido, {len(df_partidos_int)} partidos")

        df_gold = gold.crear_gold(df_integrado, df_partidos_int, config)
        print(f"Salida gold: {df_gold.shape[0]} jugadores, {df_gold.shape[1]} columnas")
        print(f"Archivos: {config['paths']['gold_file']} | {config['paths']['kpis_file']}")
        return {"gold": config["paths"]["gold_file"], "kpis": config["paths"]["kpis_file"], "filas": len(df_gold)}

    @task
    def validate_gold(gold: dict):
        import pandas as pd

        config = _preparar_entorno()

        import src.quality.quality_checks as calidad

        ruta_gold = Path(gold["gold"])
        ruta_kpis = Path(gold["kpis"])
        for ruta in (ruta_gold, ruta_kpis):
            if not ruta.exists():
                raise FileNotFoundError(f"No existe {ruta}")

        df_gold = pd.read_csv(ruta_gold)
        df_kpis = pd.read_csv(ruta_kpis)

        esperadas = [
            "player_id", "jugador", "equipo", "grupo_posicion", "partidos",
            "minutos_totales", "pases", "tiros", "xg_total", "pct_pases_completos",
            "muestra_suficiente", "perfil_juego",
        ]
        faltan = [c for c in esperadas if c not in df_gold.columns]
        if faltan:
            raise ValueError(f"Faltan columnas en gold_final.csv: {faltan}")
        if len(df_gold) != gold["filas"]:
            raise ValueError(f"gold_final.csv tiene {len(df_gold)} filas y se esperaban {gold['filas']}")
        if df_kpis.empty or df_kpis["valor"].isna().any():
            raise ValueError("kpis_resumen.csv esta vacio o tiene KPI sin valor")

        df_partidos_int = pd.read_csv(config["paths"]["silver_partidos_integrados_file"])
        calidad.validar_gold(df_gold, df_partidos_int, config["paths"]["validation_file"])

        print(f"Gold validado: {len(df_gold)} jugadores, {len(df_kpis)} KPI")
        print(f"Reporte: {config['paths']['validation_file']}")
        return gold["gold"]

    @task
    def cargar_datawarehouse():
        import pandas as pd

        config = _preparar_entorno()

        import src.load.load_datawarehouse as cargar

        df_gold = pd.read_csv(PROJECT_DIR / "data" / "gold" / "gold_final.csv")
        df_integrado = pd.read_csv(PROJECT_DIR / "data" / "silver" / "silver_integrado.csv")

        cargar.cargar_datos(df_gold, df_integrado, config)
        print("Carga terminada")

    api = extract_api_bronze()
    statsbomb = extract_statsbomb_bronze()
    silver = transform_silver(api, statsbomb)
    gold = build_gold(silver)
    validado = validate_gold(gold)
    validado >> cargar_datawarehouse()