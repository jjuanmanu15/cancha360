
import pandas as pd
import pytest

from src.quality.quality_checks import validar_calidad


def test_validar_calidad_acepta_datos_correctos():
    df = pd.DataFrame({
        "partido_id_api": [101, 102, 103],
        "goles_local": [2, 0, 3],
    })

    # No debe generar ningún error.
    validar_calidad(
        df,
        "prueba",
        ["partido_id_api"],
        {"goles_local": (0, 30)},
    )


def test_validar_calidad_detecta_llaves_duplicadas():
    df = pd.DataFrame({
        "partido_id_api": [101, 101],
        "goles_local": [2, 1],
    })

    with pytest.raises(ValueError, match="llaves duplicadas"):
        validar_calidad(
            df,
            "prueba",
            ["partido_id_api"],
            {"goles_local": (0, 30)},
        )


def test_validar_calidad_detecta_valores_fuera_de_rango():
    df = pd.DataFrame({
        "partido_id_api": [101, 102],
        "goles_local": [2, 35],
    })

    with pytest.raises(ValueError, match="fuera de rango"):
        validar_calidad(
            df,
            "prueba",
            ["partido_id_api"],
            {"goles_local": (0, 30)},
        )


def test_validar_calidad_permite_nulos_en_columnas_no_restringidas():
    df = pd.DataFrame({
        "partido_id_api": [101, 102],
        "goles_local": [2, None],
    })

    # La función cuenta los nulos, pero no los rechaza por sí sola.
    validar_calidad(
        df,
        "prueba",
        ["partido_id_api"],
        {"goles_local": (0, 30)},
    )
