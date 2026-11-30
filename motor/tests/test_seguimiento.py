"""
Excel de seguimiento: UNA fila por carta (patente y RUT), con los datos del
denunciado (nombre, apellidos, dirección, comuna) y los N° de Parte y Roles
de todas sus causas juntos. Datos SINTÉTICOS.
"""

import tempfile
import unittest

import pandas as pd

from motor.agrupacion import construir_grupos
from motor.plantilla import _lista, _seguimiento_de_lote, generar_cartas_certificadas
from motor.tests.test_nomina_ajustar_jpltag import _config, _fila, _nomina

COLUMNAS_SEGUIMIENTO = [
    "Lote", "N° de Carta", "Tipo de carta", "Patente", "RUT", "Nombre del denunciado",
    "APELLIDO 1", "APELLIDO 2", "DOMICILIO INFRACTOR", "Comuna", "Reg N°",
    "N° de Parte", "Rol",
]


def _seguimiento(grupos, d, **extra):
    res = generar_cartas_certificadas(grupos, "jpl1_seg", {}, 0, _config("CITACION_SENTENCIA", **extra),
                                      carpeta_salida=d)
    assert res["errores"] == [], res["errores"]
    return pd.read_excel(res["seguimiento"], dtype=str, keep_default_na=False)


class SeguimientoTest(unittest.TestCase):
    def test_una_fila_por_carta_con_los_datos_del_denunciado_y_los_roles_juntos(self):
        filas = ([_fila(i) for i in range(3)]
                 + [_fila(10 + i, patente="YYYY88", rut=88888888, dv="8", nombre="PEDRO",
                          paterno="UNO", materno="") for i in range(2)])
        g, _, _ = construir_grupos(_nomina(filas), [], 1)
        with tempfile.TemporaryDirectory() as d:
            seg = _seguimiento(g, d)
        self.assertEqual(list(seg.columns), COLUMNAS_SEGUIMIENTO)
        self.assertEqual(len(seg), 2)
        primera, segunda = seg.to_dict("records")
        self.assertEqual(primera["N° de Carta"], "1")
        self.assertEqual(primera["Patente"], "ZZZZ99")
        self.assertEqual(primera["RUT"], "99999999-9")
        self.assertEqual(primera["Nombre del denunciado"], "MARIA JOSE")
        self.assertEqual(primera["APELLIDO 1"], "PRUEBA")
        self.assertEqual(primera["APELLIDO 2"], "SINTETICA")
        self.assertEqual(primera["DOMICILIO INFRACTOR"], "CALLE INVENTADA 123")
        self.assertEqual(primera["Comuna"], "MAIPÚ")
        self.assertEqual(primera["Rol"], "7000000, 7000001, 7000002")
        self.assertEqual(primera["N° de Parte"], "1700000-MVN, 1700001-MVN, 1700002-MVN")
        self.assertEqual(segunda["N° de Carta"], "2")
        self.assertEqual(segunda["Nombre del denunciado"], "PEDRO")
        self.assertEqual(segunda["APELLIDO 2"], "")      # vacío, no «—» ni «nan»
        self.assertEqual(segunda["Rol"], "7000010, 7000011")

    def test_patente_con_dos_rut_son_dos_filas_cada_una_con_sus_roles(self):
        filas = [_fila(0), _fila(1, rut=11111111, dv="1", nombre="OTRA"), _fila(2)]
        g, _, _ = construir_grupos(_nomina(filas), [], 1)
        with tempfile.TemporaryDirectory() as d:
            seg = _seguimiento(g, d)
        self.assertEqual(len(seg), 2)
        por_rut = {r["RUT"]: r for r in seg.to_dict("records")}
        self.assertEqual(por_rut["99999999-9"]["Rol"], "7000000, 7000002")
        self.assertEqual(por_rut["11111111-1"]["Rol"], "7000001")
        self.assertEqual(por_rut["11111111-1"]["Nombre del denunciado"], "OTRA")
        self.assertEqual(set(seg["Patente"]), {"ZZZZ99"})

    def test_patente_en_varias_partes_es_una_sola_fila(self):
        g, _, _ = construir_grupos(_nomina([_fila(i) for i in range(17)]), [], 1)
        with tempfile.TemporaryDirectory() as d:
            seg = _seguimiento(g, d)
        self.assertEqual(len(seg), 1)
        self.assertEqual(len(seg.iloc[0]["Rol"].split(", ")), 17)

    def test_parte_y_rol_de_cada_causa_quedan_en_la_misma_posicion(self):
        info = {"placa": "AAAA11", "rut": "—", "nombre": "—", "domicilio": "—", "comuna": "—",
                "reg_raw": "R-1",
                "causas": [{"nroParte": "—", "rol_raw": "A/1"}, {"nroParte": "P2", "rol_raw": ""},
                           {"nroParte": "P3", "rol_raw": "A/1"}]}
        (fila,) = _seguimiento_de_lote([("AAAA11", info)], 1, 5, "CITACION")
        self.assertEqual(fila["N° de Carta"], 5)
        self.assertEqual(fila["N° de Parte"], "—, P2, P3")
        self.assertEqual(fila["Rol"], "A/1, PENDIENTE, A/1")
        for col in ("RUT", "APELLIDO 1", "APELLIDO 2", "DOMICILIO INFRACTOR", "Comuna",
                    "Nombre del denunciado"):
            self.assertEqual(fila[col], "")

    def test_trabajo_encolado_antes_del_cambio_lleva_el_nombre_completo(self):
        info = {"placa": "AAAA11", "rut": "1-9", "nombre": "ANA PEREZ SOTO", "domicilio": "C 1",
                "comuna": "MAIPU", "reg_raw": "R-1", "causas": [{"nroParte": "1", "rol_raw": "X"}]}
        (fila,) = _seguimiento_de_lote([("AAAA11", info)], 1, 1, "CITACION")
        self.assertEqual(fila["Nombre del denunciado"], "ANA PEREZ SOTO")
        self.assertEqual(fila["APELLIDO 1"], "")

    def test_rol_vacio_en_la_nomina_sale_pendiente(self):
        filas = [_fila(0), dict(_fila(1), ROL="")]
        g, _, _ = construir_grupos(_nomina(filas), [], 1)
        with tempfile.TemporaryDirectory() as d:
            seg = _seguimiento(g, d)
        self.assertEqual(seg.iloc[0]["Rol"], "7000000, PENDIENTE")
        self.assertEqual(seg.iloc[0]["N° de Parte"], "1700000-MVN, 1700001-MVN")

    def test_primera_fila_sin_rut_toma_la_persona_de_la_que_si_lo_trae(self):
        for otro_rut in (False, True):
            with self.subTest(patente_con_dos_rut=otro_rut):
                filas = [dict(_fila(0, nombre="SINRUT"), RUT="", DV=""), _fila(1)]
                if otro_rut:
                    filas.append(_fila(2, rut=11111111, dv="1", nombre="OTRA"))
                g, _, _ = construir_grupos(_nomina(filas), [], 1)
                with tempfile.TemporaryDirectory() as d:
                    seg = _seguimiento(g, d)
                fila = seg.set_index("RUT").loc["99999999-9"]
                self.assertEqual(fila["Nombre del denunciado"], "MARIA JOSE")
                self.assertEqual(fila["Rol"], "7000000, 7000001")
                self.assertNotIn("SINRUT", set(seg["Nombre del denunciado"]))

    def test_celda_muy_larga_se_corta_entre_valores_y_avisa(self):
        valores = [f"ROL-{i:08d}" for i in range(3000)]
        texto = _lista(valores)
        self.assertLessEqual(len(texto), 32_767)
        cortados = texto.rsplit(" … (y ", 1)
        self.assertEqual(len(cortados), 2)
        quedan = cortados[0].split(", ")
        self.assertEqual(quedan, valores[:len(quedan)])
        self.assertEqual(cortados[1], f"{3000 - len(quedan)} más)")


if __name__ == "__main__":
    unittest.main()
