"""
Cartas del Juzgado generadas a partir de plantillas Word editables — una
por Juzgado y por TIPO de carta.

Tipos de carta (los tres existen en los 3 Juzgados):

    CITACION             cita a la audiencia (Art. 3° Ley 18.287)
    CITACION_SENTENCIA   cita y avisa que, de no concurrir, queda condenado
    SENTENCIA            notifica la sentencia ya dictada (Art. 18° Ley 18.287)

El texto legal de cada carta vive en el propio .docx de cada Juzgado
(motor/plantillas_defecto/jplN/<tipo>.docx, adaptadas de los ejemplos que
entregó cada Juzgado; cada Juzgado puede subir las suyas desde /plantilla/,
ver nucleo.models.Juzgado). Este módulo solo rellena los marcadores
docxtpl (estilo Jinja2) con los datos reales de cada carta.

══════════════════════════════════════════════════════════════════════
MARCADORES DISPONIBLES EN LA PLANTILLA (contexto de una carta)
══════════════════════════════════════════════════════════════════════

Texto simple — se usan con {{ nombre_del_marcador }}:

    juzgado_nombre        "PRIMER JUZGADO DE POLICÍA LOCAL"
    ciudad                "Maipú"
    direccion_juzgado     la de nucleo.models.Juzgado.direccion
    fecha_hoy             "11 de octubre de 2026"
    nombre_infractor
    domicilio_infractor
    comuna_infractor
    rut_infractor
    vehiculo               "MARCA, MODELO"
    patente                con dígito verificador si lo hay, ej. "AAAA11-1"
    clausula_audiencia     "el día 06/10/2026, a las 09:30 hrs." (o "en fecha
                            y hora a coordinar con el Juzgado" si no hay cupo
                            en la agenda) — solo en cartas con citación
    fecha_audiencia        "06/10/2026": la fecha de la audiencia (citación)
                            o de la sentencia (carta de sentencia)
    fecha_audiencia_larga  "6 de octubre de 2026": la misma fecha en palabras,
                            como fecha_hoy ("" si no hay fecha, p. ej. a
                            coordinar). La carta de sentencia del 1er JPL la
                            usa como fecha de la resolución.
    hora_audiencia         "09:30" (vacío en sentencia o sin hora)
    condena_monto          "1 UTM" — monto de la condena por infracción
                            (si las infracciones de la patente tienen multas
                            distintas, "la multa indicada"; para escribir
                            "una multa de 1 UTM" sin que con multas distintas
                            diga "una multa de la multa indicada":
                            {% if 'UTM' in condena_monto %}una multa de {% endif %}{{ condena_monto }})
    parte, total_partes    si la patente tiene más infracciones que caben en
                            una página, la carta sale en varias partes
    causa_desde, causa_hasta, total_causas
                            "infracciones 21 a 25 de 25"
    numero_carta           correlativo único en todo el envío
    reg                    folio/Reg N°, o "«folio carta trámite»" si no hay
    monto_total_txt        ej. "3 UTM ($195.000)"
    nombre_firmante
    cargo_firma            "SECRETARIO" / "SECRETARIA" / ...
    bloque_postal          ej. "SANTIAGO 16" (franqueo/zona de Correos)
    texto_citacion         (compatibilidad) párrafo de citación ya armado

Imágenes — se usan igual, con {{ }}, pero son opcionales: si el Juzgado
no cargó esa imagen (ver Juzgado.logo/sello_judicial/firma), quedan
vacías (sello_img, firma_foto) o con una línea punteada en vez de firma
(linea_firma, firma_img); sin logo propio se usa el logo municipal (LOGO_DEFECTO):

    logo_img
    sello_img
    firma_img       la imagen de la firma, o la línea punteada si no hay
                    (la que usan las plantillas por defecto)
    firma_foto      solo la imagen de la firma ("" si no hay)
    linea_firma     solo la línea punteada ("" si hay firma cargada)

El timbre (sello_img) conviene ponerlo en su propio párrafo entre
"{%p if sello_img %}" y "{%p endif %}": si el juzgado no lo cargó, el
párrafo desaparece y no deja una línea en blanco.

Tabla de causas — una fila por infracción de esta carta. Para que
docxtpl repita la fila de la tabla hacen falta 3 filas en la plantilla
(ver motor/plantillas_defecto/): una fila que solo diga
"{%tr for causa in causas %}", la fila con los datos reales
({{ causa.rol }}, etc.) y una fila que solo diga "{%tr endfor %}".

    causas[].nro_parte
    causas[].rol
    causas[].fecha
    causas[].hora
    causas[].lugar
    causas[].disposicion
    causas[].monto_utm     "1 UTM"
    causas[].monto_txt     "1 UTM ($65.000)"
"""

import functools
import io
import logging
import os
import re
from dataclasses import dataclass

import pandas as pd

from .excel_seguro import df_a_xlsx
from docx.oxml.ns import qn
from docx.shared import Inches
from docxcompose.composer import Composer
from docxtpl import DocxTemplate, InlineImage
from jinja2 import Environment, StrictUndefined, UndefinedError

from .agenda import SLOT_SIN_AGENDA
from .ejecucion_lotes import EjecutorEnSerie, Tarea
from .agrupacion import expandir_en_paginas
from .revisiones import plantilla_limpia
from .cartas import (
    BLOQUE_POSTAL_DEFECTO,
    ENTIDAD_DENUNCIANTE_DEFECTO,
    MOTIVO_INFRACCION_DEFECTO,
    ahora_chile,
    clausula_audiencia,
    condena_monto_txt,
    fecha_en_palabras,
    fecha_hoy,
    fmt_utm,
    fmt_utm_simple,
    formatear_rol,
    patente_completa,
)

TIPO_CITACION = "CITACION"
TIPO_CITACION_SENTENCIA = "CITACION_SENTENCIA"
TIPO_SENTENCIA = "SENTENCIA"
TIPOS_CARTA = (TIPO_CITACION, TIPO_CITACION_SENTENCIA, TIPO_SENTENCIA)

DIR_DEFECTO = os.path.join(os.path.dirname(__file__), "plantillas_defecto")
LOGO_DEFECTO = os.path.join(DIR_DEFECTO, "logo_maipu.png")

# Caja (ancho, alto máximos, en pulgadas) de cada imagen. La imagen se
# achica hasta caber, sin deformarse: lo que cada juzgado sube tiene
# cualquier proporción (el 3er JPL usa una sola imagen vertical con firma y
# timbre), y una imagen más alta que su caja empuja la tabla de multas a
# una segunda hoja. No son ajustables desde la plantilla: InlineImage
# necesita el tamaño al renderizar. Medido con LibreOffice el 29-oct-2026
# (motor/tests/test_paginas.py): con timbre y firma apilados caben las
# MAX_CAUSAS_POR_PAGINA_DEFECTO infracciones en una hoja también en el peor
# caso realista de la nómina (nombre, domicilio y lugar más largos, página
# de continuación); el 2do JPL con firma y timbre no admite más alto.
CAJA_LOGO_IN = (0.5, 0.75)    # el logo municipal es vertical: 0,5 × 0,73
CAJA_SELLO_IN = (0.9, 0.45)
CAJA_FIRMA_IN = (1.4, 0.5)
# Sin timbre aparte (p. ej. una sola imagen con firma y timbre), la firma
# usa parte del alto que habría ocupado el timbre.
CAJA_FIRMA_SIN_SELLO_IN = (1.4, 0.8)

# Infracciones que caben en una página con las plantillas por defecto (ver
# el comentario de nucleo.models.Juzgado.max_causas_por_pagina).
MAX_CAUSAS_POR_PAGINA_DEFECTO = 12

LINEA_FIRMA_DEFECTO = "........................................."

_ORDINALES = {"PRIMER": 1, "SEGUNDO": 2, "TERCER": 3}

logger = logging.getLogger(__name__)


class PlantillaNoDisponible(Exception):
    """No hay plantilla utilizable para ese Juzgado y tipo de carta."""


def numero_juzgado(slug, nombre=""):
    """1, 2 o 3 según el slug ('jpl2') o, si el slug no sigue ese patrón,
    el nombre ('SEGUNDO JUZGADO DE POLICÍA LOCAL'). None si no se puede
    deducir."""
    m = re.search(r"(\d+)", slug or "")
    if m:
        return int(m.group(1))
    for palabra, n in _ORDINALES.items():
        if palabra in (nombre or "").upper():
            return n
    return None


def ruta_plantilla_defecto(slug, nombre, tipo):
    """Ruta de la plantilla del repo para ese Juzgado y tipo, o None."""
    n = numero_juzgado(slug, nombre)
    if n is None:
        return None
    ruta = os.path.join(DIR_DEFECTO, f"jpl{n}", f"{tipo.lower()}.docx")
    return ruta if os.path.exists(ruta) else None


def resolver_plantilla(config, tipo):
    """La plantilla propia del Juzgado para `tipo` si la subió
    (config["plantillas_word"][tipo]); si no, la del repo. Si no hay
    ninguna, FALLA con un mensaje claro: usar a ciegas el texto legal de
    otro Juzgado sería peor que no generar."""
    if tipo not in TIPOS_CARTA:
        raise PlantillaNoDisponible(f"Tipo de carta desconocido: {tipo!r}.")
    propia = (config.get("plantillas_word") or {}).get(tipo)
    if propia and os.path.exists(propia):
        return propia
    defecto = ruta_plantilla_defecto(config.get("slug_juzgado"), config.get("nombre_juzgado"), tipo)
    if defecto:
        return defecto
    raise PlantillaNoDisponible(
        f"No hay plantilla de {tipo} para el juzgado "
        f"{config.get('nombre_juzgado') or config.get('slug_juzgado')!r}: "
        "súbela en la pantalla Plantilla."
    )


def construir_contexto(pg, slot_audiencia, numero_carta, config):
    """Arma el dict de datos de UNA carta (una patente/página) — lo que
    la plantilla puede leer con {{ }}. Las imágenes se agregan aparte,
    en renderizar_carta(), porque InlineImage necesita la instancia de
    DocxTemplate que las va a insertar."""
    tipo = config.get("tipo_carta", TIPO_CITACION)
    ciudad = config.get("ciudad", "Maipú")
    utm_valor = config["utm_valor"]
    entidad_denunciante = config.get("entidad_denunciante") or ENTIDAD_DENUNCIANTE_DEFECTO
    motivo_infraccion = config.get("motivo_infraccion") or MOTIVO_INFRACCION_DEFECTO
    bloque_postal = config.get("bloque_postal") or BLOQUE_POSTAL_DEFECTO
    max_causas = config.get("max_causas_por_pagina", MAX_CAUSAS_POR_PAGINA_DEFECTO)

    pat = pg["patente"]
    info = pg["info"]
    chunk = pg["chunk"]
    parte = pg["parte"]
    total_partes = pg["total_partes"]
    total_causas = pg["total_causas"]
    pat_completa = patente_completa(pat, info["digPat"])
    causa_desde = (parte - 1) * max_causas + 1
    causa_hasta = (parte - 1) * max_causas + len(chunk)

    if tipo == TIPO_SENTENCIA:
        fecha_aud, hora_aud = config.get("fecha_audiencia") or "", ""
    else:
        fecha_aud, hora_aud = slot_audiencia
    hora_txt = f"{hora_aud} hrs." if hora_aud else ""
    reg = info.get("reg_raw") or "«folio carta trámite»"
    utm_total = sum(c["monto"] for c in info["causas"])

    oportunidad_txt = "1 oportunidad" if total_causas == 1 else f"{total_causas} oportunidades"
    texto_citacion = (
        f"De conformidad al Art. 3° de la Ley 18.287, cítese a don (a): {info['nombre']}, "
        f"propietario (a) del vehículo placa patente {pat_completa}, denunciado por la "
        f"{entidad_denunciante}, por {motivo_infraccion} en {oportunidad_txt}"
        + (f" — parte {parte} de {total_partes}, infracciones {causa_desde} a {causa_hasta}"
           if total_partes > 1 else "")
        + f" (detalle en tabla adjunta) — a prestar declaración indagatoria "
          f"{clausula_audiencia(fecha_aud, hora_txt)}, bajo apercibimiento del artículo 170 de la Ley "
          f"18.290, y de dictar sentencia sin más trámite de conformidad al Art. 15 de la "
          f"Ley 18.287."
    )

    cargo = config.get("cargo_firma", "SECRETARIO")
    placeholder_firmante = config.get("secretario_placeholder") or f"NOMBRE {cargo}(A) — PENDIENTE"
    nombre_firmante = config.get("nombre_firmante") or placeholder_firmante

    return {
        "tipo_carta": tipo,
        "juzgado_nombre": config["nombre_juzgado"],
        "ciudad": ciudad,
        "direccion_juzgado": config.get("direccion_juzgado", ""),
        "fecha_hoy": fecha_hoy(),
        "nombre_infractor": info["nombre"],
        "domicilio_infractor": info["domicilio"],
        "comuna_infractor": info["comuna"],
        "rut_infractor": info.get("rut", "—"),
        "vehiculo": info.get("vehiculo", "—"),
        "patente": pat_completa,
        "clausula_audiencia": "" if tipo == TIPO_SENTENCIA else clausula_audiencia(fecha_aud, hora_txt),
        "fecha_audiencia": fecha_aud,
        "fecha_audiencia_larga": fecha_en_palabras(fecha_aud),
        "hora_audiencia": hora_aud,
        "condena_monto": condena_monto_txt(info["causas"]),
        "parte": parte,
        "total_partes": total_partes,
        "causa_desde": causa_desde,
        "causa_hasta": causa_hasta,
        "total_causas": total_causas,
        "texto_citacion": texto_citacion,
        "numero_carta": numero_carta,
        "reg": reg,
        "monto_total_txt": fmt_utm(utm_total, utm_valor),
        "nombre_firmante": nombre_firmante,
        "cargo_firma": cargo,
        "bloque_postal": bloque_postal,
        "causas": [
            {
                "nro_parte": c["nroParte"],
                "rol": formatear_rol(c.get("rol_raw")),
                "fecha": c["fecha"],
                "hora": c["hora"],
                "lugar": c["lugar"],
                "disposicion": c["disposicion"],
                "monto_utm": fmt_utm_simple(c["monto"]),
                "monto_txt": fmt_utm(c["monto"], utm_valor),
            }
            for c in chunk
        ],
    }


def tamano_en_caja(ruta, caja):
    """(ancho, alto) en pulgadas de la imagen ajustada a `caja` (ancho, alto
    máximos), con su proporción: se escala hasta que el lado que limita toca
    la caja, así que una imagen chica en píxeles también se agranda hasta
    ese tamaño. Usa los píxeles tal como están guardados (sin aplicar la
    rotación EXIF), que es como Word los muestra."""
    stat = os.stat(ruta)
    return _tamano_en_caja(ruta, stat.st_mtime_ns, stat.st_size, caja)


@functools.lru_cache(maxsize=64)
def _tamano_en_caja(ruta, _mtime, _tamano, caja):
    # Pillow ya es dependencia (ImageField de Juzgado); solo lee la cabecera.
    from PIL import Image

    with Image.open(ruta) as imagen:
        ancho_px, alto_px = imagen.size
    max_ancho, max_alto = caja
    escala = min(max_ancho / ancho_px, max_alto / alto_px)
    return round(ancho_px * escala, 3), round(alto_px * escala, 3)


def renderizar_carta(ruta_plantilla, contexto, config):
    """Renderiza UNA carta con docxtpl y devuelve el Document en memoria
    (python-docx), sin guardar a disco todavía."""
    # Sin control de cambios ni comentarios: si no, saldrían impresos.
    tpl = DocxTemplate(plantilla_limpia(ruta_plantilla))
    ctx = dict(contexto)
    hay_sello = bool(config.get("sello_path") and os.path.exists(config["sello_path"]))
    for clave, clave_ruta, caja, valor_vacio in [
        ("logo_img", "logo_path", CAJA_LOGO_IN, ""),
        ("sello_img", "sello_path", CAJA_SELLO_IN, ""),
        ("firma_foto", "firma_path", CAJA_FIRMA_IN if hay_sello else CAJA_FIRMA_SIN_SELLO_IN, ""),
    ]:
        ruta = config.get(clave_ruta)
        if clave == "logo_img" and not (ruta and os.path.exists(ruta)):
            ruta = LOGO_DEFECTO
        if ruta and os.path.exists(ruta):
            ancho, alto = tamano_en_caja(ruta, caja)
            ctx[clave] = InlineImage(tpl, ruta, width=Inches(ancho), height=Inches(alto))
        else:
            ctx[clave] = valor_vacio
    # Firma: la imagen si el Juzgado la cargó; si no, una línea punteada
    # sobre el nombre (cartas que se firman a mano). `firma_img` es lo uno
    # o lo otro (compatibilidad); las plantillas por defecto usan
    # firma_foto (solo la imagen) y linea_firma (solo la línea).
    hay_firma = bool(ctx["firma_foto"])
    ctx["linea_firma"] = "" if hay_firma else LINEA_FIRMA_DEFECTO
    ctx["firma_img"] = ctx["firma_foto"] if hay_firma else LINEA_FIRMA_DEFECTO
    # autoescape: un «&» o «<» en un nombre o en el Reg N° rompería el XML del
    # Word y la carta saldría con el texto cortado, sin ningún error.
    tpl.render(ctx, autoescape=True)
    # ¡Nunca tpl.get_docx() después de render()! get_docx() llama a
    # init_docx(reload=True), que como is_rendered ya quedó en True acá
    # vuelve a LEER la plantilla original sin renderizar, pisando el
    # resultado. El documento ya renderizado vive en el atributo .docx.
    return tpl.docx


def _empezar_en_hoja_nueva(doc):
    """Marca el primer párrafo de la carta con «salto de página anterior».

    No se agrega un párrafo con el salto al final de la carta anterior: si
    esa carta llena la hoja justo hasta el final (12 infracciones de textos
    largos, timbre y firma), ese párrafo extra cae solo en la hoja siguiente
    y el salto deja una hoja en blanco entre dos cartas. Si la carta no
    empieza con un párrafo (p. ej. una tabla), se antepone uno vacío con la
    marca."""
    from docx.oxml import OxmlElement

    cuerpo = doc.element.body
    primero = cuerpo[0] if len(cuerpo) else None
    if primero is None or primero.tag != qn("w:p"):
        primero = OxmlElement("w:p")
        cuerpo.insert(0, primero)
    ppr = primero.get_or_add_pPr()
    existente = ppr.find(qn("w:pageBreakBefore"))
    if existente is not None:
        # <w:pageBreakBefore w:val="0"/> en una plantilla subida lo apagaría.
        existente.attrib.pop(qn("w:val"), None)
    else:
        salto = OxmlElement("w:pageBreakBefore")
        # Orden del esquema de pPr: pStyle, keepNext, keepLines, pageBreakBefore, ...
        anteriores = [ppr.find(qn(t)) for t in ("w:pStyle", "w:keepNext", "w:keepLines")]
        anteriores = [e for e in anteriores if e is not None]
        if anteriores:
            anteriores[-1].addnext(salto)
        else:
            ppr.insert(0, salto)


def combinar_cartas(documentos):
    """Une varios Document (uno por carta) en 1 solo .docx; cada carta
    después de la primera empieza en una hoja nueva (ver
    _empezar_en_hoja_nueva) — ninguna antes de la primera, igual que
    is_first_page en el motor anterior."""
    maestro = documentos[0]
    composer = Composer(maestro)
    for doc in documentos[1:]:
        _empezar_en_hoja_nueva(doc)
        composer.append(doc)
    return maestro


def contexto_de_ejemplo(tipo=TIPO_CITACION):
    """Contexto con datos ficticios — para validar que una plantilla
    recién subida renderiza sin errores y trae los datos esenciales
    (ver validar_plantilla), y como referencia rápida de qué forma tienen
    los datos reales de construir_contexto()."""
    ctx = {
        "tipo_carta": tipo,
        "juzgado_nombre": "PRIMER JUZGADO DE POLICÍA LOCAL (EJEMPLO)",
        "ciudad": "Maipú",
        "direccion_juzgado": "Av. Pajaritos 1234",
        "fecha_hoy": fecha_hoy(),
        "nombre_infractor": "JUAN EJEMPLO PÉREZ",
        "domicilio_infractor": "Calle Ejemplo 123",
        "comuna_infractor": "Maipú",
        "rut_infractor": "11.111.111-1",
        "vehiculo": "Chevrolet, Spark",
        "patente": "ZZZZ99-9",
        "clausula_audiencia": "el día 15/10/2026, a las 09:30 hrs.",
        "fecha_audiencia": "15/10/2026",
        "fecha_audiencia_larga": "15 de octubre de 2026",
        "hora_audiencia": "09:30",
        "condena_monto": "3 UTM",
        "parte": 1,
        "total_partes": 1,
        "causa_desde": 1,
        "causa_hasta": 2,
        "total_causas": 2,
        "texto_citacion": "(texto de ejemplo del párrafo de citación)",
        "numero_carta": 1,
        "reg": "R-0000",
        "monto_total_txt": "2 UTM ($130.000)",
        "nombre_firmante": "NOMBRE DE EJEMPLO",
        "cargo_firma": "SECRETARIO",
        "bloque_postal": BLOQUE_POSTAL_DEFECTO,
        "causas": [
            {"nro_parte": "1001", "rol": "1-T-2026", "fecha": "01/09/2026", "hora": "08:00",
             "lugar": "Autopista Ejemplo Uno", "disposicion": "TAG no vigente",
             "monto_utm": "1 UTM", "monto_txt": "1 UTM ($65.000)"},
            {"nro_parte": "1002", "rol": "PENDIENTE", "fecha": "02/09/2026", "hora": "09:00",
             "lugar": "Autopista Ejemplo Dos", "disposicion": "TAG no vigente",
             "monto_utm": "1 UTM", "monto_txt": "1 UTM ($65.000)"},
        ],
    }
    if tipo == TIPO_SENTENCIA:
        ctx["clausula_audiencia"] = ""
        ctx["hora_audiencia"] = ""
    return ctx


# Qué debe aparecer, como mínimo, en el texto de una carta renderizada con
# contexto_de_ejemplo(): (valor de ejemplo —o una tupla de formas válidas—,
# marcador, descripción). Si una
# plantilla subida no los trae, está incompleta — p. ej. un Word nuevo
# sin los marcadores — y es mejor rechazarla al subirla que descubrirlo
# imprimiendo cartas sin el nombre ni la patente del infractor.
#
# El RUT no está en la lista: hay juzgados cuya carta no lo imprime.
_OBLIGATORIOS_COMUNES = [
    ("JUAN EJEMPLO PÉREZ", "nombre_infractor", "el nombre del infractor"),
    ("ZZZZ99-9", "patente", "la patente"),
    ("Autopista Ejemplo Dos", "causas (fila repetida {%tr for causa in causas %})",
     "la tabla con una fila por infracción"),
]
_OBLIGATORIOS_POR_TIPO = {
    TIPO_CITACION: [("el día 15/10/2026, a las 09:30 hrs.", "clausula_audiencia", "la fecha y hora de la audiencia")],
    TIPO_CITACION_SENTENCIA: [
        ("el día 15/10/2026, a las 09:30 hrs.", "clausula_audiencia", "la fecha y hora de la audiencia"),
        ("3 UTM", "condena_monto", "el monto de la condena"),
    ],
    TIPO_SENTENCIA: [
        (("15/10/2026", "15 de octubre de 2026"), "{{ fecha_audiencia }} o {{ fecha_audiencia_larga }}",
         "la fecha de la sentencia"),
        ("3 UTM", "condena_monto", "el monto de la condena"),
    ],
}


MARCADOR_DESCONOCIDO = "La plantilla usa un marcador que no existe"


def texto_de(doc):
    """Texto plano de un Document (párrafos y celdas de tablas, en orden),
    uniendo los runs de cada párrafo para que un dato partido en varios
    runs por el formato igual se encuentre."""
    from docx.oxml.ns import qn
    return "\n".join(
        "".join(t.text or "" for t in p.iter(qn("w:t")))
        for p in doc.element.body.iter(qn("w:p"))
    )


def validar_plantilla(archivo, tipo=None):
    """Intenta renderizar `archivo` (ruta o archivo subido) con
    contexto_de_ejemplo(), sin imágenes reales, para detectar errores de
    sintaxis de marcadores (ej. un {%tr for %} sin su {%tr endfor %}) ANTES
    de guardar la plantilla — mejor que recién enterarse la próxima vez
    que alguien suba una nómina y se rompan todas las cartas.

    Un marcador que no existe (p. ej. {{ domicilio_infrator }}) también
    se rechaza: al generar saldría vacío sin que nadie lo note.

    Si se indica el `tipo` de carta, además comprueba que la carta
    renderizada contenga los datos esenciales de ese tipo (nombre,
    patente, tabla de infracciones y la fecha de la audiencia/sentencia).
    Devuelve (es_valida, mensaje_error)."""
    ctx = contexto_de_ejemplo(tipo or TIPO_CITACION)
    ctx.update(logo_img="", sello_img="", firma_foto="", linea_firma=LINEA_FIRMA_DEFECTO,
               firma_img=LINEA_FIRMA_DEFECTO)
    # Dos pasadas: la carta normal y la de una patente partida en varias
    # partes, para que un marcador mal escrito dentro de un
    # {% if total_partes > 1 %} también se vea.
    en_partes = dict(ctx, parte=2, total_partes=2, causa_desde=13, causa_hasta=14, total_causas=14)
    contenido = archivo.read() if hasattr(archivo, "read") else None
    try:
        for i, contexto in enumerate((ctx, en_partes)):
            fuente = io.BytesIO(contenido) if contenido is not None else archivo
            tpl = DocxTemplate(plantilla_limpia(fuente))
            tpl.render(contexto, jinja_env=Environment(undefined=StrictUndefined))
            if i == 0:
                texto = texto_de(tpl.docx)
    except UndefinedError as exc:
        nombres = re.findall(r"'([^']+)'", str(exc))
        nombre = nombres[-1] if nombres else str(exc)
        return False, f"{MARCADOR_DESCONOCIDO}: «{nombre}». Revisa cómo está escrito (lista de marcadores en la ayuda)."
    except Exception as exc:
        return False, str(exc)
    if tipo is not None:
        if tipo not in TIPOS_CARTA:
            return False, f"Tipo de carta desconocido: {tipo!r}."
        faltan = [
            f"{desc} ({{{{ {marcador} }}}})" if "{" not in marcador else f"{desc} ({marcador})"
            for valor, marcador, desc in _OBLIGATORIOS_COMUNES + _OBLIGATORIOS_POR_TIPO[tipo]
            if not any(v in texto for v in ((valor,) if isinstance(valor, str) else valor))
        ]
        if faltan:
            return False, "A la plantilla le falta: " + "; ".join(faltan) + "."
    return True, ""


def _sin_guion(valor):
    """El «—» con que la carta marca un dato faltante queda como celda vacía."""
    valor = str(valor or "").strip()
    return "" if valor == "—" else valor


# Excel no guarda más de 32.767 caracteres en una celda (openpyxl corta sin avisar).
_MAX_CELDA = 32_000


def _lista(valores):
    """Un valor por causa, en el orden de la carta, separados por coma. Sin
    quitar repetidos: así el N° de Parte y el Rol de una misma causa quedan
    en la misma posición de sus celdas. Si no cabe en una celda de Excel, se
    corta entre dos valores y se dice cuántos faltan."""
    valores = list(valores)
    texto = ", ".join(valores)
    if len(texto) <= _MAX_CELDA:
        return texto
    caben, largo = 0, 0
    for v in valores:
        largo += len(v) + 2
        if largo > _MAX_CELDA:
            break
        caben += 1
    return ", ".join(valores[:caben]) + f" … (y {len(valores) - caben} más)"


def _seguimiento_de_lote(lote_patentes, num_lote, primera_carta, tipo_carta):
    """Filas del Excel de seguimiento de un lote: UNA por carta (patente y
    RUT), con su N° de Carta (correlativo desde `primera_carta`), los datos
    del denunciado y los N° de Parte y Roles de sus causas, cada uno en una
    celda («—» = sin N° de parte; «PENDIENTE» = sin Rol, como en la carta)."""
    return [
        {
            "Lote": num_lote,
            "N° de Carta": numero_carta,
            "Tipo de carta": tipo_carta,
            "Patente": info.get("placa", patente),
            "RUT": _sin_guion(info.get("rut")),
            # Un trabajo encolado antes de existir los campos por separado
            # solo trae el nombre completo: va en «Nombre del denunciado».
            "Nombre del denunciado": _sin_guion(info.get("nombre_pila", info.get("nombre"))),
            "APELLIDO 1": _sin_guion(info.get("apellido_paterno")),
            "APELLIDO 2": _sin_guion(info.get("apellido_materno")),
            "DOMICILIO INFRACTOR": _sin_guion(info.get("domicilio")),
            "Comuna": _sin_guion(info.get("comuna")),
            "Reg N°": info.get("reg_raw", ""),
            "N° de Parte": _lista(str(causa["nroParte"] or "—") for causa in info["causas"]),
            "Rol": _lista(formatear_rol(causa.get("rol_raw")) for causa in info["causas"]),
        }
        for numero_carta, (patente, info) in enumerate(lote_patentes, primera_carta)
    ]


def _armar_lote(lote_patentes, num_lote, primera_carta, slots, config, ruta_plantilla, max_causas,
                nombre_archivo):
    """Renderiza y guarda UN archivo Word de cartas."""
    numero_por_patente = {pat: n for n, (pat, _) in enumerate(lote_patentes, primera_carta)}
    documentos_carta = []
    for pg in expandir_en_paginas(dict(lote_patentes), max_causas):
        slot = slots.get(pg["clave"], SLOT_SIN_AGENDA)
        contexto = construir_contexto(pg, slot, numero_por_patente[pg["clave"]], config)
        documentos_carta.append(renderizar_carta(ruta_plantilla, contexto, config))
    # Se escribe aparte y se renombra al final: si el proceso muere a mitad
    # de guardar, no queda un .docx truncado con el nombre definitivo (al
    # retomar la corrida se daría por hecho).
    temporal = f"{nombre_archivo}.tmp"
    combinar_cartas(documentos_carta).save(temporal)
    os.replace(temporal, nombre_archivo)


@dataclass(frozen=True)
class _Encargo:
    """Lo que es igual para todos los lotes de una generación."""

    slots: dict
    config: dict
    ruta_plantilla: str
    max_causas: int
    reanudar: bool
    conversor_pdf: object = None    # ver motor.pdf.ConversorLibreOffice; None si no se pidió PDF

    @property
    def con_pdf(self):
        return self.conversor_pdf is not None

    def lote_listo(self, plan):
        """¿El paquete ya quedó completo en una pasada anterior de esta corrida?"""
        return _es_docx(plan.archivo) and (not self.con_pdf or self.conversor_pdf.listo(plan.archivo))

    def archivos_de(self, plan):
        return [plan.archivo] + ([self.conversor_pdf.ruta_de(plan.archivo)] if self.con_pdf else [])


def _producir_lote(plan, encargo):
    """Deja listo UN paquete: su Word y, si se pidió, su PDF. Al reanudar no
    rehace el Word que ya está completo. Devuelve el motivo por el que el
    PDF no salió, o None: si el PDF falla —por lo que sea— el Word igual
    queda (las cartas no se pierden)."""
    if not (encargo.reanudar and _es_docx(plan.archivo)):
        _armar_lote(plan.patentes, plan.numero, plan.primera_carta, encargo.slots, encargo.config,
                    encargo.ruta_plantilla, encargo.max_causas, plan.archivo)
    if not encargo.con_pdf:
        return None
    try:
        encargo.conversor_pdf.convertir(plan.archivo)
    except Exception as exc:  # noqa: BLE001 — el PDF es un extra: nada de él debe botar el lote
        encargo.conversor_pdf.descartar(plan.archivo)     # tampoco sirve uno de una pasada anterior
        return f"{type(exc).__name__}: {exc}"
    return None


def _borrar(ruta):
    try:
        os.unlink(ruta)
    except OSError:
        pass


def _es_docx(ruta):
    """El archivo existe y es un Word que abre (no uno a medio escribir)."""
    import zipfile

    try:
        with zipfile.ZipFile(ruta) as zf:
            return "word/document.xml" in zf.namelist() and zf.testzip() is None
    except (OSError, zipfile.BadZipFile):
        return False


def crear_carpeta_envio(prefijo="Envio"):
    """Crea una carpeta nueva para este envío (Envio_1, Envio_2, ...) sin
    pisar carpetas de corridas anteriores."""
    n = 1
    while os.path.exists(f"{prefijo}_{n}"):
        n += 1
    carpeta = f"{prefijo}_{n}"
    os.makedirs(carpeta, exist_ok=True)
    return carpeta


@dataclass(frozen=True)
class _PlanDeLote:
    """Qué lleva un lote y cómo se llama su archivo. El N° de Carta de cada
    patente queda fijado acá, antes de armar nada: no depende de que otro
    lote falle ni del orden en que terminen."""

    numero: int
    patentes: list
    primera_carta: int
    archivo: str

    @property
    def ultima_carta(self):
        return self.primera_carta + len(self.patentes) - 1


def _planificar_lotes(lotes, carpeta, base_lote):
    planes = []
    primera_carta = 1
    for numero, patentes in enumerate(lotes, 1):
        archivo = os.path.join(carpeta, f"{base_lote}_Cartas_Certificadas_Lote_{numero}.docx")
        planes.append(_PlanDeLote(numero, patentes, primera_carta, archivo))
        primera_carta += len(patentes)
    return planes


def _borrar_temporales(planes, encargo):
    """Un lote cortado a mitad de guardar deja su archivo temporal (nunca
    uno a medias con el nombre definitivo) y, si estaba convirtiendo, lo
    que el conversor tuviera a medias: se borra."""
    for plan in planes:
        _borrar(f"{plan.archivo}.tmp")
        if encargo.con_pdf:
            encargo.conversor_pdf.limpiar(plan.archivo)


def generar_cartas_certificadas(grupos_filtrados, base_lote, slots, limite_x, config, carpeta_salida=None,
                                al_terminar_lote=None, ejecutor=None, reanudar=False, conversor_pdf=None):
    """Genera las cartas de citación en lotes correlativos .docx, todas
    dentro de una carpeta para este envío, junto con el Excel de
    seguimiento (una fila por carta: Lote / N° de Carta / datos del
    denunciado / N° de Parte / Rol).

    Cada PATENTE recibe un N° de Carta correlativo, único en TODO el
    envío (no se reinicia por lote): si el lote 1 tiene 100 patentes, sus
    cartas son la 1 a la 100; el lote 2 sigue en la 101.

    `config["tipo_carta"]` elige el tipo de carta (CITACION por defecto,
    CITACION_SENTENCIA o SENTENCIA). La plantilla sale de
    resolver_plantilla(): la propia del Juzgado (config["plantillas_word"],
    un dict tipo -> ruta) o, si no subió, la del repo para su número de
    juzgado; si no hay ninguna, PlantillaNoDisponible. En SENTENCIA,
    config["fecha_audiencia"] es la fecha de la sentencia que se escribe
    en la carta (los `slots` de agenda no se usan).

    `carpeta_salida`, si se indica, se usa tal cual (se crea si no
    existe) en vez de la carpeta autoincremental Envio_N — útil cuando
    quien llama (la vista web) ya decidió dónde dejar los archivos de
    esta corrida.

    Devuelve un dict:
        {
          "carpeta": ruta de la carpeta con el envío, o None si no se
                      generó nada,
          "archivos": [ruta de cada ..._Lote_N.docx generado],
          "seguimiento": ruta del Excel de seguimiento, o None — solo con
                         las cartas que de verdad salieron,
          "errores": [mensaje de error por cada lote que falló],
          "patentes_fallidas": [patentes de los lotes que fallaron],
          "archivos_pdf": [ruta del PDF de cada lote, si se pidió PDF],
          "lotes_sin_pdf": [número de cada lote cuyo PDF no se pudo
                            generar; su Word sí está en "archivos"],
        }

    El detalle técnico de un lote que falla va al log del servidor, no a
    "errores" (que se muestra a quien generó las cartas).

    `conversor_pdf`, si se pasa (un motor.pdf.ConversorLibreOffice u otro
    con sus mismas operaciones), pide además el PDF de cada lote. Si la
    conversión de un lote falla —o el proceso muere mientras convierte—,
    ese lote queda sin PDF pero con su Word.

    `al_terminar_lote(n)`, si se pasa, se llama después de cada lote (haya
    salido o no) con la cantidad de lotes ya terminados: así quien genera en
    segundo plano puede mostrar el avance. Si lanza una excepción, la
    generación se detiene ahí (los lotes en curso se cortan) y la excepción
    sigue hacia quien llamó.

    `ejecutor` decide cómo se arman los lotes (motor.ejecucion_lotes): en
    serie en este proceso (por defecto) o en procesos hijos, varios a la
    vez, para generar miles de cartas sin que la memoria crezca. El N° de
    Carta y el Excel de seguimiento no dependen del orden en que terminen.

    Con `reanudar`, los lotes cuyos archivos ya están completos en la
    carpeta (de una pasada anterior que se interrumpió) no se vuelven a
    armar.
    """
    resultado = {"carpeta": None, "archivos": [], "seguimiento": None, "errores": [], "patentes_fallidas": [],
                 "archivos_pdf": [], "lotes_sin_pdf": []}

    if not grupos_filtrados:
        resultado["errores"].append(f"Sin datos — no se generaron cartas certificadas para {base_lote}.")
        return resultado

    tipo_carta = config.get("tipo_carta", TIPO_CITACION)
    ruta_plantilla = resolver_plantilla(config, tipo_carta)

    patentes = list(grupos_filtrados.items())
    limite_efectivo = limite_x if limite_x and limite_x > 0 else len(patentes)
    lotes = [patentes[i:i + limite_efectivo] for i in range(0, len(patentes), limite_efectivo)]
    max_causas = config.get("max_causas_por_pagina", MAX_CAUSAS_POR_PAGINA_DEFECTO)

    if carpeta_salida:
        os.makedirs(carpeta_salida, exist_ok=True)
        carpeta = carpeta_salida
    else:
        carpeta = crear_carpeta_envio(f"{base_lote}_Envio")
    resultado["carpeta"] = carpeta

    encargo = _Encargo(slots, config, ruta_plantilla, max_causas, reanudar, conversor_pdf)
    planes = _planificar_lotes(lotes, carpeta, base_lote)
    listos = {p.numero for p in planes if reanudar and encargo.lote_listo(p)}
    if not reanudar:
        # Fuera lo de una generación anterior en la misma carpeta, ANTES de
        # lanzar nada: así, pase lo que pase con un lote, un archivo completo
        # con su nombre solo puede ser el de esta generación.
        for plan in planes:
            for ruta in encargo.archivos_de(plan):
                _borrar(ruta)
    tareas = [Tarea(p.numero, _producir_lote, (p, encargo)) for p in planes if p.numero not in listos]
    errores_por_lote = {}
    sin_pdf = set()
    terminados = len(listos)
    resultados = (ejecutor or EjecutorEnSerie()).ejecutar(tareas)
    try:
        for hecho in resultados:
            plan = planes[hecho.clave - 1]
            if hecho.error is not None and encargo.con_pdf and _es_docx(plan.archivo):
                # El Word alcanzó a quedar completo: lo que se cortó fue la
                # conversión (p. ej. el sistema cerró el proceso por memoria).
                logger.error("El lote %s de %s quedó sin PDF: %s", plan.numero, base_lote, hecho.error)
                encargo.conversor_pdf.descartar(plan.archivo)
                sin_pdf.add(plan.numero)
            elif hecho.error is not None:
                logger.error("Falló el lote %s de %s: %s", plan.numero, base_lote,
                             getattr(hecho.error, "detalle", ""), exc_info=hecho.error)
                errores_por_lote[plan.numero] = (
                    f"El lote {plan.numero} (cartas {plan.primera_carta} a {plan.ultima_carta}) no se pudo "
                    "generar y no se incluyó. Sus cupos de agenda se devolvieron; el detalle quedó en "
                    "el registro del servidor."
                )
            elif hecho.valor:
                logger.error("El lote %s de %s quedó sin PDF: %s", plan.numero, base_lote, hecho.valor)
                sin_pdf.add(plan.numero)
            terminados += 1
            if al_terminar_lote:
                al_terminar_lote(terminados)
    finally:
        # Si se abandona a medio camino (detención, cancelación), corta los
        # lotes que estaban armándose; lo que dejaron a medio escribir sobra.
        resultados.close()
        _borrar_temporales(planes, encargo)

    # El resultado se arma en orden de lote, no en el que terminaron.
    seguimiento = []
    for plan in planes:
        if plan.numero in errores_por_lote:
            resultado["errores"].append(errores_por_lote[plan.numero])
            resultado["patentes_fallidas"].extend(pat for pat, _ in plan.patentes)
            # Lo que haya alcanzado a escribir no se entrega: no debe quedar.
            for ruta in encargo.archivos_de(plan):
                _borrar(ruta)
            continue
        seguimiento.extend(_seguimiento_de_lote(plan.patentes, plan.numero, plan.primera_carta, tipo_carta))
        resultado["archivos"].append(plan.archivo)
        if encargo.con_pdf:
            if plan.numero in sin_pdf:
                resultado["lotes_sin_pdf"].append(plan.numero)
            else:
                resultado["archivos_pdf"].append(encargo.conversor_pdf.ruta_de(plan.archivo))

    if seguimiento:
        ruta_seguimiento = os.path.join(carpeta, f"{base_lote}_seguimiento_cartas.xlsx")
        df_a_xlsx(pd.DataFrame(seguimiento), ruta_seguimiento)
        resultado["seguimiento"] = ruta_seguimiento

    return resultado
