# Medallón Fútbol (Cancha360): analítica de la Bundesliga 2023/24

Proyecto de ingeniería de datos que integra dos fuentes de fútbol, las procesa con arquitectura medallón (Bronze, Silver, Gold), las carga en PostgreSQL y las muestra en un dashboard.

- **API REST OpenLigaDB** (gratuita, sin API key): partidos, marcadores, jornada y goles.
- **StatsBomb Open Data** (JSON en GitHub): alineaciones y eventos de juego.

Las fuentes se cruzan con un JOIN por fecha + equipo local + equipo visitante. El resultado es una tabla Gold con un registro por jugador, un resumen de KPI y una carga a PostgreSQL.

```
OpenLigaDB + StatsBomb  ->  Bronze  ->  Silver  ->  Gold  ->  PostgreSQL  ->  API (FastAPI)  ->  Dashboard (Streamlit)
                              (ETL en Python, orquestado opcionalmente con Airflow)
```

---

## 1. Estructura del proyecto

```
medallon_futbol/
├── main.py                       # ETL como script (sin Airflow)
├── requirements.txt
├── .env                          # credenciales de Postgres (NO se sube a Git)
├── .env.example                  # plantilla sin secretos
├── config/config.yaml            # rutas, fuentes, reglas del JOIN y de Gold
├── src/
│   ├── extract/                  # extract_api.py, extract_statsbomb.py
│   ├── transform/                # clean_*.py, join_silver.py, gold_data.py, utils_nombres.py
│   ├── quality/                  # quality_checks.py
│   └── load/                     # db_connection.py, load_datawarehouse.py
├── api/app.py                    # API FastAPI de solo lectura sobre Gold
├── front/dashboard.py            # Dashboard en Streamlit
├── airflow/                      # DAG y archivos de Docker (opcional, ver sección 6)
├── data/                         # bronze/ silver/ gold/ (se regeneran, no se suben)
├── logs/
└── tests/
```

---

## 2. Capas del medallón

| Capa | Contenido | Archivos |
|---|---|---|
| Bronze | Respuestas originales sin modificar | `data/bronze/api_bl1_2023.json`, `data/bronze/statsbomb/` |
| Silver | Datos limpios, con tipos normalizados e integrados con JOIN | `data/silver/*.csv` |
| Gold | Un registro por jugador, indicadores por 90 minutos y KPI | `data/gold/gold_final.csv`, `data/gold/kpis_resumen.csv` |

La validación final de Gold queda en `data/gold/validacion_gold.txt`.

---

## 3. Instalación

Requisitos: Python 3.10 o superior y PostgreSQL con una base `futbol_dw` y un usuario `etl_futbol`.

```bash
git clone <URL-del-repositorio>
cd medallon_futbol
python -m venv .venv
.venv\Scripts\activate            # Windows (CMD)
pip install -r requirements.txt
```

Crea un archivo `.env` en la raíz (copia `.env.example`) con tus credenciales:

```
PGHOST=localhost
PGPORT=5432
PGDATABASE=futbol_dw
PGUSER=etl_futbol
PGPASSWORD=<tu_clave>
```

Nunca subas el `.env` a Git.

---

## 4. Ejecutar el ETL

```bash
python main.py
```

Con `load.modo: simulado` en `config/config.yaml` la carga no se conecta a Postgres; con `postgres` carga las tablas en el esquema `futbol`. El detalle queda en `logs/etl.log`.

### Parametrización (`config/config.yaml`)

| Sección | Qué controla |
|---|---|
| `paths` | Carpetas y archivos de cada capa y el log |
| `sources.api_openligadb` | `base_url`, `liga`, `temporada`, `timeout`, `reintentos` |
| `sources.github_statsbomb` | `base_url`, `competition_id`, `season_id`, `reutilizar_bronze` |
| `join` | Llaves y tipo de JOIN |
| `equipos_alias` | Traducción de nombres de equipo StatsBomb a OpenLigaDB |
| `gold` | Mínimos de minutos y partidos para rankings |
| `load` | `modo` (`simulado` o `postgres`) y `esquema` de destino |

---

## 5. API y dashboard

La API lee Gold desde PostgreSQL y el dashboard consume la API. Para ejecutarlos, PostgreSQL debe estar encendido y la ETL debe haberse cargado al menos una vez.

**Terminal 1: API**

```bash
.venv\Scripts\activate
uvicorn api.app:app --port 8001
```

Documentación interactiva en <http://127.0.0.1:8001/docs>.

**Terminal 2: dashboard**

```bash
.venv\Scripts\activate
streamlit run front\dashboard.py
```

Se abre en <http://localhost:8501>.

### Endpoints de la API (solo lectura)

| Endpoint | Descripción |
|---|---|
| `GET /health` | Estado de la API y de la conexión a Postgres |
| `GET /kpis` | Resumen de indicadores |
| `GET /jugadores` | Lista con filtros: `buscar`, `equipo`, `grupo_posicion`, `perfil_juego`, `min_minutos`, `solo_muestra_suficiente`, `orden`, `descendente`, `limit`, `offset` |
| `GET /jugadores/{player_id}` | Ficha de un jugador |
| `GET /equipos` | Resumen por equipo |

### Vistas del dashboard

| Vista | Qué muestra |
|---|---|
| Inicio | Totales, Top 10 goleadores, goles esperados (xG) y minutos |
| Futbolistas | Buscador por nombre, equipo y posición |
| Equipos | Goles y futbolistas por equipo |
| Detalle del jugador | Ficha individual con minutos, goles, xG y métricas por 90 minutos |
| Decisiones deportivas | Rankings por rendimiento y posición |

Los resultados corresponden a la muestra de partidos integrada en esta versión del proyecto.

---

## 6. Orquestación con Apache Airflow (opcional)

El flujo también se puede orquestar con **Apache Airflow 3** en Docker, con disparo automático cada hora. Los archivos están en `airflow/` (DAG `medallon_etl_futbol`, `Dockerfile`, `requirements-airflow.txt`, `docker-compose.yaml`).

Importante: el `docker-compose.yaml` monta el proyecto con un volumen. Si ejecutas Airflow desde `airflow/`, el volumen debe apuntar a la raíz del proyecto (`..:/opt/airflow/medallon`).

### 6.1 Preparación (una sola vez)

1. Crea `airflow/.env`, una variable por línea y sin comillas:

   ```
   AIRFLOW_UID=50000
   FERNET_KEY=<clave generada>
   PGHOST=host.docker.internal
   PGPORT=5432
   PGDATABASE=futbol_dw
   PGUSER=etl_futbol
   PGPASSWORD=<tu_clave>
   ```

   Para generar la `FERNET_KEY`:

   ```bash
   python -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
   ```

   Dentro del contenedor `localhost` es el propio contenedor, por eso `PGHOST` debe ser `host.docker.internal`.

2. En PostgreSQL de Windows, para aceptar conexiones desde Docker: en `postgresql.conf`, `listen_addresses = '*'`; en `pg_hba.conf`, agrega `host all all 172.16.0.0/12 scram-sha-256` y `host all all 192.168.0.0/16 scram-sha-256`; reinicia el servicio.

### 6.2 Puesta en marcha

```bash
cd airflow
docker compose build airflow-init
docker compose up airflow-init
docker compose up -d
docker compose ps                 # esperar a que todos estén healthy (3 a 5 minutos)
```

Interfaz web: <http://localhost:8080> (usuario `airflow`, contraseña `airflow`, solo para desarrollo local).

Para apagar: `docker compose stop` y `wsl --shutdown`.

### 6.3 El DAG `medallon_etl_futbol`

```
extract_api_bronze ──────────┐
                             ├──> transform_silver ──> build_gold ──> validate_gold ──> cargar_datawarehouse
extract_statsbomb_bronze ────┘
```

| Tarea | Función |
|---|---|
| `extract_api_bronze` | Descarga la API y guarda el JSON original en `data/bronze/runs/<run_id>/` |
| `extract_statsbomb_bronze` | Extrae StatsBomb y guarda un manifiesto con procedencia, hora y conteos |
| `transform_silver` | Limpieza, controles de calidad y JOIN |
| `build_gold` | Genera `gold_final.csv` y `kpis_resumen.csv` |
| `validate_gold` | Verifica archivos, columnas, filas, KPI y duplicados; falla si algo no cuadra |
| `cargar_datawarehouse` | Carga Gold, Silver y KPI al esquema `futbol` de PostgreSQL |

### 6.4 Programación e idempotencia

- `schedule="0 * * * *"` (cada hora), `catchup=False`, `max_active_runs=1`, `retries=2` con 5 minutos de espera, zona `America/Bogota`.
- Bronze: una carpeta nueva por corrida. Silver, Gold y KPI: los CSV se sobrescriben. PostgreSQL: `DROP TABLE` + `CREATE` + `INSERT` en una transacción. Repetir una corrida deja los mismos resultados.

### 6.5 Pruebas recomendadas

1. **Importación:** `docker compose exec airflow-dag-processor airflow dags list-import-errors` debe responder `No data found`.
2. **Manual:** Trigger del DAG y revisión de `gold_final.csv` y `validacion_gold.txt`.
3. **Automática:** DAG activo y una corrida *Scheduled*.
4. **Fallo inducido:** una `base_url` inválida debe dejar la tarea en *Up for Retry* y recuperarse al restaurarla.
5. **Reejecución:** comparar conteos, hashes (`Get-FileHash`) y tablas de Postgres antes y después.

---

## 7. Problemas frecuentes

| Síntoma | Causa y solución |
|---|---|
| `psql` no se reconoce | Agregar `C:\Program Files\PostgreSQL\<versión>\bin` a la variable de sistema `Path` |
| El dashboard dice «No hay conexión con la API» | La API no está corriendo o está en otro puerto. Usar `--port 8001` o cambiar `API_URL` en `front/dashboard.py` |
| `password authentication failed` | `PGPASSWORD` no coincide con la clave real de `etl_futbol` |
| `UnicodeDecodeError` al conectar | Mensaje de error de Postgres en español; ejecutar `ALTER SYSTEM SET lc_messages = 'C';` y `SELECT pg_reload_conf();` |
| Las tablas no aparecen en `public` | Están en el esquema `futbol` |
| `width="stretch"` da error en Streamlit | Actualizar con `pip install -U streamlit` |
| `failed to connect to the docker API` | Docker Desktop no está corriendo |
| `read-only file system` en Docker | El disco virtual se llenó: liberar espacio, `wsl --shutdown` y, si persiste, *Clean / Purge data* |
| `connection refused` a Postgres desde Docker | `PGHOST` debe ser `host.docker.internal` y `pg_hba.conf` debe permitir la red de Docker |

---

## 8. Seguridad

- Ninguna contraseña ni token está en el código ni en Git: viven en archivos `.env`, que están en `.gitignore`.
- La API es de solo lectura y usa consultas parametrizadas.
- El usuario `airflow` / `airflow` es solo para desarrollo local.

## 9. Créditos

Datos: [OpenLigaDB](https://www.openligadb.de/) y [StatsBomb Open Data](https://github.com/statsbomb/open-data). Proyecto académico de Ingeniería de Datos e Inteligencia Artificial, Universidad Autónoma de Occidente.
