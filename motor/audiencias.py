"""
Fechas (y horas) de audiencia que entrega el Juzgado.

El Juzgado fija la citación por bloque de folios. La persona las escribe al
generar las cartas, una por línea; la hora es opcional:

    127795-129000  14/12/2026  09:30
    129001-131500  15/12/2026

o una sola fecha para toda la nómina:

    14/12/2026 10:00

El «folio» de una causa es el número de su ROL («2026-Y-127795» → 127795;
«13Y95046/26» → 95046; el 1er JPL usa el número solo: «7086573» → 7086573).
Otras notaciones no se interpretan. Ambos extremos del bloque se incluyen.

Cada cita es (fecha, hora) con hora "" (no se imprime) o "HH:MM".
"""

import re
from datetime import date, datetime, time

from .cartas import ahora_chile

# Hora opcional: 9:30, 09:30, 09.30, 0930 no (ambiguo con folios); «hrs», «h» o «horas» opcional al final.
_HORA = r"([0-9]{1,2}[:.][0-9]{2})\s*(?:hrs?\.?|horas|h)?"

# Entre la fecha y la hora va un espacio o una coma («14/12/2026, 09:30»).
_SEP_HORA = r"(?:\s*,\s*|\s+)(?:a\s+las\s+)?"
_LINEA = re.compile(
    r"^\s*(?:([0-9]+)\s*(?:-|–|—|a|hasta)\s*([0-9]+)\s*[:=]?\s*)?([0-9]{1,2}/[0-9]{1,2}/[0-9]{4})(?:" + _SEP_HORA + _HORA + r")?\s*$",
    re.IGNORECASE,
)
_FECHA_HORA = re.compile(r"^\s*([0-9]{1,2}/[0-9]{1,2}/[0-9]{4})(?:" + _SEP_HORA + _HORA + r")?\s*$", re.IGNORECASE)
# Varias fechas en una línea, separadas por coma: se corta solo antes de otra fecha.
_ENTRE_FECHAS = re.compile(r"\s*,\s*(?=[0-9]{1,2}/[0-9]{1,2}/[0-9]{4})")
# Copiado desde Word, un PDF o un correo: espacios duros y caracteres invisibles.
_INVISIBLES = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"), None)


def _limpio(texto):
    return str(texto or "").translate(_INVISIBLES)


DIAS_MAXIMOS_ADELANTE = 366


def correlativo_rol(rol):
    """El folio de un ROL: «2026-Y-127795» → 127795, «13Y95046/26» → 95046,
    «7086573» → 7086573 (el ROL es el número solo, como en el 1er JPL).
    None si el ROL no tiene ninguna de esas formas."""
    texto = _limpio(rol).strip()
    if texto.isdecimal() and texto.isascii() and len(texto) <= 18:
        return int(texto)
    m = re.fullmatch(r"\d+\s*Y\s*(\d+)\s*/\s*\d+", texto, re.IGNORECASE)
    if m:
        return int(m.group(1))
    m = re.fullmatch(r"\d{4}\s*-\s*[A-Za-z]\d*\s*-\s*(\d+)", texto)
    return int(m.group(1)) if m else None


def _ahora(hoy, ahora):
    """(hoy, hora actual) en Chile. `hoy` solo (pruebas): la hora actual es
    el inicio del día, así que cualquier hora de hoy es válida."""
    if hoy is None and ahora is None:
        momento = ahora_chile()
        return momento.date(), momento.time().replace(second=0, microsecond=0)
    return hoy or date.today(), ahora or time(0, 0)


def _hora(texto, n):
    """«9:30» / «09.30» → «09:30». "" si no hay. ValueError si no es una hora."""
    if not texto:
        return ""
    h, m = (int(x) for x in re.split(r"[:.]", texto))
    if h > 23 or m > 59:
        raise ValueError(f"Línea {n}: «{texto}» no es una hora válida (HH:MM, de 00:00 a 23:59).")
    return f"{h:02d}:{m:02d}"


def _fecha(texto, n, hoy, ahora, hora):
    try:
        fecha = datetime.strptime(texto, "%d/%m/%Y").date()
    except ValueError:
        raise ValueError(f"Línea {n}: «{texto}» no es una fecha válida (dd/mm/aaaa).") from None
    if (fecha - hoy).days > DIAS_MAXIMOS_ADELANTE:
        raise ValueError(f"Línea {n}: la fecha {texto} está a más de un año: revisa el año.")
    if fecha < hoy:
        raise ValueError(f"Línea {n}: la fecha {texto} ya pasó; la audiencia debe ser desde hoy en adelante.")
    if fecha == hoy and hora and hora <= ahora.strftime("%H:%M"):
        raise ValueError(f"Línea {n}: hoy a las {hora} ya pasó; elige una hora posterior u otro día.")
    return fecha


def parsear_fechas_audiencia(texto, hoy=None, ahora=None):
    """Devuelve [(desde|None, hasta|None, date, hora)]. Levanta ValueError con
    un mensaje para la persona si el texto no se entiende o no es coherente."""
    hoy, ahora = _ahora(hoy, ahora)
    bloques = []
    for n, linea in enumerate(_limpio(texto).splitlines(), 1):
        if not linea.strip():
            continue
        m = _LINEA.match(linea)
        if not m:
            raise ValueError(
                f"Línea {n}: «{linea.strip()}» no se entiende. Escribe «desde-hasta dd/mm/aaaa HH:MM» "
                f"(por ejemplo 127795-129000 14/12/2026 09:30; la hora es opcional) o solo la fecha."
            )
        desde, hasta, f, h = m.groups()
        hora = _hora(h, n)
        fecha = _fecha(f, n, hoy, ahora, hora)
        if desde is not None:
            desde, hasta = int(desde), int(hasta)
            if desde > hasta:
                raise ValueError(f"Línea {n}: el folio inicial ({desde}) es mayor que el final ({hasta}).")
        bloques.append((desde, hasta, fecha, hora))
    if not bloques:
        raise ValueError("Escribe al menos una fecha de audiencia.")
    globales = [b for b in bloques if b[0] is None]
    if globales and len(bloques) > 1:
        raise ValueError("Escribe una sola fecha para toda la nómina, o bloques de folios «desde-hasta fecha»; no ambos ni varias fechas sueltas.")
    con_rango = sorted(b[:2] for b in bloques if b[0] is not None)
    for (d1, h1), (d2, h2) in zip(con_rango, con_rango[1:]):
        if d2 <= h1:
            raise ValueError(f"Los bloques {d1}-{h1} y {d2}-{h2} se solapan.")
    return bloques


def cita_de_rol(bloques, rol):
    """(fecha, hora) del bloque que contiene el folio del ROL (None si ninguno)."""
    n = correlativo_rol(rol)
    for desde, hasta, fecha, hora in bloques:
        if desde is None:
            return fecha, hora
        if n is not None and desde <= n <= hasta:
            return fecha, hora
    return None


def bloques_a_json(bloques):
    return [[d, h, f.isoformat(), hora] for d, h, f, hora in bloques]


def bloques_de_json(datos):
    """Acepta también el formato anterior, sin hora ([desde, hasta, fecha])."""
    return [(b[0], b[1], date.fromisoformat(b[2]), b[3] if len(b) > 3 else "") for b in datos]


def texto_cita(fecha, hora):
    """«14/12/2026» o «14/12/2026 09:30»: como se muestra en pantalla."""
    return fecha.strftime("%d/%m/%Y") + (f" {hora}" if hora else "")


# ── Reparto por tandas ────────────────────────────────────────────────────
# Algunos Juzgados dividen el volumen en grupos de 200 o 300 personas y
# asignan 3 o 4 días: la primera tanda cita a la primera fecha, y así.

def parsear_fechas_por_tanda(texto, hoy=None, ahora=None):
    """Una fecha (con hora opcional) por línea, en el orden en que se usan.
    Devuelve [(date, hora)]. Levanta ValueError con un mensaje para la persona."""
    hoy, ahora = _ahora(hoy, ahora)
    citas = []
    trozos = [(n, t) for n, linea in enumerate(_limpio(texto).splitlines(), 1) for t in _ENTRE_FECHAS.split(linea)]
    for n, linea in trozos:
        if not linea.strip():
            continue
        m = _FECHA_HORA.match(linea)
        if not m:
            raise ValueError(
                f"Línea {n}: «{linea.strip()}» no es una fecha (dd/mm/aaaa, con hora HH:MM opcional). "
                f"Con «cartas por fecha» escribe solo las fechas, una por línea."
            )
        hora = _hora(m.group(2), n)
        fecha = _fecha(m.group(1), n, hoy, ahora, hora)
        if (fecha, hora) in citas:
            raise ValueError(f"Línea {n}: la fecha {linea.strip()} está repetida.")
        citas.append((fecha, hora))
    if not citas:
        raise ValueError("Escribe al menos una fecha de audiencia.")
    return citas


def cita_de_carta(citas, por_fecha, indice):
    """La (fecha, hora) de la carta número `indice` (0 = la primera) o None si
    las fechas no alcanzan."""
    posicion = indice // por_fecha
    return citas[posicion] if posicion < len(citas) else None


def fechas_necesarias(n_cartas, por_fecha):
    return -(-n_cartas // por_fecha)
