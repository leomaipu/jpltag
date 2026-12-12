"""Datos de configuración que varias pantallas muestran."""

from config.version import VERSION


def ajustes(request):
    # Desde dic-2026 no hay interruptor global de la agenda: se elige en cada
    # generación (procesos.forms.SubirNominaForm.origen_audiencia).
    return {"version_jpltag": VERSION}
