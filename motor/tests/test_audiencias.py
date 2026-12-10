"""Fechas de audiencia por bloque de folios."""
import unittest
from datetime import date, time

from motor.audiencias import (bloques_a_json, bloques_de_json, cita_de_rol, correlativo_rol,
                              parsear_fechas_audiencia, parsear_fechas_por_tanda)


def fecha_de_rol(bloques, rol):
    cita = cita_de_rol(bloques, rol)
    return cita[0] if cita else None

HOY = date(2026, 11, 2)


class AudienciasTest(unittest.TestCase):
    def test_folio_de_los_rol_conocidos(self):
        self.assertEqual(correlativo_rol("2026-Y-127795"), 127795)
        self.assertEqual(correlativo_rol("13Y95046/26"), 95046)
        self.assertEqual(correlativo_rol("2026-Y11-259698"), 259698)
        self.assertEqual(correlativo_rol("2026-Z-877175"), 877175)
        self.assertEqual(correlativo_rol("7086573"), 7086573)       # 1er JPL: el número solo
        self.assertEqual(correlativo_rol(" 7086573 "), 7086573)
        self.assertEqual(correlativo_rol("7086573\u200b"), 7086573)  # pegado desde Word
        self.assertIsNone(correlativo_rol("9" * 5000))                # no es un ROL
        self.assertIsNone(correlativo_rol("７０８６５７３"))            # solo dígitos ASCII
        self.assertIsNone(correlativo_rol("13-Y-95046-2026"))   # no se adivina
        self.assertIsNone(correlativo_rol("95046-2026"))
        self.assertEqual(correlativo_rol("PENDIENTE"), None)
        self.assertEqual(correlativo_rol(""), None)
        self.assertEqual(correlativo_rol(None), None)

    def test_bloques_con_rol_numero_solo(self):
        b = parsear_fechas_audiencia("7086573-7086590 14/12/2026 09:30\n7086591-7086596 15/12/2026", hoy=HOY)
        self.assertEqual(cita_de_rol(b, "7086573"), (date(2026, 12, 14), "09:30"))
        self.assertEqual(cita_de_rol(b, "7086596"), (date(2026, 12, 15), ""))
        self.assertIsNone(cita_de_rol(b, "7086597"))

    def test_una_fecha_para_todo(self):
        b = parsear_fechas_audiencia("14/12/2026", hoy=HOY)
        self.assertEqual(b, [(None, None, date(2026, 12, 14), "")])
        self.assertEqual(fecha_de_rol(b, "2026-Y-1"), date(2026, 12, 14))
        self.assertEqual(fecha_de_rol(b, "PENDIENTE"), date(2026, 12, 14))

    def test_bloques_con_extremos_incluidos(self):
        b = parsear_fechas_audiencia("100-200 14/12/2026\n201 a 300: 15/12/2026\n\n", hoy=HOY)
        self.assertEqual(fecha_de_rol(b, "2026-Y-100"), date(2026, 12, 14))
        self.assertEqual(fecha_de_rol(b, "2026-Y-200"), date(2026, 12, 14))
        self.assertEqual(fecha_de_rol(b, "2026-Y-201"), date(2026, 12, 15))
        self.assertEqual(fecha_de_rol(b, "2026-Y-300"), date(2026, 12, 15))
        self.assertIsNone(fecha_de_rol(b, "2026-Y-301"))
        self.assertIsNone(fecha_de_rol(b, "PENDIENTE"))

    def test_hoy_es_valido_ayer_no(self):
        parsear_fechas_audiencia("02/11/2026", hoy=HOY)
        with self.assertRaises(ValueError):
            parsear_fechas_audiencia("01/11/2026", hoy=HOY)

    def test_errores_claros(self):
        for texto, frag in (
            ("", "al menos una fecha"), ("   \n", "al menos una fecha"),
            ("mañana", "no se entiende"), ("31/02/2027", "no es una fecha válida"),
            ("300-100 14/12/2026", "mayor que el final"),
            ("100-200 14/12/2026\n200-300 15/12/2026", "se solapan"),
            ("14/12/2026\n100-200 15/12/2026", "no ambos"),
            ("14/12/2026\n15/12/2026", "no ambos"),
            ("14/12/2062", "más de un año"),
        ):
            with self.subTest(texto=texto), self.assertRaises(ValueError) as cm:
                parsear_fechas_audiencia(texto, hoy=HOY)
            self.assertIn(frag, str(cm.exception))

    def test_ida_y_vuelta_json(self):
        b = parsear_fechas_audiencia("100-200 14/12/2026 09:30\n201-300 15/12/2026", hoy=HOY)
        self.assertEqual(bloques_de_json(bloques_a_json(b)), b)

    def test_json_anterior_sin_hora(self):
        self.assertEqual(bloques_de_json([[100, 200, "2026-12-14"]]), [(100, 200, date(2026, 12, 14), "")])


class HoraOpcionalTest(unittest.TestCase):
    def test_formatos_de_hora(self):
        for texto, hora in (
            ("100-200 14/12/2026 09:30", "09:30"), ("100-200 14/12/2026 9:30", "09:30"),
            ("100-200 14/12/2026 9.30", "09:30"), ("100-200 14/12/2026 09:30 hrs", "09:30"),
            ("100-200 14/12/2026 09:30hrs.", "09:30"), ("100 a 200: 14/12/2026 a las 15:05", "15:05"),
            ("100-200 14/12/2026, 08:00", "08:00"), ("100-200 14/12/2026", ""),
            ("14/12/2026 10:00", "10:00"),
        ):
            with self.subTest(texto=texto):
                self.assertEqual(parsear_fechas_audiencia(texto, hoy=HOY)[0][3], hora)

    def test_cita_de_rol_trae_la_hora(self):
        b = parsear_fechas_audiencia("100-200 14/12/2026 09:30\n201-300 15/12/2026", hoy=HOY)
        self.assertEqual(cita_de_rol(b, "2026-Y-150"), (date(2026, 12, 14), "09:30"))
        self.assertEqual(cita_de_rol(b, "2026-Y-250"), (date(2026, 12, 15), ""))

    def test_horas_invalidas(self):
        for texto in ("100-200 14/12/2026 24:00", "100-200 14/12/2026 09:60", "14/12/2026 99:99"):
            with self.subTest(texto=texto), self.assertRaises(ValueError) as cm:
                parsear_fechas_audiencia(texto, hoy=HOY)
            self.assertIn("no es una hora válida", str(cm.exception))

    def test_basura_despues_de_la_fecha_no_se_acepta(self):
        for texto in ("100-200 14/12/2026 mañana", "100-200 14/12/2026 09:30 10:30", "14/12/2026 0930"):
            with self.subTest(texto=texto), self.assertRaises(ValueError):
                parsear_fechas_audiencia(texto, hoy=HOY)

    def test_hoy_con_hora_ya_pasada(self):
        with self.assertRaises(ValueError) as cm:
            parsear_fechas_audiencia("02/11/2026 09:00", hoy=HOY, ahora=time(10, 0))
        self.assertIn("ya pasó", str(cm.exception))
        self.assertEqual(parsear_fechas_audiencia("02/11/2026 11:00", hoy=HOY, ahora=time(10, 0))[0][3], "11:00")
        self.assertEqual(parsear_fechas_audiencia("02/11/2026", hoy=HOY, ahora=time(23, 0))[0][3], "")

    def test_coma_antes_de_la_hora_y_numero_de_linea_real(self):
        self.assertEqual(parsear_fechas_por_tanda("14/12/2026, 9:30", hoy=HOY), [(date(2026, 12, 14), "09:30")])
        self.assertEqual(parsear_fechas_por_tanda("14/12/2026 9:30, 15/12/2026, 10:00", hoy=HOY),
                         [(date(2026, 12, 14), "09:30"), (date(2026, 12, 15), "10:00")])
        with self.assertRaises(ValueError) as cm:
            parsear_fechas_por_tanda("14/12/2026\n15/12/2026, 16/12/2026\nmal", hoy=HOY)
        self.assertIn("Línea 3", str(cm.exception))

    def test_solo_digitos_ascii_y_espacio_antes_de_la_hora(self):
        for texto in ("14/12/2026 ٩:٣٠", "100-200 14/12/202609:30", "14/12/2026 09:30hrs extra"):
            with self.subTest(texto=texto), self.assertRaises(ValueError):
                parsear_fechas_audiencia(texto, hoy=HOY)
        with self.assertRaises(ValueError):
            parsear_fechas_por_tanda("14/12/2026 ٩:٣٠", hoy=HOY)

    def test_tandas_repetidas_aunque_se_escriban_distinto(self):
        with self.assertRaises(ValueError) as cm:
            parsear_fechas_por_tanda("1/12/2026\n01/12/2026", hoy=HOY)
        self.assertIn("repetida", str(cm.exception))

    def test_espacios_duros_e_invisibles_de_word_o_pdf(self):
        self.assertEqual(parsear_fechas_audiencia("127795-129000\u00a014/12/2026\u200909:30\u200b", hoy=HOY)[0],
                         (127795, 129000, date(2026, 12, 14), "09:30"))
        self.assertEqual(parsear_fechas_por_tanda("\ufeff14/12/2026\u00a009:30", hoy=HOY), [(date(2026, 12, 14), "09:30")])

    def test_tandas_con_hora(self):
        self.assertEqual(
            parsear_fechas_por_tanda("14/12/2026 09:00\n14/12/2026 11:30, 15/12/2026", hoy=HOY),
            [(date(2026, 12, 14), "09:00"), (date(2026, 12, 14), "11:30"), (date(2026, 12, 15), "")],
        )
        with self.assertRaises(ValueError) as cm:
            parsear_fechas_por_tanda("14/12/2026 09:00\n14/12/2026 9:00", hoy=HOY)
        self.assertIn("repetida", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
