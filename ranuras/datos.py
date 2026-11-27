"""Lectura de las tablas de datos (archivos CSV de la carpeta «datos»).

Los CSV se pueden editar con Excel o con el Bloc de notas:
  - Acepta separador coma (,) o punto y coma (;)  -> Excel en español guarda con punto y coma.
  - Acepta decimales con punto (12.5) o con coma (12,5) cuando el separador es punto y coma.
  - Acepta codificación UTF-8 o ANSI (Windows-1252).
Después de editarlos, usa el botón «Recargar tablas» del programa (o reinicia el programa).
"""
import csv
import io
import os
import sys


class ErrorDatos(Exception):
    """Error en un archivo de datos (con el nombre del archivo y la línea)."""


def carpeta_datos():
    """Carpeta «datos»: junto al .exe (programa empaquetado) o junto al código fuente."""
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "datos")


def _leer_filas(nombre):
    """Devuelve las filas del CSV como diccionarios {columna: texto}."""
    ruta = os.path.join(carpeta_datos(), nombre)
    if not os.path.exists(ruta):
        raise ErrorDatos(f"No se encuentra el archivo de datos: {ruta}")
    crudo = open(ruta, "rb").read()
    try:
        texto = crudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = crudo.decode("cp1252")
    primera = texto.splitlines()[0] if texto.strip() else ""
    delim = ";" if primera.count(";") > primera.count(",") else ","
    lector = csv.DictReader(io.StringIO(texto), delimiter=delim)
    filas = []
    for i, fila in enumerate(lector, start=2):               # la línea 1 es el encabezado
        if None in fila:                                      # más datos que columnas en el encabezado
            raise ErrorDatos(f"{nombre}, línea {i}: tiene más columnas que el encabezado.")
        if not any((v or "").strip() for v in fila.values()):
            continue                                          # fila vacía
        filas.append((i, {(k or "").strip(): (v or "").strip() for k, v in fila.items()}, delim))
    return filas


def _num(texto, nombre, linea, columna, delim, entero=False, vacio_ok=False):
    """Convierte un texto a número (acepta coma decimal si el separador es «;»)."""
    t = texto.strip()
    if t == "" and vacio_ok:
        return None
    if delim == ";":
        t = t.replace(",", ".")
    try:
        v = float(t)
    except ValueError:
        raise ErrorDatos(f"{nombre}, línea {linea}: «{texto}» no es un número válido (columna {columna}).")
    return int(round(v)) if entero else v


def _col(fila, nombre, linea, archivo, columna):
    if columna not in fila:
        raise ErrorDatos(f"{archivo}: falta la columna «{columna}» en el encabezado.")
    return fila[columna]


# ------------------------------------------------------------------
# Tablas en memoria. Se modifican «en el sitio» al recargar, para que los
# módulos que ya las importaron vean los datos nuevos.
# ------------------------------------------------------------------
FRESAS_PUNTA = []       # (libref, D, FL, R, z, T)
FRESAS_T = []           # (libref, D, ND, FL, z, T)
FRESAS_CHAFLAN = []     # (libref, D, FL, C, B, R1, z, T)
MATERIALES = {}         # nombre -> dict(vc=(min, max), fz=(min, max))
OPERACIONES_CORTE = {}  # 1, 2, 3 -> dict(fv, ffz, dref_max)
PORTAHERRAMIENTAS = []  # (nombre, diametro, longitud)  -> se modela como un cilindro sobre la cara del voladizo
MAQUINA = {}            # recorrido_x/y/z, rapido_mm_min, cambio_herramienta_s, tarifa_hora


def recargar():
    """Lee de nuevo todos los CSV. Si algo falla, lanza ErrorDatos y deja las tablas anteriores intactas."""
    n = "herramientas_punta.csv"
    punta = []
    for lin, f, d in _leer_filas(n):
        g = lambda c: _col(f, n, lin, n, c)
        punta.append((g("libref"), _num(g("diametro"), n, lin, "diametro", d), _num(g("longitud_filo"), n, lin, "longitud_filo", d),
                      _num(g("radio_esquina"), n, lin, "radio_esquina", d), _num(g("filos"), n, lin, "filos", d, True),
                      _num(g("numero_T"), n, lin, "numero_T", d, True)))
    n = "herramientas_t.csv"
    tt = []
    for lin, f, d in _leer_filas(n):
        g = lambda c: _col(f, n, lin, n, c)
        tt.append((g("libref"), _num(g("diametro"), n, lin, "diametro", d), _num(g("diametro_cuello"), n, lin, "diametro_cuello", d),
                   _num(g("espesor"), n, lin, "espesor", d), _num(g("filos"), n, lin, "filos", d, True),
                   _num(g("numero_T"), n, lin, "numero_T", d, True)))
    n = "herramientas_chaflan.csv"
    ch = []
    for lin, f, d in _leer_filas(n):
        g = lambda c: _col(f, n, lin, n, c)
        ch.append((g("libref"), _num(g("diametro"), n, lin, "diametro", d), _num(g("longitud_filo"), n, lin, "longitud_filo", d),
                   _num(g("longitud_chaflan"), n, lin, "longitud_chaflan", d), _num(g("angulo"), n, lin, "angulo", d),
                   _num(g("radio_inferior"), n, lin, "radio_inferior", d), _num(g("filos"), n, lin, "filos", d, True),
                   _num(g("numero_T"), n, lin, "numero_T", d, True)))
    n = "materiales.csv"
    mat = {}
    for lin, f, d in _leer_filas(n):
        g = lambda c: _col(f, n, lin, n, c)
        mat[g("material")] = dict(vc=(_num(g("vc_min"), n, lin, "vc_min", d), _num(g("vc_max"), n, lin, "vc_max", d)),
                                  fz=(_num(g("fz_min"), n, lin, "fz_min", d), _num(g("fz_max"), n, lin, "fz_max", d)))
    n = "operaciones.csv"
    ops = {}
    for lin, f, d in _leer_filas(n):
        g = lambda c: _col(f, n, lin, n, c)
        ops[_num(g("operacion"), n, lin, "operacion", d, True)] = dict(
            fv=_num(g("fv"), n, lin, "fv", d), ffz=_num(g("ffz"), n, lin, "ffz", d),
            dref_max=_num(g("dref_max"), n, lin, "dref_max", d, vacio_ok=True))
    n = "portaherramientas.csv"
    ph = []
    for lin, f, d in _leer_filas(n):
        g = lambda c: _col(f, n, lin, n, c)
        ph.append((g("nombre"), _num(g("diametro"), n, lin, "diametro", d), _num(g("longitud"), n, lin, "longitud", d)))
    if not ph:
        raise ErrorDatos("portaherramientas.csv no tiene ningún portaherramientas.")
    n = "maquina.csv"
    maq = {}
    for lin, f, d in _leer_filas(n):
        g = lambda c: _col(f, n, lin, n, c)
        maq[g("parametro")] = _num(g("valor"), n, lin, "valor", d)
    for k in ("recorrido_x", "recorrido_y", "recorrido_z", "rapido_mm_min", "cambio_herramienta_s", "tarifa_hora"):
        if k not in maq:
            raise ErrorDatos(f"maquina.csv no define «{k}».")
    # --- validaciones básicas
    refs = [t[0] for t in punta + tt + ch]
    if len(set(refs)) != len(refs):
        raise ErrorDatos("Hay herramientas con el mismo libref repetido en los archivos de herramientas.")
    numeros = [t[-1] for t in punta + tt + ch]
    if len(set(numeros)) != len(numeros):
        raise ErrorDatos("Hay dos herramientas con el mismo numero_T: cada herramienta debe tener un número único.")
    if not mat:
        raise ErrorDatos("materiales.csv no tiene ningún material.")
    for op in (1, 2, 3):
        if op not in ops:
            raise ErrorDatos(f"operaciones.csv no define la operación {op}.")
    # --- todo bien: se actualizan las tablas en el sitio
    FRESAS_PUNTA[:] = punta
    FRESAS_T[:] = tt
    FRESAS_CHAFLAN[:] = ch
    MATERIALES.clear(); MATERIALES.update(mat)
    OPERACIONES_CORTE.clear(); OPERACIONES_CORTE.update(ops)
    PORTAHERRAMIENTAS[:] = ph
    MAQUINA.clear(); MAQUINA.update(maq)


recargar()      # carga inicial al importar el módulo
