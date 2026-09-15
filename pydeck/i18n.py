"""User-facing strings.

English is the source language: every string in the code is the English text,
wrapped in tr(). Other languages are plain lookup tables keyed by that text. A
missing entry falls back to English, so a half-finished table never breaks the
UI — and tests/test_i18n.py fails if a tr() string has no translation.

The language is the one chosen in the File menu, else PYDECK_LANG, else the
system's first preference.
"""
from __future__ import annotations

import os

from PySide6.QtCore import QLocale

from . import osutil

SPANISH: dict[str, str] = {
    # Main window
    "Add script": "Agregar script",
    "Add script…": "Agregar script…",
    "Stop all": "Detener todo",
    "No scripts yet.\n\nDrop .py files here\nor click “Add script”.":
        "Todavía no hay scripts.\n\nArrastrá archivos .py acá\no tocá «Agregar script».",
    "Ready": "Listo",
    "File": "Archivo",
    "Quit PyDeck": "Salir de PyDeck",
    "{running} of {total} running": "{running} de {total} corriendo",
    "{count} with a web server": "{count} con servidor web",
    "· 1 active": "· 1 activo",
    "· {count} active": "· {count} activos",
    "Choose one or more Python scripts": "Elegí uno o más scripts de Python",
    "Added: {names}": "Agregado: {names}",
    "Could not stop it; try “Force quit”": "No se pudo detener; probá «Forzar cierre»",
    "It is running": "Está corriendo",
    "“{name}” is running.\nStop it and remove it from the list?":
        "«{name}» está corriendo.\n¿Detenerlo y quitarlo de la lista?",
    "Reading the arguments of {name}…": "Leyendo los argumentos de {name}…",
    "Arguments saved: {args}": "Argumentos guardados: {args}",
    "(none)": "(ninguno)",
    "Restart": "Reiniciar",
    "Stop": "Detener",
    "Force quit": "Forzar cierre",
    "Force quit (SIGKILL)": "Forzar cierre (SIGKILL)",
    "Start": "Arrancar",
    "Arguments…": "Argumentos…",
    "Configure…": "Configurar…",
    "Show in Explorer": "Mostrar en el Explorador",
    "Show in Finder": "Mostrar en Finder",
    "Open in editor": "Abrir en el editor",
    "Copy path": "Copiar ruta",
    "Move up": "Subir",
    "Move down": "Bajar",
    "Remove from list": "Quitar de la lista",
    "“{name}” exited with code {code}": "«{name}» terminó con código {code}",
    "“{name}” needs arguments to start": "«{name}» necesita argumentos para arrancar",
    "Missing arguments": "Faltan argumentos",
    "“{name}” needs arguments to run.": "«{name}» necesita argumentos para poder correr.",
    "Fill them in now?": "¿Los completás ahora?",
    "Fill in arguments…": "Completar argumentos…",
    "Not now": "Ahora no",
    "the script": "el script",
    "Could not start": "No se pudo arrancar",
    "Show PyDeck": "Mostrar PyDeck",
    "No scripts": "Sin scripts",
    "PyDeck · {count} running": "PyDeck · {count} corriendo",
    "PyDeck is still in the menu bar": "PyDeck sigue en la barra de menú",
    "PyDeck is still in the system tray": "PyDeck sigue en la bandeja del sistema",
    "Your scripts are still running. Use that icon to get back to them.":
        "Los scripts siguen corriendo. Usá ese icono para verlos.",
    "There are {count} script(s) running.": "Hay {count} script(s) corriendo.",
    "You can leave them running: PyDeck picks them up again next time it opens.":
        "Podés dejarlos corriendo: PyDeck los vuelve a tomar al abrir de nuevo.",
    "Leave them running": "Dejarlos corriendo",
    "Stop all and quit": "Detener todo y salir",
    "Cancel": "Cancelar",
    "Language": "Idioma",
    "Automatic": "Automático",
    "PyDeck will switch language the next time it opens.":
        "PyDeck cambia de idioma la próxima vez que se abre.",
    "Your scripts keep running across the restart.": "Tus scripts siguen corriendo durante el reinicio.",
    "Restart now": "Reiniciar ahora",
    "Later": "Más tarde",
    # Startup
    "Re-adopted {count} process(es) from the previous session":
        "Se re-adoptaron {count} proceso(s) de la sesión anterior",
    "The system is not showing the tray icon; PyDeck works the same from its window.":
        "El sistema no está mostrando el icono de la bandeja; PyDeck funciona igual desde la ventana.",
    # Supervisor
    "The file does not exist:\n{path}": "No existe el archivo:\n{path}",
    "Python interpreter not found:\n{path}\n\n"
    "Choose one in “⋯ → Configure…”, or install Python if you don't have it yet.":
        "No se encontró el intérprete de Python:\n{path}\n\n"
        "Elegí uno en «⋯ → Configurar…», o instalá Python si todavía no lo tenés.",
    "Could not open the log: {error}": "No se pudo abrir el log: {error}",
    "Could not start: {error}": "No se pudo arrancar: {error}",
    # Script card
    "More options": "Más opciones",
    "The file no longer exists": "El archivo ya no existe",
    "stopping…": "deteniendo…",
    "adopted": "adoptado",
    "stopped": "detenido",
    "finished  ·  code 0": "terminó bien  ·  código 0",
    "stopped  ·  signal {signal}": "detenido  ·  señal {signal}",
    "failed  ·  code {code}": "falló  ·  código {code}",
    "Open {url}": "Abrir {url}",
    # Log pane
    "No script selected": "Ningún script seleccionado",
    "Pick a script from the list to see its output": "Elegí un script de la lista para ver su salida",
    "Auto-scroll": "Auto-scroll",
    "Clear": "Vaciar",
    "Show file": "Ver archivo",
    "(no output yet — start the script)": "(todavía no hay salida — arrancá el script)",
    "… (log trimmed)": "… (log recortado)",
    # Configure dialog
    "Configure · {name}": "Configurar · {name}",
    "Start automatically when PyDeck opens": "Arrancar automáticamente al abrir PyDeck",
    "The interpreter is picked up automatically when there is a venv next to the script.":
        "El intérprete se detecta solo si hay un venv junto al script.",
    "Name": "Nombre",
    "Script": "Script",
    "Interpreter": "Intérprete",
    "Arguments": "Argumentos",
    "Working folder": "Carpeta de trabajo",
    "Environment variables": "Variables de entorno",
    "Choose…": "Elegir…",
    "Save": "Guardar",
    "Detect the project's venv": "Detectar el venv del proyecto",
    "Choose the script": "Elegí el script",
    "Choose the Python interpreter": "Elegí el intérprete de Python",
    "No venv found near the script": "No se encontró ningún venv cerca del script",
    # Arguments dialog
    "Arguments · {name}": "Argumentos · {name}",
    "— not used —": "— sin usar —",
    "— choose one —": "— elegí una opción —",
    "Fill in the arguments the script asks for": "Completá los argumentos que pide el script",
    "Read from its --help. The ones marked * are required.":
        "Se leyeron del --help. Los marcados con * son obligatorios.",
    "Script arguments": "Argumentos del script",
    "Could not read an argparse --help, so this one is by hand: "
    "type them as you would in a terminal.":
        "No se pudo leer un --help de argparse, así que va a mano: "
        "escribilos como los pondrías en la terminal.",
    "turn this option on": "activar esta opción",
    "one or more values, separated by spaces": "uno o más valores separados por espacios",
    "Browse…": "Explorar…",
    "Choose a file…": "Elegir un archivo…",
    "Save as…": "Guardar como…",
    "Choose a folder…": "Elegir una carpeta…",
    "Type it in": "Escribir a mano",
    "Back to the form": "Volver al formulario",
    "Show --help": "Ver el --help",
    "Save and start": "Guardar y arrancar",
    "File for {name}": "Archivo para {name}",
    "Folder for {name}": "Carpeta para {name}",
    "Still missing: {names}": "Falta completar: {names}",
}

TABLES: dict[str, dict[str, str]] = {"es": SPANISH}

_current: dict[str, str] = {}
language = "en"


def _base(tag: str) -> str:
    """ "es-AR", "es_AR" and "es" all mean "es"."""
    return tag.replace("-", "_").split("_")[0].lower()


def system_language() -> str:
    """The system's first preferred language, as a two-letter code ("c" if unknown)."""
    for tag in [*osutil.system_languages(), QLocale.system().name()]:
        if tag and _base(tag) != "c":
            return _base(tag)
    return "c"


def set_language(code: str | None = None) -> str:
    """Pick the UI language: an explicit code, PYDECK_LANG, or the system's."""
    global _current, language
    wanted = _base(code or os.environ.get("PYDECK_LANG") or system_language())
    language = wanted if wanted in TABLES else "en"
    _current = TABLES.get(language, {})
    return language


def tr(text: str, **values: object) -> str:
    """Translate `text` into the current language, filling in {placeholders}."""
    translated = _current.get(text, text)
    return translated.format(**values) if values else translated
