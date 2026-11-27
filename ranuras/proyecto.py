"""Guardar y cargar proyectos (archivo .json con todos los parámetros del formulario).

Este módulo no depende de la ventana: solo lee y escribe el archivo y revisa su estructura.
La ventana (gui/app.py) pasa el diccionario a los controles y avisa de lo que falte o no sea válido.
"""
import json

VERSION_PROYECTO = 1     # súbela si cambias el formato del archivo


def guardar_json(ruta, datos):
    """Escribe el proyecto en `ruta` (UTF-8, legible)."""
    datos = dict(datos); datos["version"] = VERSION_PROYECTO
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(datos, f, indent=2, ensure_ascii=False)


def cargar_json(ruta):
    """Lee un proyecto. Devuelve (datos, avisos). Lanza ValueError si el archivo no es un proyecto válido."""
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        raise ValueError("El archivo no es un JSON válido.")
    if not isinstance(d, dict) or "version" not in d:
        raise ValueError("El archivo no parece un proyecto de este programa.")
    avisos = []
    if d["version"] > VERSION_PROYECTO:
        avisos.append(f"El proyecto es de una versión más nueva ({d['version']}); algunos datos pueden ignorarse.")
    return d, avisos
