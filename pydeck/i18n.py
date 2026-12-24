"""User-facing strings.

English is the source language: every string in the code is the English text,
wrapped in tr(). Other languages are plain lookup tables keyed by that text. A
missing entry falls back to English, so a half-finished table never breaks the
UI — and tests/test_i18n.py fails if a tr() string has no translation.

The language is the one chosen in the settings, else PYDECK_LANG, else the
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
    "File": "Archivo",
    "Quit PyDeck": "Salir de PyDeck",
    "{running} of {total} running": "{running} de {total} corriendo",
    "{count} with a web server": "{count} con servidor web",
    "· 1 active": "· 1 activo",
    "· {count} active": "· {count} activos",
    "Choose one or more Python scripts": "Elegí uno o más scripts de Python",
    "Added: {names}": "Agregado: {names}",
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
    "Settings": "Ajustes",
    "Later": "Más tarde",
    "Settings…": "Ajustes…",
    "Check for updates…": "Buscar actualizaciones…",
    "Update to {version}…": "Actualizar a la {version}…",
    # Startup
    "PyDeck was updated to {version}": "PyDeck se actualizó a la {version}",
    "The update could not be installed, so this is still the previous version. "
    "You can download the new one from GitHub.":
        "No se pudo instalar la actualización, así que esta sigue siendo la versión anterior. "
        "Podés bajar la nueva desde GitHub.",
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
    # Settings
    "General": "General",
    "Open PyDeck when I log in": "Abrir PyDeck al iniciar sesión",
    "Without showing the window": "Sin mostrar la ventana",
    "Show the icon in the menu bar": "Mostrar el icono en la barra de menú",
    "Show the icon in the system tray": "Mostrar el icono en la bandeja del sistema",
    "Show the icon in the Dock": "Mostrar el icono en el Dock",
    "Appearance": "Apariencia",
    "Same as the system": "Igual que el sistema",
    "Light": "Claro",
    "Dark": "Oscuro",
    "Restart PyDeck to change the language": "Reiniciar PyDeck para cambiar el idioma",
    "Scripts": "Scripts",
    "When I quit": "Al salir",
    "Ask what to do with running scripts": "Preguntar qué hacer con los scripts que corren",
    "Leave my scripts running": "Dejar mis scripts corriendo",
    "Stop my scripts": "Detener mis scripts",
    "After the computer restarts, start the scripts that were running":
        "Después de reiniciar la computadora, arrancar los scripts que estaban corriendo",
    "Notify me when a script fails": "Avisarme cuando falla un script",
    "For new scripts with no venv of their own": "Para scripts nuevos que no tienen un venv propio",
    "Default Python": "Python por defecto",
    "Logs": "Logs",
    "Show folder": "Ver carpeta",
    "Delete {count} logs of scripts no longer in the list": "Borrar {count} logs de scripts que ya no están en la lista",
    "The system did not allow it: {error}": "El sistema no lo permitió: {error}",
    "Close": "Cerrar",
    # Updates
    "Updates": "Actualizaciones",
    "Look for new versions once a day": "Buscar versiones nuevas una vez por día",
    "You have version {version}.": "Tenés la versión {version}.",
    "You have the latest version, {version}. Checked on {when}.":
        "Tenés la última versión, la {version}. Se buscó el {when}.",
    "Check now": "Buscar ahora",
    "See the update…": "Ver la actualización…",
    "Asking GitHub…": "Consultando a GitHub…",
    "Could not check: {error}": "No se pudo buscar: {error}",
    "Update PyDeck": "Actualizar PyDeck",
    "PyDeck {version} is available": "Está disponible PyDeck {version}",
    "You have {version}. Your scripts keep running while it updates.":
        "Tenés la {version}. Tus scripts siguen corriendo mientras se actualiza.",
    "This version has no notes.": "Esta versión no tiene notas.",
    "See on GitHub": "Ver en GitHub",
    "Install and restart": "Instalar y reiniciar",
    "Downloading…": "Bajando…",
    "Checking the download…": "Comprobando la descarga…",
    "It could not be updated: {error}": "No se pudo actualizar: {error}",
    "This version has no download for your system yet.":
        "Esta versión todavía no tiene descarga para tu sistema.",
    "GitHub gave an answer PyDeck does not understand.": "GitHub dio una respuesta que PyDeck no entiende.",
    "The download is damaged: it does not match what GitHub published.":
        "La descarga está dañada: no coincide con lo que publicó GitHub.",
    "PyDeck is running from source: update it with git.":
        "PyDeck está corriendo desde el código fuente: actualizalo con git.",
    "Move PyDeck to the Applications folder first: macOS is running it from a temporary copy.":
        "Primero mové PyDeck a la carpeta Aplicaciones: macOS lo está corriendo desde una copia temporal.",
    "PyDeck cannot write to the folder it is in.": "PyDeck no puede escribir en la carpeta donde está.",
    # Backup and sync
    "Backup": "Backup",
    "Backup file": "Archivo de backup",
    "Your list of scripts, how each one runs, and these settings. Not the scripts themselves, nor their logs.":
        "Tu lista de scripts, cómo corre cada uno y estos ajustes. No incluye los scripts en sí, ni sus logs.",
    "Save a backup…": "Guardar un backup…",
    "Restore a backup…": "Restaurar un backup…",
    "Restore a backup": "Restaurar un backup",
    "Same list on several computers": "La misma lista en varias computadoras",
    "Pick the same folder on each one, in Dropbox or anything else that syncs. What you add, change or "
    "remove on one reaches the others. The scripts have to be on each computer, in the same place "
    "inside Dropbox or your home folder. Each one keeps its own Python, environment variables and "
    "automatic start.":
        "Elegí la misma carpeta en cada una, en Dropbox o lo que uses para sincronizar. Lo que agregues, cambies "
        "o quites en una llega a las demás. Los scripts tienen que estar en cada computadora, en el mismo lugar "
        "dentro de Dropbox o de tu carpeta personal. Cada una conserva su Python, sus variables de entorno y su "
        "arranque automático.",
    "Stop syncing": "Dejar de sincronizar",
    "Folder to sync through": "Carpeta para sincronizar",
    "Change the folder…": "Cambiar la carpeta…",
    "Choose a folder…": "Elegir una carpeta…",
    "Not syncing.": "Sin sincronizar.",
    "{path}: {error}": "{path}: {error}",
    "Syncing through {path}. Up to date at {when}.": "Sincronizando por {path}. Al día a las {when}.",
    "The folder is not there right now.": "La carpeta no está en este momento.",
    "The shared list cannot be read.": "La lista compartida no se puede leer.",
    "The list was updated from another computer": "La lista se actualizó desde otra computadora",
    "Some scripts have environment variables, which may hold passwords or keys. "
    "Put them in the backup? Anyone who can open the file will be able to read them.":
        "Algunos scripts tienen variables de entorno, que pueden contener contraseñas o claves. "
        "¿Las incluyo en el backup? Cualquiera que pueda abrir el archivo va a poder leerlas.",
    "It could not be saved: {error}": "No se pudo guardar: {error}",
    "Saved in {path}": "Guardado en {path}",
    "Restored. Your list as it was is in {path}, in case you want it back.":
        "Restaurado. Tu lista como estaba quedó en {path}, por si la querés de vuelta.",
    "This file is not a PyDeck backup.": "Este archivo no es un backup de PyDeck.",
    "{count} scripts, saved on {when} on {computer}": "{count} scripts, guardados el {when} en {computer}",
    "not on this computer": "no está en esta computadora",
    "{count} of them are not on this computer. They come back anyway, and work once "
    "their files are there or you change their path in “Configure…”.":
        "{count} de ellos no están en esta computadora. Vuelven igual, y funcionan cuando estén sus archivos o "
        "les cambies la ruta en «Configurar…».",
    "Add them to my list, and update the ones I already have":
        "Agregarlos a mi lista y actualizar los que ya tengo",
    "Replace my list with them": "Reemplazar mi lista por ellos",
    "Restore the settings too": "Restaurar también los ajustes",
    "Restore": "Restaurar",
    # About
    "About PyDeck": "Acerca de PyDeck",
    "Version {version}": "Versión {version}",
    "Your Python scripts in one window, each with a play and a stop button.":
        "Tus scripts de Python en una ventana, cada uno con su botón de play y de stop.",
    "Made by {authors}": "Hecho por {authors}",
    "Project on GitHub": "Proyecto en GitHub",
    "What's new": "Novedades",
    "Report a problem": "Informar un problema",
    "MIT License. Qt is used under the LGPL.": "Licencia MIT. Qt se usa bajo la LGPL.",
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
