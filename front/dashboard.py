
import streamlit as st
import requests
import pandas as pd
import plotly.express as px

# =========================================
# 1. CONFIGURACION GENERAL
# =========================================

st.set_page_config(
    page_title="Cancha 360 | Analisis de rendimiento",
    page_icon="⚽",
    layout="wide",
    initial_sidebar_state="expanded"
)

API_URL = "http://127.0.0.1:8001"

# Colores de la aplicacion
AZUL = "#064E35"
VERDE = "#087A50"
VERDE_CLARO = "#B7E4C7"
FONDO = "#F4F8F5"
GRIS = "#526B60"

# Estilo visual
st.markdown("""
<style>

.stApp {
    background-color: #F4F8F5;
}

header[data-testid="stHeader"] {
    background-color: transparent;
}

section[data-testid="stSidebar"] {
    background-color: #064E35;
}

section[data-testid="stSidebar"] * {
    color: #FFFFFF;
}

section[data-testid="stSidebar"] input {
    color: #000000 !important;
    -webkit-text-fill-color: #000000 !important;
}

/* Mantener legible el mensaje de conexion de la API */
section[data-testid="stSidebar"] [data-testid="stAlert"],
section[data-testid="stSidebar"] [data-testid="stAlert"] p,
section[data-testid="stSidebar"] [data-testid="stAlert"] div {
    color: #000000 !important;
}

h1, h2, h3 {
    color: #064E35 !important;
}

p, label {
    color: #34495E;
}

div[data-testid="stMetric"] {
    background-color: white;
    padding: 20px;
    border-radius: 12px;
    border: 1px solid #D8E9DE;
    border-left: 5px solid #087A50;
}

div[data-testid="stMetricLabel"] {
    color: #526B60 !important;
}

div[data-testid="stMetricValue"] {
    color: #064E35 !important;
}

div[data-testid="stDataFrame"] {
    border-radius: 10px;
}

.stButton button {
    border-radius: 8px;
    border-color: #087A50;
}

.stButton button:hover {
    border-color: #064E35;
    color: #064E35;
}

hr {
    border-color: #D5E5DA;
}

/* Encabezado visual de bienvenida para la pagina Inicio */
.hero-medallon {
    background-image:
        linear-gradient(90deg, rgba(3, 45, 31, 0.88), rgba(3, 65, 43, 0.48)),
        url("https://images.unsplash.com/photo-1709495034740-f6e6c22f1d1f?auto=format&fit=crop&w=2000&q=85");
    background-size: cover;
    background-position: center 55%;
    background-color: #064E35;
    min-height: 245px;
    border-radius: 18px;
    padding: 42px 48px;
    margin-bottom: 22px;
    display: flex;
    flex-direction: column;
    justify-content: center;
    box-shadow: 0 8px 22px rgba(6, 78, 53, 0.16);
}

.hero-medallon h1 {
    color: #FFFFFF !important;
    font-size: 2.5rem !important;
    font-weight: 800 !important;
    margin: 0 0 10px 0;
    letter-spacing: 1px;
}

.hero-medallon p {
    color: #FFFFFF !important;
    font-size: 1.12rem;
    margin: 0;
    max-width: 720px;
}

@media (max-width: 700px) {
    .hero-medallon {
        min-height: 190px;
        padding: 28px 24px;
    }

    .hero-medallon h1 {
        font-size: 1.8rem !important;
    }
}

</style>
""", unsafe_allow_html=True)


# =========================================
# 2. CONEXION CON FASTAPI
# =========================================

def consultar_api(endpoint, parametros=None):

    try:
        respuesta = requests.get(
            f"{API_URL}{endpoint}",
            params=parametros,
            timeout=15
        )

        respuesta.raise_for_status()

        return respuesta.json()

    except requests.exceptions.RequestException as error:

        st.error(f"No fue posible consultar la API: {error}")

        return None


# Comprobar conexion
estado = consultar_api("/health")

if estado is None:
    st.warning(
        "No hay conexion con la API. "
        "Comprueba que FastAPI este funcionando."
    )
    st.stop()

if estado.get("estado") != "ok":
    st.error("La API no confirmo una conexion correcta.")
    st.stop()


# =========================================
# 3. FUNCIONES AUXILIARES
# =========================================

def obtener_jugadores(parametros=None):

    resultado = consultar_api(
        "/jugadores",
        parametros
    )

    if resultado is None:
        return pd.DataFrame()

    return pd.DataFrame(
        resultado.get("resultados", [])
    )


def convertir_numerico(datos, columnas):

    for columna in columnas:

        if columna in datos.columns:

            datos[columna] = pd.to_numeric(
                datos[columna],
                errors="coerce"
            ).fillna(0)

    return datos


def nombre_indicador(nombre):

    nombres = {
        "jugadores_en_gold": "Jugadores en Gold",
        "jugadores_con_muestra_suficiente": "Muestra suficiente",
        "partidos_integrados": "Partidos integrados",
        "equipos_en_gold": "Equipos en Gold",
        "partidos_marcador_api_igual_statsbomb":
            "Coincidencia de marcadores"
    }

    return nombres.get(
        nombre,
        nombre.replace("_", " ").title()
    )


def preparar_grafico(grafico):

    grafico.update_layout(
        template="plotly_white",
        font=dict(color=AZUL),
        paper_bgcolor="white",
        plot_bgcolor="white",
        margin=dict(l=15, r=15, t=55, b=15)
    )

    return grafico


def mostrar_tarjeta(titulo, valor):

    st.metric(
        label=titulo,
        value=valor
    )


# =========================================
# 4. MENU LATERAL
# =========================================

st.sidebar.markdown(
    f"""
    <h2 style="color:{AZUL};">
        ⚽ CANCHA 360
    </h2>
    """,
    unsafe_allow_html=True
)

st.sidebar.caption(
    "Plataforma de analisis deportivo"
)

st.sidebar.text_input(
    "Conexion de la API",
    value=API_URL,
    disabled=True
)

st.sidebar.success("API conectada correctamente")

st.sidebar.divider()

seccion = st.sidebar.radio(
    "NAVEGACION",
    [
        "Inicio",
        "Futbolistas",
        "Equipos",
        "Detalle del jugador",
        "Decisiones deportivas"
    ]
)

st.sidebar.divider()

st.sidebar.caption(
    "Analisis de rendimiento | Bundesliga 2023/24"
)


# =========================================
# 5. ENCABEZADO GENERAL
# =========================================

if seccion == "Inicio":

    st.markdown(
        """
        <div class="hero-medallon">
            <h1>⚽ CANCHA 360</h1>
            <p>Analisis de rendimiento deportivo</p>
        </div>
        """,
        unsafe_allow_html=True
    )

    st.caption(
        "Explora las estadisticas de futbolistas y equipos "
        "a partir de los datos integrados de OpenLigaDB "
        "y StatsBomb Open Data."
    )

else:

    st.title("⚽ CANCHA 360")

    st.subheader("Analisis de rendimiento deportivo")

    st.caption(
        "Explora las estadisticas de futbolistas y equipos "
        "a partir de los datos integrados de OpenLigaDB "
        "y StatsBomb Open Data."
    )

st.info(
    "La plataforma integra datos de OpenLigaDB y StatsBomb Open Data "
    "para presentar indicadores de rendimiento individual y colectivo. "
    "Los resultados corresponden a la muestra de datos disponible "
    "e integrada en esta version del proyecto."
)

st.divider()


# =========================================
# 6. PAGINA DE INICIO
# =========================================

if seccion == "Inicio":

    st.header("Resumen general")

    kpis = consultar_api("/kpis")

    if isinstance(kpis, dict) and kpis:

        elementos = list(kpis.items())

        columnas = st.columns(4)

        for i, (nombre, valor) in enumerate(elementos[:4]):

            with columnas[i]:

                mostrar_tarjeta(
                    nombre_indicador(nombre),
                    valor
                )

        if len(elementos) > 4:

            with st.expander("Ver todos los indicadores"):

                tabla_kpis = pd.DataFrame(
                    [
                        {
                            "Indicador": nombre_indicador(nombre),
                            "Valor": valor
                        }
                        for nombre, valor in elementos
                    ]
                )

                # Correccion: mostrar valores de distintos tipos como texto
                tabla_kpis["Valor"] = tabla_kpis["Valor"].astype(str)

                st.dataframe(
                    tabla_kpis,
                    width="stretch",
                    hide_index=True
                )

    else:

        st.warning("No fue posible obtener los indicadores.")

    st.divider()

    # Consultar jugadores
    df = obtener_jugadores({
        "limit": 200,
        "orden": "goles_sb",
        "descendente": True
    })

    if not df.empty:

        df = convertir_numerico(
            df,
            [
                "goles_sb",
                "xg_total",
                "minutos_totales",
                "partidos",
                "tiros_p90",
                "pases_p90",
                "presiones_p90"
            ]
        )

        izquierda, derecha = st.columns(2)

        # Ranking de goleadores
        with izquierda:

            st.subheader("🏆 Top 10 goleadores")

            if {"jugador", "goles_sb"}.issubset(df.columns):

                top_goles = df.nlargest(
                    10,
                    "goles_sb"
                ).sort_values("goles_sb")

                grafico = px.bar(
                    top_goles,
                    x="goles_sb",
                    y="jugador",
                    orientation="h",
                    color="goles_sb",
                    color_continuous_scale=[
                        VERDE_CLARO,
                        VERDE
                    ],
                    labels={
                        "goles_sb": "Goles",
                        "jugador": "Futbolista"
                    }
                )

                grafico = preparar_grafico(grafico)

                grafico.update_layout(
                    showlegend=False,
                    coloraxis_showscale=False
                )

                st.plotly_chart(
                    grafico,
                    width="stretch"
                )

        # Goles esperados
        with derecha:

            st.subheader("⚽ Goles esperados (xG)")

            if {"jugador", "xg_total"}.issubset(df.columns):

                top_xg = df.nlargest(
                    10,
                    "xg_total"
                ).sort_values("xg_total")

                grafico_xg = px.bar(
                    top_xg,
                    x="xg_total",
                    y="jugador",
                    orientation="h",
                    color="xg_total",
                    color_continuous_scale=[
                        VERDE_CLARO,
                        VERDE
                    ],
                    labels={
                        "xg_total": "Goles esperados",
                        "jugador": "Futbolista"
                    }
                )

                grafico_xg = preparar_grafico(grafico_xg)

                grafico_xg.update_layout(
                    showlegend=False,
                    coloraxis_showscale=False
                )

                st.plotly_chart(
                    grafico_xg,
                    width="stretch"
                )

        # Grafico adicional de minutos
        if {"jugador", "minutos_totales"}.issubset(df.columns):

            st.divider()

            st.subheader("⏱️ Participacion de los futbolistas")

            top_minutos = df.nlargest(
                10,
                "minutos_totales"
            ).sort_values("minutos_totales")

            grafico_minutos = px.bar(
                top_minutos,
                x="minutos_totales",
                y="jugador",
                orientation="h",
                color="minutos_totales",
                color_continuous_scale=[
                    VERDE_CLARO,
                    VERDE
                ],
                labels={
                    "minutos_totales": "Minutos jugados",
                    "jugador": "Futbolista"
                }
            )

            grafico_minutos = preparar_grafico(
                grafico_minutos
            )

            grafico_minutos.update_layout(
                showlegend=False,
                coloraxis_showscale=False
            )

            st.plotly_chart(
                grafico_minutos,
                width="stretch"
            )

    else:

        st.info("No hay jugadores disponibles para mostrar.")


# =========================================
# 7. PAGINA DE FUTBOLISTAS
# =========================================

elif seccion == "Futbolistas":

    st.header("Explorador de futbolistas")

    st.caption(
        "Busca un futbolista por su nombre, equipo o posicion."
    )

    # Obtener jugadores disponibles desde la API
    df_base = obtener_jugadores({
        "limit": 200,
        "orden": "jugador",
        "descendente": False
    })

    # Obtener equipos disponibles
    if not df_base.empty and "equipo" in df_base.columns:

        lista_equipos = sorted(
            df_base["equipo"].dropna().unique().tolist()
        )

    else:

        lista_equipos = []

    # Obtener posiciones disponibles
    if not df_base.empty and "grupo_posicion" in df_base.columns:

        lista_posiciones = sorted(
            df_base["grupo_posicion"].dropna().unique().tolist()
        )

    else:

        lista_posiciones = []

    # Filtros de busqueda
    col_busqueda, col_equipo, col_posicion = st.columns([2, 1, 1])

    with col_busqueda:

        buscar = st.text_input(
            "🔎 Nombre del futbolista",
            placeholder="Escribe el nombre..."
        )

    with col_equipo:

        equipo = st.selectbox(
            "🏟️ Equipo",
            ["Todos"] + lista_equipos
        )

    with col_posicion:

        posicion = st.selectbox(
            "⚽ Posicion",
            ["Todas"] + lista_posiciones
        )

    # Consultar API con los filtros
    parametros = {
        "limit": 200,
        "offset": 0,
        "orden": "minutos_totales",
        "descendente": True
    }

    if buscar.strip():

        parametros["buscar"] = buscar.strip()

    if equipo != "Todos":

        parametros["equipo"] = equipo

    if posicion != "Todas":

        parametros["grupo_posicion"] = posicion

    resultado = consultar_api(
        "/jugadores",
        parametros
    )

    if resultado is not None:

        total = resultado.get("total", 0)

        st.write(
            f"**{total} futbolistas encontrados**"
        )

        df_jugadores = pd.DataFrame(
            resultado.get("resultados", [])
        )

        if not df_jugadores.empty:

            columnas_mostrar = [
                "jugador",
                "equipo",
                "grupo_posicion",
                "partidos",
                "minutos_totales",
                "goles_sb",
                "xg_total",
                "pases_p90",
                "tiros_p90",
                "presiones_p90"
            ]

            columnas_disponibles = [
                columna
                for columna in columnas_mostrar
                if columna in df_jugadores.columns
            ]

            df_jugadores = df_jugadores[
                columnas_disponibles
            ]

            st.dataframe(
                df_jugadores,
                width="stretch",
                hide_index=True
            )

        else:

            st.info(
                "No encontramos futbolistas con esos criterios. "
                "Prueba con otro nombre, equipo o posicion."
            )


# =========================================
# 8. PAGINA DE EQUIPOS
# =========================================

elif seccion == "Equipos":

    st.header("Analisis de equipos")

    st.caption(
        "Consulta y compara las estadisticas "
        "de los equipos registrados."
    )

    equipos = consultar_api("/equipos")

    if equipos is not None:

        df_equipos = pd.DataFrame(equipos)

        if not df_equipos.empty:

            df_equipos = convertir_numerico(
                df_equipos,
                [
                    "jugadores",
                    "minutos_totales",
                    "goles"
                ]
            )

            # Indicadores de equipos
            col1, col2, col3 = st.columns(3)

            with col1:

                mostrar_tarjeta(
                    "Equipos registrados",
                    len(df_equipos)
                )

            with col2:

                if "goles" in df_equipos.columns:

                    mostrar_tarjeta(
                        "Goles totales",
                        int(df_equipos["goles"].sum())
                    )

            with col3:

                if "jugadores" in df_equipos.columns:

                    mostrar_tarjeta(
                        "Futbolistas registrados",
                        int(df_equipos["jugadores"].sum())
                    )

            st.divider()

            izquierda, derecha = st.columns(2)

            # Goles por equipo
            with izquierda:

                st.subheader("⚽ Goles por equipo")

                if {"equipo", "goles"}.issubset(df_equipos.columns):

                    grafico_goles = px.bar(
                        df_equipos.sort_values("goles"),
                        x="goles",
                        y="equipo",
                        orientation="h",
                        color="goles",
                        color_continuous_scale=[
                            VERDE_CLARO,
                            VERDE
                        ],
                        labels={
                            "goles": "Goles",
                            "equipo": "Equipo"
                        }
                    )

                    grafico_goles = preparar_grafico(
                        grafico_goles
                    )

                    grafico_goles.update_layout(
                        showlegend=False,
                        coloraxis_showscale=False
                    )

                    st.plotly_chart(
                        grafico_goles,
                        width="stretch"
                    )

            # Jugadores por equipo
            with derecha:

                st.subheader("👥 Futbolistas por equipo")

                if {"equipo", "jugadores"}.issubset(df_equipos.columns):

                    grafico_jugadores = px.bar(
                        df_equipos.sort_values("jugadores"),
                        x="jugadores",
                        y="equipo",
                        orientation="h",
                        color="jugadores",
                        color_continuous_scale=[
                            VERDE_CLARO,
                            VERDE
                        ],
                        labels={
                            "jugadores": "Futbolistas",
                            "equipo": "Equipo"
                        }
                    )

                    grafico_jugadores = preparar_grafico(
                        grafico_jugadores
                    )

                    grafico_jugadores.update_layout(
                        showlegend=False,
                        coloraxis_showscale=False
                    )

                    st.plotly_chart(
                        grafico_jugadores,
                        width="stretch"
                    )

            st.divider()

            st.subheader("Tabla de equipos")

            st.dataframe(
                df_equipos,
                width="stretch",
                hide_index=True
            )

        else:

            st.info("La API no devolvio equipos.")

    else:

        st.error("No fue posible consultar los equipos.")


# =========================================
# 9. DETALLE DEL JUGADOR
# =========================================

elif seccion == "Detalle del jugador":

    st.header("Perfil del futbolista")

    st.caption(
        "Selecciona un jugador para consultar "
        "sus estadisticas individuales."
    )

    jugadores = obtener_jugadores({
        "limit": 200,
        "orden": "jugador",
        "descendente": False
    })

    if not jugadores.empty:

        opciones = {
            f"{fila['jugador']} - {fila['equipo']}":
            int(fila["player_id"])
            for _, fila in jugadores.iterrows()
            if pd.notna(fila.get("player_id"))
            and pd.notna(fila.get("jugador"))
        }

        if opciones:

            seleccionado = st.selectbox(
                "Seleccionar futbolista",
                list(opciones.keys())
            )

            player_id = opciones[seleccionado]

            detalle = consultar_api(
                f"/jugadores/{player_id}"
            )

            if detalle is not None:

                st.divider()

                st.subheader(seleccionado)

                # Mostrar posicion del futbolista
                posicion_jugador = detalle.get("grupo_posicion")

                if posicion_jugador:

                    st.caption(
                        f"⚽ Posicion: {posicion_jugador}"
                    )

                # Datos principales
                metricas = [
                    ("minutos_totales", "Minutos jugados"),
                    ("partidos", "Partidos"),
                    ("goles_sb", "Goles"),
                    ("xg_total", "Goles esperados (xG)")
                ]

                columnas = st.columns(4)

                for i, (campo, titulo) in enumerate(metricas):

                    if campo in detalle:

                        with columnas[i]:

                            mostrar_tarjeta(
                                titulo,
                                detalle[campo]
                            )

                st.divider()

                # Grafico de estadisticas individuales
                campos_grafico = [
                    "goles_sb",
                    "xg_total",
                    "pases_p90",
                    "tiros_p90",
                    "presiones_p90",
                    "eventos_p90"
                ]

                valores = []

                for campo in campos_grafico:

                    if campo in detalle:

                        valor = pd.to_numeric(
                            detalle[campo],
                            errors="coerce"
                        )

                        if pd.notna(valor):

                            valores.append({
                                "Indicador": campo.replace(
                                    "_", " "
                                ).title(),
                                "Valor": valor
                            })

                if valores:

                    st.subheader("Estadisticas individuales")

                    df_valores = pd.DataFrame(valores)

                    grafico = px.bar(
                        df_valores,
                        x="Indicador",
                        y="Valor",
                        color="Valor",
                        color_continuous_scale=[
                            VERDE_CLARO,
                            VERDE
                        ],
                        labels={
                            "Indicador": "Indicador",
                            "Valor": "Valor"
                        }
                    )

                    grafico = preparar_grafico(grafico)

                    grafico.update_layout(
                        showlegend=False,
                        coloraxis_showscale=False
                    )

                    st.plotly_chart(
                        grafico,
                        width="stretch"
                    )

                st.divider()

                with st.expander("Consultar todos los datos del jugador"):

                    tabla_detalle = pd.DataFrame(
                        list(detalle.items()),
                        columns=["Indicador", "Valor"]
                    )

                    # Correccion: convertir valores mixtos a texto
                    tabla_detalle["Valor"] = tabla_detalle["Valor"].astype(str)

                    st.dataframe(
                        tabla_detalle,
                        width="stretch",
                        hide_index=True
                    )

        else:

            st.info(
                "No hay jugadores disponibles para seleccionar."
            )

    else:

        st.info(
            "No fue posible obtener la lista de futbolistas."
        )


# =========================================
# 10. DECISIONES DEPORTIVAS
# =========================================

elif seccion == "Decisiones deportivas":

    st.header("Decisiones deportivas")

    st.caption(
        "Basado en el analisis de los datos obtenidos, "
        "identifica futbolistas destacados y compara su rendimiento "
        "para apoyar decisiones deportivas."
    )

    st.info(
        "Los rankings se calculan con las estadisticas disponibles "
        "en la muestra integrada. Son una herramienta de apoyo al analisis "
        "y no representan por si solos una valoracion de mercado "
        "ni una recomendacion definitiva de fichaje."
    )

    df_decisiones = obtener_jugadores({
        "limit": 200,
        "orden": "jugador",
        "descendente": False
    })

    if not df_decisiones.empty:

        indicadores_disponibles = {
            "goles_sb": "Mayor cantidad de goles",
            "xg_total": "Mayor cantidad de goles esperados (xG)",
            "pases_p90": "Mayor participacion en pases por 90 minutos",
            "presiones_p90": "Mayor actividad de presion por 90 minutos",
            "tiros_p90": "Mayor cantidad de tiros por 90 minutos",
            "minutos_totales": "Mayor cantidad de minutos jugados"
        }

        indicadores_validos = {
            campo: nombre
            for campo, nombre in indicadores_disponibles.items()
            if campo in df_decisiones.columns
        }

        if indicadores_validos:

            col_tipo, col_posicion = st.columns(2)

            with col_tipo:
                criterio = st.selectbox(
                    "¿Que rendimiento deseas analizar?",
                    list(indicadores_validos.keys()),
                    format_func=lambda campo: indicadores_validos[campo]
                )

            with col_posicion:

                if "grupo_posicion" in df_decisiones.columns:
                    posiciones_decision = sorted(
                        df_decisiones["grupo_posicion"]
                        .dropna()
                        .astype(str)
                        .unique()
                        .tolist()
                    )
                else:
                    posiciones_decision = []

                posicion_decision = st.selectbox(
                    "Filtrar por posicion",
                    ["Todas"] + posiciones_decision
                )

            df_ranking = df_decisiones.copy()

            if posicion_decision != "Todas" and "grupo_posicion" in df_ranking.columns:
                df_ranking = df_ranking[
                    df_ranking["grupo_posicion"].astype(str) == posicion_decision
                ]

            df_ranking = convertir_numerico(
                df_ranking,
                [
                    "goles_sb",
                    "xg_total",
                    "pases_p90",
                    "presiones_p90",
                    "tiros_p90",
                    "minutos_totales",
                    "partidos"
                ]
            )

            df_ranking = df_ranking[
                df_ranking[criterio] > 0
            ].sort_values(
                criterio,
                ascending=False
            )

            st.divider()

            st.subheader("Ranking de rendimiento")

            if not df_ranking.empty:

                primero = df_ranking.iloc[0]

                col1, col2, col3 = st.columns(3)

                with col1:
                    st.metric(
                        "Futbolistas analizados",
                        len(df_ranking)
                    )

                with col2:
                    st.metric(
                        "Mejor resultado",
                        primero.get("jugador", "No disponible")
                    )

                with col3:
                    st.metric(
                        indicadores_validos[criterio],
                        round(float(primero[criterio]), 2)
                    )

                st.success(
                    f"El futbolista que lidera este indicador es "
                    f"{primero.get('jugador', 'No disponible')} "
                    f"({primero.get('equipo', 'Equipo no disponible')})."
                )

                top_ranking = df_ranking.head(10).copy()

                if "jugador" in top_ranking.columns:
                    grafico_ranking = px.bar(
                        top_ranking.sort_values(criterio),
                        x=criterio,
                        y="jugador",
                        orientation="h",
                        color=criterio,
                        color_continuous_scale=[
                            VERDE_CLARO,
                            VERDE
                        ],
                        labels={
                            criterio: indicadores_validos[criterio],
                            "jugador": "Futbolista"
                        }
                    )

                    grafico_ranking = preparar_grafico(grafico_ranking)
                    grafico_ranking.update_layout(
                        showlegend=False,
                        coloraxis_showscale=False
                    )

                    st.plotly_chart(
                        grafico_ranking,
                        width="stretch"
                    )

                columnas_ranking = [
                    "jugador",
                    "equipo",
                    "grupo_posicion",
                    "partidos",
                    "minutos_totales",
                    "goles_sb",
                    "xg_total",
                    "pases_p90",
                    "presiones_p90",
                    "tiros_p90"
                ]

                columnas_ranking = [
                    campo for campo in columnas_ranking
                    if campo in df_ranking.columns
                ]

                st.subheader("Comparacion de futbolistas")

                st.dataframe(
                    df_ranking[columnas_ranking].head(10),
                    width="stretch",
                    hide_index=True
                )

                st.caption(
                    "Los resultados dependen del indicador seleccionado. "
                    "Un jugador que lidera una estadistica no necesariamente "
                    "es el mejor en todas las dimensiones del juego."
                )

            else:
                st.warning(
                    "No hay futbolistas con valores disponibles para "
                    "el indicador y la posicion seleccionados."
                )

        else:
            st.warning(
                "No se encontraron indicadores compatibles para construir "
                "el ranking con los datos actuales."
            )

    else:
        st.warning(
            "No fue posible obtener los futbolistas para realizar el analisis."
        )


# =========================================
# 11. PIE DE PAGINA
# =========================================

st.divider()

st.caption(
    "CANCHA 360 | Plataforma de analisis deportivo "
    "| Metricas de la Bundesliga"
)
