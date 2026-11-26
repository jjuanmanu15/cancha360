from fastapi import FastAPI, HTTPException, Query
from psycopg2.extras import RealDictCursor

from src.load.db_connection import conectar

ESQUEMA = "futbol"

app = FastAPI(
    title="API ETL Medallon Futbol",
    description="Consulta de los resultados de la capa Gold (Bundesliga 2023/24) cargados en PostgreSQL.",
    version="1.0.0",
)


def _consultar(sql: str, params: tuple = ()) -> list[dict]:
    conn = conectar()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, params)
            return [dict(fila) for fila in cur.fetchall()]
    finally:
        conn.close()


@app.get("/health")
def health():
    try:
        _consultar("SELECT 1")
    except Exception as error:
        raise HTTPException(status_code=503, detail=f"Sin conexion a la base de datos: {error}")
    return {"estado": "ok"}


@app.get("/kpis")
def kpis():
    filas = _consultar(f'SELECT kpi, valor FROM {ESQUEMA}."kpis_resumen" ORDER BY kpi')
    return {fila["kpi"]: fila["valor"] for fila in filas}

COLUMNAS_ORDEN = [
    "jugador", "minutos_totales", "partidos", "goles_sb", "xg_total",
    "pases_p90", "tiros_p90", "presiones_p90", "eventos_p90", "xg_p90",
]


@app.get("/jugadores")
def listar_jugadores(
    buscar: str | None = Query(None, description="Parte del nombre del jugador"),
    equipo: str | None = Query(None, description="Parte del nombre del equipo"),
    grupo_posicion: str | None = Query(None, description="Portero, Defensa, Mediocampo o Delantero"),
    perfil_juego: str | None = Query(None, description="Ofensivo, Presionador, Mixto, Bajo volumen, Portero o Muestra insuficiente"),
    min_minutos: int = Query(0, ge=0, description="Minutos totales minimos"),
    solo_muestra_suficiente: bool = Query(False, description="Solo jugadores con minutos suficientes para rankings"),
    orden: str = Query("minutos_totales", description=f"Columna de orden: {', '.join(COLUMNAS_ORDEN)}"),
    descendente: bool = True,
    limit: int = Query(20, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    if orden not in COLUMNAS_ORDEN:
        raise HTTPException(status_code=422, detail=f"orden debe ser una de: {COLUMNAS_ORDEN}")

    condiciones, params = ["minutos_totales >= %s"], [min_minutos]
    if buscar:
        condiciones.append("jugador ILIKE %s")
        params.append(f"%{buscar}%")
    if equipo:
        condiciones.append("equipo ILIKE %s")
        params.append(f"%{equipo}%")
    if grupo_posicion:
        condiciones.append("grupo_posicion ILIKE %s")
        params.append(grupo_posicion)
    if perfil_juego:
        condiciones.append("perfil_juego ILIKE %s")
        params.append(perfil_juego)
    if solo_muestra_suficiente:
        condiciones.append("muestra_suficiente = TRUE")
    donde = " AND ".join(condiciones)

    total = _consultar(f'SELECT count(*) AS n FROM {ESQUEMA}."gold_jugadores" WHERE {donde}', tuple(params))[0]["n"]

    sentido = "DESC" if descendente else "ASC"
    filas = _consultar(
        f'SELECT * FROM {ESQUEMA}."gold_jugadores" WHERE {donde} '
        f'ORDER BY "{orden}" {sentido} NULLS LAST, player_id LIMIT %s OFFSET %s',
        tuple(params + [limit, offset]),
    )
    return {"total": total, "limit": limit, "offset": offset, "resultados": filas}


@app.get("/jugadores/{player_id}")
def detalle_jugador(player_id: int):
    filas = _consultar(f'SELECT * FROM {ESQUEMA}."gold_jugadores" WHERE player_id = %s', (player_id,))
    if not filas:
        raise HTTPException(status_code=404, detail=f"No existe el jugador {player_id}")
    return filas[0]


@app.get("/equipos")
def listar_equipos():
    return _consultar(
        f'SELECT equipo, count(*) AS jugadores, sum(minutos_totales) AS minutos_totales, '
        f'sum(goles_sb) AS goles FROM {ESQUEMA}."gold_jugadores" GROUP BY equipo ORDER BY equipo'
    )