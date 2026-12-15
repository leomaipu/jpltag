"""La SECRET_KEY: en producción nunca se acepta la clave de desarrollo."""

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from config.clave_secreta import CLAVE_DE_DESARROLLO, resolver_clave_secreta

PROPIA = "una-clave-propia-larga-y-aleatoria"


class ResolverClaveSecretaTests(SimpleTestCase):
    def test_usa_la_clave_definida(self):
        for debug, en_pruebas in [(False, False), (True, False), (False, True)]:
            with self.subTest(debug=debug, en_pruebas=en_pruebas):
                self.assertEqual(
                    resolver_clave_secreta(PROPIA, debug=debug, en_pruebas=en_pruebas), PROPIA
                )

    def test_sin_clave_en_produccion_no_arranca(self):
        with self.assertRaises(ImproperlyConfigured):
            resolver_clave_secreta("", debug=False, en_pruebas=False)

    def test_clave_de_desarrollo_en_produccion_no_arranca(self):
        with self.assertRaises(ImproperlyConfigured):
            resolver_clave_secreta(CLAVE_DE_DESARROLLO, debug=False, en_pruebas=False)

    def test_sin_clave_con_debug_o_en_pruebas_usa_la_de_desarrollo(self):
        for debug, en_pruebas in [(True, False), (False, True)]:
            with self.subTest(debug=debug, en_pruebas=en_pruebas):
                self.assertEqual(
                    resolver_clave_secreta("", debug=debug, en_pruebas=en_pruebas),
                    CLAVE_DE_DESARROLLO,
                )

    def test_el_mensaje_no_muestra_la_clave(self):
        with self.assertRaises(ImproperlyConfigured) as error:
            resolver_clave_secreta(CLAVE_DE_DESARROLLO, debug=False, en_pruebas=False)
        self.assertNotIn(CLAVE_DE_DESARROLLO, str(error.exception))
