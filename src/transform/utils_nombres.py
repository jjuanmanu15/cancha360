import re
import unicodedata

_TRANSLIT = {"ø": "o", "ł": "l", "đ": "d", "ß": "ss", "æ": "ae", "œ": "oe", "ð": "d", "þ": "th"}


def normalizar_texto(texto) -> str:
    """minusculas, sin tildes ni signos, espacios simples. 'Sané' y 'Sane' quedan iguales."""

    if texto is None or (isinstance(texto, float) and texto != texto):
        return ""
    t = str(texto).strip().lower()
    t = "".join(_TRANSLIT.get(c, c) for c in t)
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def nombre_api_normalizado(nombre) -> str:
    """La API a veces trae 'Apellido, Nombre'; se pasa a 'Nombre Apellido' antes de normalizar."""

    if nombre is None:
        return ""
    texto = str(nombre).strip()
    if "," in texto:
        apellido, _, resto = texto.partition(",")
        texto = f"{resto.strip()} {apellido.strip()}"
    return normalizar_texto(texto)


def coincide_nombre(nombre_api_norm: str, candidatos_norm: list) -> bool:
    """
    Compara un nombre de la API con los nombres de un jugador en StatsBomb (nombre completo y apodo).
    - 'j tah' (inicial + apellido) coincide con 'jonathan tah': la inicial es la del primer nombre y el apellido aparece completo
    - 'leroy sane' o 'goretzka' coinciden si todas sus palabras estan en el nombre de StatsBomb
    """

    a = nombre_api_norm.split()
    if not a:
        return False

    for cand in candidatos_norm:
        c = cand.split()
        if not c:
            continue
        if len(a[0]) == 1 and len(a) > 1:
            apellido = a[1:]
            n = len(apellido)
            contiguo = any(c[i:i + n] == apellido for i in range(len(c) - n + 1))
            if contiguo and c[0].startswith(a[0]):
                return True
        elif set(a).issubset(set(c)):
            return True
    return False
