"""La versión vive en un solo número que release-please sube; si se desalinea o no se ve, falla."""

import json
from pathlib import Path

from django.test import TestCase

from config.version import VERSION
from procesos.tests.fixtures import crear_juzgado, crear_usuario

RAIZ = Path(__file__).resolve().parents[2]


class VersionTest(TestCase):
    def test_coincide_con_el_manifiesto_y_version_txt(self):
        manifiesto = json.loads((RAIZ / ".release-please-manifest.json").read_text())["."]
        self.assertEqual(VERSION, manifiesto)
        self.assertEqual(VERSION, (RAIZ / "version.txt").read_text().strip())

    def test_release_please_sube_config_version(self):
        config = json.loads((RAIZ / "release-please-config.json").read_text())
        self.assertIn({"type": "generic", "path": "config/version.py"}, config["packages"]["."]["extra-files"])
        self.assertIn("# x-release-please-version", (RAIZ / "config/version.py").read_text())

    def test_se_ve_al_pie_de_la_pagina(self):
        usuario = crear_usuario("operador1", juzgado=crear_juzgado())
        self.client.force_login(usuario)
        respuesta = self.client.get("/", follow=True)
        self.assertContains(respuesta, f"jpltag v{VERSION}")

    def test_se_ve_en_la_pantalla_de_ingreso(self):
        # login.html reemplaza el bloque «cuerpo» de base.html, que trae el pie: la versión va aparte.
        respuesta = self.client.get("/ingresar/")
        self.assertContains(respuesta, f"jpltag v{VERSION}", count=1)

    def test_las_paginas_de_error_heredan_el_pie(self):
        respuesta = self.client.get("/no-existe/")
        self.assertContains(respuesta, f"jpltag v{VERSION}", status_code=404)
