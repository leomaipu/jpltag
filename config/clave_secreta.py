"""La SECRET_KEY de Django, sin caer nunca en una clave conocida en producción.

Django firma con ella las sesiones, los tokens CSRF y los enlaces firmados
(django.core.signing). Si producción arrancara con la clave de desarrollo,
que está publicada en este repositorio, cualquiera podría falsificarlos. Por
eso la clave de desarrollo solo se acepta con DEBUG o al correr las pruebas;
en cualquier otro caso, la aplicación no arranca.
"""

from django.core.exceptions import ImproperlyConfigured

CLAVE_DE_DESARROLLO = "clave-insegura-solo-para-desarrollo-local"


def resolver_clave_secreta(valor: str, *, debug: bool, en_pruebas: bool) -> str:
    """Devuelve la clave a usar o detiene el arranque si falta en producción."""
    if valor and valor != CLAVE_DE_DESARROLLO:
        return valor
    if debug or en_pruebas:
        return CLAVE_DE_DESARROLLO
    raise ImproperlyConfigured(
        "Falta DJANGO_SECRET_KEY (o trae la clave de desarrollo) y DJANGO_DEBUG "
        "está apagado. Define una clave larga y aleatoria; ver DESPLIEGUE.md."
    )
