"""
De dónde sale la audiencia, elegido en cada generación (dic-2026):
«Fechas del Juzgado» (por folios del ROL o por cantidad de cartas, con hora
opcional) o «Agenda» (toma cupos). Y la pantalla de «Generar cartas» que lo
muestra.
"""

import html
import io
import re
import shutil
import tempfile
from datetime import date, time, timedelta
from unittest import mock

from django.test import TestCase, override_settings
from docx import Document

from motor.plantilla import texto_de
from nucleo.models import BloqueHorario, Rol
from procesos.models import ArchivoGenerado, GeneracionCartas

from .fixtures import construir_nomina_xlsx, crear_juzgado, crear_usuario, fila_nomina, ingresar
from .test_diseno import problemas_de_csp

_TMP = tempfile.mkdtemp(prefix="jpltag-pruebas-origen-")


def _futura(dias=60):
    return (date.today() + timedelta(days=dias)).strftime("%d/%m/%Y")


@override_settings(SALIDAS_ROOT=_TMP)
class OrigenAudienciaTest(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(_TMP, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.j1 = crear_juzgado(slug="jpl1")
        crear_usuario("sec1", rol=Rol.SECRETARIO, juzgado=self.j1)
        ingresar(self.client, "sec1")
        self.bloque = BloqueHorario.objects.create(
            juzgado=self.j1, fecha=date.today() + timedelta(days=5), hora=time(10, 15), cupos_totales=3,
        )

    def _datos(self, n=2, tipo="CITACION", **extra):
        filas = [fila_nomina(pat=f"PAT{i:03d}", nro_parte=str(5000 + i), rol=f"2026-Y-{5000 + i}") for i in range(n)]
        datos = {"nomina": construir_nomina_xlsx(filas), "tipo_carta": tipo, "nombre_firmante": "Secretaria X",
                 "cargo_firma": "SECRETARIA", "n_cartas_paquete": 50, "reg": "R-1"}
        datos.update(extra)
        return datos

    def _subir(self, n=2, tipo="CITACION", **extra):
        return self.client.post("/subir/", self._datos(n, tipo, **extra), follow=True)

    def _texto(self, corrida=None):
        corrida = corrida or GeneracionCartas.objects.latest("pk")
        archivo = corrida.archivos.get(tipo=ArchivoGenerado.Tipo.CARTAS)
        return texto_de(Document(io.BytesIO(b"".join(self.client.get(f"/descargar/{archivo.pk}/").streaming_content))))

    # ── hora opcional ────────────────────────────────────────────────────

    def test_folios_con_hora_la_imprimen(self):
        a, b = _futura(60), _futura(61)
        resp = self._subir(fechas_audiencia=f"5000-5000 {a} 09:30\n5001-5001 {b}", reparto="FOLIOS")
        texto = self._texto()
        self.assertIn(f"el día {a}, a las 09:30 hrs.,", texto)
        self.assertIn(f"el día {b}, bajo apercibimiento", texto)
        self.assertContains(resp, "Fechas de audiencia indicadas al generar")
        self.assertNotContains(resp, "(sin hora)")
        self.bloque.refresh_from_db()
        self.assertEqual(self.bloque.cupos_usados, 0)

    def test_folios_con_rol_numero_solo_del_1er_jpl(self):
        # La nómina del 1er JPL trae el ROL como número solo («7086573»):
        # ese número es el folio y la carta toma la fecha y hora de su bloque.
        a, b = _futura(60), _futura(61)
        filas = [fila_nomina(pat="AAAA11", nro_parte="1", rol="7086573"),
                 fila_nomina(pat="BBBB22", nro_parte="2", rol=7086596),   # celda numérica
                 fila_nomina(pat="CCCC33", nro_parte="3", rol="7086600")]
        datos = self._datos(fechas_audiencia=f"7086573-7086590 {a} 09:30\n7086591-7086596 {b}", reparto="FOLIOS")
        datos["nomina"] = construir_nomina_xlsx(filas)
        resp = self.client.post("/subir/", datos, follow=True)
        texto = self._texto()
        self.assertIn(f"el día {a}, a las 09:30 hrs.,", texto)
        self.assertIn(f"el día {b}, bajo apercibimiento", texto)
        # La tercera no cae en ningún bloque: se avisa, como siempre.
        avisos = GeneracionCartas.objects.latest("pk").avisos
        self.assertEqual(avisos.get("audiencia_sin_bloque"), 1)
        self.assertEqual(avisos.get("audiencia_causas_fuera_de_bloques"), 1)
        self.assertContains(resp, "1 patente sin ninguna causa dentro de los bloques de folios")

    def test_sin_hora_la_carta_queda_igual_que_antes(self):
        a = _futura(60)
        resp = self._subir(fechas_audiencia=a)
        texto = self._texto()
        self.assertEqual(texto.count(f"prestar declaración indagatoria el día {a}, bajo apercibimiento"), 2)
        self.assertNotIn("hrs.,", texto)
        self.assertContains(resp, "Fechas de audiencia indicadas al generar (sin hora)")

    def test_cantidad_con_hora(self):
        a = _futura(60)
        resp = self._subir(n=3, fechas_audiencia=f"{a} 09:00\n{a} 11:30", cartas_por_fecha=2, reparto="CANTIDAD")
        texto = self._texto()
        self.assertEqual(texto.count(f"el día {a}, a las 09:00 hrs."), 2)
        self.assertEqual(texto.count(f"el día {a}, a las 11:30 hrs."), 1)
        self.assertContains(resp, f"{a} 09:00 (2 cartas); {a} 11:30 (1 carta)")

    def test_mismo_dia_con_y_sin_hora_gana_la_que_trae_hora(self):
        a = _futura(60)
        filas = [fila_nomina(pat="AAAA11", nro_parte="1", rol="2026-Y-100"),
                 fila_nomina(pat="AAAA11", nro_parte="2", rol="2026-Y-200")]
        datos = self._datos(fechas_audiencia=f"100-150 {a}\n151-250 {a} 08:45")
        datos["nomina"] = construir_nomina_xlsx(filas)
        self.client.post("/subir/", datos, follow=True)
        self.assertIn(f"el día {a}, a las 08:45 hrs.", self._texto())

    def test_hora_invalida_se_explica_por_linea(self):
        resp = self._subir(fechas_audiencia=f"5000-5001 {_futura()} 25:00")
        self.assertContains(resp, "Línea 1: «25:00» no es una hora válida")
        self.assertFalse(GeneracionCartas.objects.exists())

    def test_hoy_con_hora_ya_pasada_se_rechaza_en_hora_de_chile(self):
        hoy = date.today()
        ahora = mock.Mock()
        ahora.date.return_value = hoy
        ahora.time.return_value = time(15, 0)
        with mock.patch("procesos.forms.ahora_local", return_value=ahora):
            resp = self._subir(fechas_audiencia=f"{hoy:%d/%m/%Y} 14:00")
            self.assertContains(resp, "hoy a las 14:00 ya pasó")
            resp = self._subir(fechas_audiencia=f"{hoy:%d/%m/%Y} 16:00")
        self.assertEqual(GeneracionCartas.objects.count(), 1)

    # ── reparto explícito ────────────────────────────────────────────────

    def test_por_cantidad_exige_cartas_por_fecha(self):
        resp = self._subir(fechas_audiencia=_futura(), reparto="CANTIDAD")
        self.assertContains(resp, "Indica cuántas cartas van a cada fecha")
        self.assertFalse(GeneracionCartas.objects.exists())

    def test_por_folios_ignora_cartas_por_fecha_escondido(self):
        a = _futura()
        self._subir(fechas_audiencia=a, reparto="FOLIOS", cartas_por_fecha=1)
        corrida = GeneracionCartas.objects.get()
        self.assertNotIn("audiencia_por_tandas", corrida.avisos)
        self.assertEqual(self._texto().count(f"el día {a},"), 2)

    # ── agenda ───────────────────────────────────────────────────────────

    def test_agenda_toma_cupos_con_su_hora_e_ignora_lo_escrito(self):
        resp = self._subir(origen_audiencia="AGENDA", fechas_audiencia="cualquier cosa", reparto="CANTIDAD")
        corrida = GeneracionCartas.objects.get()
        self.assertEqual(corrida.estado, GeneracionCartas.Estado.OK)
        self.bloque.refresh_from_db()
        self.assertEqual(self.bloque.cupos_usados, 2)
        self.assertEqual(self._texto().count(f"el día {self.bloque.fecha:%d/%m/%Y}, a las 10:15 hrs."), 2)
        self.assertContains(resp, "Agenda del Juzgado")
        self.assertNotContains(resp, "Patentes sin cupo de agenda")  # con agenda, siempre 0

    def test_agenda_sin_cupos_no_genera(self):
        self.bloque.delete()
        resp = self._subir(origen_audiencia="AGENDA")
        self.assertContains(resp, "La agenda de este juzgado no tiene cupos libres")
        self.assertFalse(GeneracionCartas.objects.exists())

    def test_agenda_que_no_alcanza_en_citacion_no_genera(self):
        resp = self._subir(n=4, origen_audiencia="AGENDA")
        self.assertContains(resp, "Faltan 1 cupo en la agenda: hay 3 libres para 4 cartas")
        self.assertFalse(GeneracionCartas.objects.exists())
        self.bloque.refresh_from_db()
        self.assertEqual(self.bloque.cupos_usados, 0)

    def test_citacion_y_sentencia_con_agenda_insuficiente_no_genera(self):
        resp = self._subir(n=4, tipo="CITACION_SENTENCIA", origen_audiencia="AGENDA")
        self.assertContains(resp, "Faltan 1 cupo en la agenda")
        self.assertFalse(GeneracionCartas.objects.exists())

    def test_la_sentencia_ignora_el_origen(self):
        self._subir(tipo="SENTENCIA", origen_audiencia="AGENDA", fecha_audiencia=date.today().isoformat())
        corrida = GeneracionCartas.objects.get()
        self.assertNotIn("origen_audiencia", corrida.avisos)
        self.bloque.refresh_from_db()
        self.assertEqual(self.bloque.cupos_usados, 0)

    def test_valor_desconocido_de_origen_se_rechaza(self):
        resp = self._subir(origen_audiencia="OTRA", fechas_audiencia=_futura())
        self.assertContains(resp, "Elige «Fechas del Juzgado» o «Agenda»")
        self.assertFalse(GeneracionCartas.objects.exists())

    def test_un_error_en_un_campo_escondido_no_bloquea(self):
        for extra in ({"origen_audiencia": "AGENDA", "reparto": "CANTIDAD", "cartas_por_fecha": "0"},
                      {"reparto": "FOLIOS", "cartas_por_fecha": "abc", "fechas_audiencia": _futura()},
                      {"tipo": "SENTENCIA", "fecha_audiencia": date.today().isoformat(), "reparto": "x",
                       "cartas_por_fecha": "0"}):
            GeneracionCartas.objects.all().delete()
            with self.subTest(extra=extra):
                datos = dict(extra)
                tipo = datos.pop("tipo", "CITACION")
                self._subir(tipo=tipo, **datos)
                self.assertTrue(GeneracionCartas.objects.exists())
        resp = self._subir(reparto="CANTIDAD", cartas_por_fecha="0", fechas_audiencia=_futura())
        self.assertContains(resp, "Escribe 1 o un número mayor")

    def test_agenda_vacia_en_el_primer_envio_es_un_error_comun(self):
        self.bloque.delete()
        resp = self._subir(origen_audiencia="AGENDA")
        self.assertContains(resp, "La agenda de este juzgado no tiene cupos libres")
        self.assertContains(resp, 'name="origen_audiencia" value="FECHAS"')
        self.assertFalse(GeneracionCartas.objects.exists())

    def test_agenda_vacia_con_la_nomina_guardada_deja_cambiar_a_fechas(self):
        a = _futura()
        self._subir(n=2, fechas_audiencia=a)
        pregunta = self._subir(n=3, fechas_audiencia=a)
        self.assertContains(pregunta, "ya recibieron carta")
        token = pregunta.context["form"]["nomina_guardada"].value()
        self.bloque.delete()
        datos = self._datos(origen_audiencia="AGENDA", nomina_guardada=token, repetidas="omitir")
        del datos["nomina"]
        resp = self.client.post("/subir/", datos, follow=True)
        self.assertContains(resp, "La agenda de este juzgado no tiene cupos libres")
        # el formulario completo, con la nómina guardada y el selector a mano
        self.assertContains(resp, "quedó guardada")
        self.assertContains(resp, 'name="nomina_guardada"')
        self.assertContains(resp, 'name="repetidas" value="omitir"')
        self.assertRegex(resp.content.decode(), r'value="AGENDA"[^>]*checked')
        datos.update(nomina_guardada=resp.context["form"]["nomina_guardada"].value(),
                     origen_audiencia="FECHAS", fechas_audiencia=a)
        self.client.post("/subir/", datos, follow=True)
        self.assertEqual(GeneracionCartas.objects.latest("pk").patentes, ["PAT002"])

    def test_la_respuesta_de_repetidas_no_sirve_para_otro_tipo_de_carta(self):
        a = _futura()
        self._subir(n=2, fechas_audiencia=a)
        self._subir(n=2, tipo="SENTENCIA", fecha_audiencia=date.today().isoformat())
        pregunta = self._subir(n=3, fechas_audiencia=a)
        token = pregunta.context["form"]["nomina_guardada"].value()
        self.bloque.delete()
        datos = self._datos(origen_audiencia="AGENDA", nomina_guardada=token, repetidas="incluir")
        del datos["nomina"]
        rechazo = self.client.post("/subir/", datos, follow=True)
        self.assertContains(rechazo, 'name="repetidas_para" value="CITACION"')
        # En la pantalla del rechazo cambia a Sentencia: se vuelve a preguntar.
        datos.update(nomina_guardada=rechazo.context["form"]["nomina_guardada"].value(), repetidas_para="CITACION",
                     tipo_carta="SENTENCIA", fecha_audiencia=date.today().isoformat())
        resp = self.client.post("/subir/", datos, follow=True)
        self.assertContains(resp, "ya recibieron carta")
        self.assertEqual(GeneracionCartas.objects.filter(tipo_carta="SENTENCIA").count(), 1)

    def test_la_ultima_eleccion_ignora_las_corridas_fallidas(self):
        self._subir(n=2, fechas_audiencia=f"{_futura(60)}\n{_futura(61)}", cartas_por_fecha=200, reparto="CANTIDAD")
        GeneracionCartas.objects.create(juzgado=self.j1, usuario=GeneracionCartas.objects.get().usuario,
                                        nombre_archivo_nomina="x.xlsx", carpeta_salida="jpl1/fallida",
                                        tipo_carta="CITACION", estado=GeneracionCartas.Estado.FALLIDO, avisos={})
        self.assertRegex(self.client.get("/subir/").content.decode(), r'value="CANTIDAD"[^>]*checked')

    # ── repetidas: la segunda vuelta conserva lo elegido ─────────────────

    def test_la_pregunta_de_repetidas_conserva_origen_y_reparto(self):
        self._subir(n=2, origen_audiencia="AGENDA")
        resp = self._subir(n=3, origen_audiencia="AGENDA")
        self.assertContains(resp, "ya recibieron carta")
        campos = dict(re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', resp.content.decode()))
        self.assertEqual(campos["origen_audiencia"], "AGENDA")
        self.assertEqual(campos["reparto"], "FOLIOS")
        datos = {k: html.unescape(v) for k, v in campos.items()}
        datos["repetidas"] = "omitir"
        self.client.post("/subir/", datos, follow=True)
        nueva = GeneracionCartas.objects.latest("pk")
        self.assertEqual(nueva.patentes, ["PAT002"])
        self.assertEqual(nueva.avisos["origen_audiencia"], "AGENDA")
        self.bloque.refresh_from_db()
        self.assertEqual(self.bloque.cupos_usados, 3)

    # ── la pantalla ──────────────────────────────────────────────────────

    def test_la_pantalla_parte_con_lo_que_uso_el_juzgado_la_ultima_vez(self):
        self._subir(n=2, fechas_audiencia=f"{_futura(60)}\n{_futura(61)}", cartas_por_fecha=200, reparto="CANTIDAD")
        pagina = self.client.get("/subir/").content.decode()
        self.assertRegex(pagina, r'value="FECHAS"[^>]*checked')
        self.assertRegex(pagina, r'value="CANTIDAD"[^>]*checked')
        self.assertRegex(pagina, r'name="cartas_por_fecha" value="200"')
        GeneracionCartas.objects.all().delete()   # si no, pregunta por las repetidas
        self._subir(n=2, origen_audiencia="AGENDA")
        self.assertRegex(self.client.get("/subir/").content.decode(), r'value="AGENDA"[^>]*checked')

    def test_la_pantalla_muestra_los_cupos_y_no_rompe_la_csp(self):
        pagina = self.client.get("/subir/").content.decode()
        self.assertIn("3 cupos libres", pagina)
        self.assertIn("10:15 hrs", pagina)
        self.assertIn('data-cupos="3"', pagina)
        self.assertIn("data-repaso", pagina)
        self.assertEqual(problemas_de_csp(pagina), [])
        self.bloque.delete()
        self.assertIn("La agenda no tiene cupos libres", self.client.get("/subir/").content.decode())

    def test_lo_escrito_vuelve_escapado(self):
        resp = self._subir(fechas_audiencia='<script>alert(1)</script>"')
        pagina = resp.content.decode()
        self.assertNotIn("<script>alert(1)", pagina)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", pagina)
