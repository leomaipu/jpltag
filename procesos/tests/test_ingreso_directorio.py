"""
Ingreso con la cuenta de red (librería ingreso-directorio) dentro de jpltag: el directorio decide
QUIÉN entra; el PerfilUsuario (rol + juzgado) sigue decidiendo QUÉ puede hacer. El AD es un doble
en memoria; la librería tiene sus propias pruebas contra un AD real.
"""

import tempfile
import uuid

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from ingreso_directorio.django import backend as modulo_backend
from ingreso_directorio.dominio import CuentaDirectorio, FormaUsuario, ResultadoClave
from nucleo.models import PerfilUsuario, Rol

from .fixtures import CONTRASENA_PRUEBA, crear_juzgado, crear_usuario

CLAVE_AD = "Clave-De-Red-2026!"
AXES = "axes.backends.AxesStandaloneBackend"
DIRECTORIO = "ingreso_directorio.django.backend.DirectorioBackend"
LOCAL = "ingreso_directorio.django.backend.CuentaLocalBackend"


class DirectorioFalso:
    def __init__(self, *nombres):
        self.cuentas = {
            n: CuentaDirectorio(
                dn=f"CN={n},DC=maipu,DC=cl", usuario=n, guid=str(uuid.uuid5(uuid.NAMESPACE_DNS, n)), nombre="Ana"
            )
            for n in nombres
        }
        self.binds = 0

    def buscar(self, usuario):
        nombre = usuario.valor if usuario.forma is FormaUsuario.CUENTA else usuario.valor.split("@")[0]
        return self.cuentas.get(nombre)

    def verificar_clave(self, cuenta, clave):
        self.binds += 1
        return ResultadoClave.CORRECTA if clave == CLAVE_AD else ResultadoClave.INCORRECTA


class IngresoDirectorioTest(TestCase):
    def setUp(self):
        self.ca = tempfile.NamedTemporaryFile(suffix=".pem")  # noqa: SIM115 — se cierra en tearDown
        self.ad = DirectorioFalso("ana.perez")
        directorio = {
            **settings.INGRESO_DIRECTORIO,
            "HABILITADO": True,
            "SERVIDORES": ("ldaps://maipudc.maipu.cl",),
            "CA_ARCHIVO": self.ca.name,
            "USUARIO_SERVICIO": "svc_ldap_jpltag@maipu.cl",
            "PASSWORD_SERVICIO": "x",
            "BASE_BUSQUEDA": "DC=maipu,DC=cl",
            "GRUPO_DN": "CN=jpltag,DC=maipu,DC=cl",
        }
        ajustes = override_settings(INGRESO_DIRECTORIO=directorio, AUTHENTICATION_BACKENDS=[AXES, DIRECTORIO, LOCAL])
        ajustes.enable()
        self.addCleanup(ajustes.disable)
        original = modulo_backend.construir_directorio
        modulo_backend.construir_directorio = lambda config: self.ad
        self.addCleanup(setattr, modulo_backend, "construir_directorio", original)

    def tearDown(self):
        self.ca.close()

    def ingresar(self, usuario, clave):
        return self.client.post("/ingresar/", {"username": usuario, "password": clave}, follow=True)

    def test_primer_ingreso_sin_perfil_entra_pero_no_ve_nada(self):
        resp = self.ingresar("ana.perez@maipu.cl", CLAVE_AD)
        self.assertTrue(resp.wsgi_request.user.is_authenticated)
        self.assertEqual(resp.status_code, 403)
        self.assertContains(resp, "todavía no tiene un perfil asignado", status_code=403)
        self.assertTrue(hasattr(get_user_model().objects.get(username="ana.perez"), "vinculo_directorio"))

    def test_con_perfil_asignado_entra_al_panel(self):
        self.ingresar("ana.perez", CLAVE_AD)
        usuario = get_user_model().objects.get(username="ana.perez")
        PerfilUsuario.objects.create(usuario=usuario, juzgado=crear_juzgado(), rol=Rol.OPERADOR)
        self.client.logout()
        resp = self.ingresar("MAIPU\\Ana.Perez", CLAVE_AD)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.wsgi_request.user.is_authenticated)

    def test_clave_erronea_no_entra(self):
        resp = self.ingresar("ana.perez", "otra")
        self.assertFalse(resp.wsgi_request.user.is_authenticated)

    def test_una_cuenta_local_homonima_entra_con_su_clave_sin_tocar_el_ad(self):
        # operador1 existe también en el AD: igual es local (sin vínculo) y su clave no va al AD.
        self.ad.cuentas["operador1"] = self.ad.cuentas["ana.perez"].__class__(
            dn="CN=operador1,DC=maipu,DC=cl", usuario="operador1", guid=str(uuid.uuid4())
        )
        crear_usuario("operador1", juzgado=crear_juzgado())
        resp = self.ingresar("operador1", CONTRASENA_PRUEBA)
        self.assertTrue(resp.wsgi_request.user.is_authenticated)
        self.assertEqual(self.ad.binds, 0)

    def test_el_formulario_indica_la_cuenta_de_red(self):
        self.assertContains(self.client.get("/ingresar/"), "clave de red municipal")


class SinDirectorioTest(TestCase):
    def test_apagado_por_defecto_el_login_queda_como_siempre(self):
        self.assertFalse(settings.INGRESO_DIRECTORIO["HABILITADO"])
        self.assertEqual(
            settings.AUTHENTICATION_BACKENDS, [AXES, "django.contrib.auth.backends.ModelBackend"]
        )
        self.assertNotContains(self.client.get("/ingresar/"), "clave de red municipal")
