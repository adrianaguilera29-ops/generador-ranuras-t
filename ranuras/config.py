"""Configuración general: límites de la placa, espesores y valores iniciales del formulario (todo ajustable)."""


# ============================================================
# CONFIGURACIÓN GENERAL  (todo lo de esta celda es AJUSTABLE)
# ============================================================
import math   # funciones matemáticas (se usan en varias celdas)
import re     # expresiones regulares (las usa el intérprete de la macro)

# --- Anchos de ranura A (mm) que ofrece el aplicativo: del menor de ISO 299 hasta A_MAX.
#     Súbelo o bájalo para permitir ranuras más grandes o más pequeñas
#     (solo aparecen los A para los que existe una fresa T compatible en la biblioteca).
A_MAX = 28

# --- Límites de la placa (mm). NO vienen de la norma: son valores de partida editables.
LIMITES_PLACA = {
    "L_min": 100.0, "L_max": 500.0,   # longitud de la placa en X
    "W_min": 100.0, "W_max": 400.0,   # ancho de la placa en Y
}

# --- Espesores de placa (mm) de la lista desplegable. Agrega o quita valores aquí.
ESPESORES_ESTANDAR = [20, 25, 30, 40, 50, 60, 80, 100]

# --- Valores iniciales del formulario. Cámbialos sin tocar el resto del código.
#     (Los números de herramienta T/H ya no están aquí: salen de la biblioteca, sección 3.)
DEFECTOS = dict(
    # Placa
    L=300.0, W=200.0, T=30,            # longitud X, ancho Y, espesor (mm)
    margen=10.0,                       # material mínimo entre la última ranura y el borde (mm)
    piso_min=5.0,                      # material mínimo bajo el fondo de la ranura (mm)
    # Ranura
    A=12, H=22.0, N=3,                 # ancho A (ISO 299), profundidad H (mm), número de ranuras
    # Condiciones de corte (las RPM y avances se calculan según el material, la herramienta y la máquina)
    material="Acero bajo carbono 1018/1020",   # debe existir en MATERIALES (sección 3.5)
    rpm_maq=6000,                      # RPM máximas del husillo de la máquina (¡pon el valor de tu máquina!)
    ap=2.0,                            # Op1: profundidad de cada pasada en Z (mm)
    Fz1=100.0, Fz3=100.0,              # avances de penetración (mm/min); se hacen en el aire, fuera de la placa
    # Patrones de corte
    pat1="zigzag", pat2="zigzag", pat3="zigzag",   # "zigzag" (alterna el sentido) o "uni" (siempre el mismo sentido)
    sentido="concordancia",            # sentido en las pasadas que cortan una sola pared: "concordancia" u "oposicion"
    orden1="ranura",                   # Op1: "ranura" (cada ranura completa) o "nivel" (nivel por nivel en todas)
    # Salida
    nombre_archivo="MacroRanurasT.txt",
    proyecto="ProyectoRanuras",        # nombre del archivo de proyecto (.json)
    # Montaje y sujeción (simulación y colisiones)
    voladizo_extra=10.0,               # voladizo sugerido = H + este valor (mm desde la punta hasta el portaherramientas)
    usar_mordazas=True,                # revisar colisiones con las mordazas del tornillo de banco
    mordaza_ancho=30.0,                # espesor de cada mordaza en Y (mm)
    mordaza_sobresale=12.0,            # cuánto sobresale la placa por encima de las mordazas (mm)
)
