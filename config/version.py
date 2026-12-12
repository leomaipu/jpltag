"""
Versión de jpltag, con versionado semántico (MAYOR.MENOR.PARCHE). Se muestra al pie de cada página
(procesos.contexto.ajustes) y nombra el tarball que se publica (DESPLIEGUE.md).

No se edita a mano: la sube release-please (.github/workflows/version.yml) según los mensajes de
commit que entran a main (feat: sube MENOR, fix: sube PARCHE). Ver CONTRIBUTING.md.
"""

VERSION = "1.0.0"  # x-release-please-version
