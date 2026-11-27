"""Condiciones de corte: límites de RPM y avance según material, herramienta y máquina."""
import math
from .datos import MATERIALES, OPERACIONES_CORTE

# ============================================================
# MATERIALES Y CONDICIONES DE CORTE
# ============================================================
# Los materiales (Vc y fz) y los factores por operación se leen de datos/materiales.csv y datos/operaciones.csv:
# edita esos archivos (con Excel o el Bloc de notas) para agregar o ajustar materiales; no hace falta tocar el código.
# Vc = velocidad de corte (m/min); fz = avance por diente como fracción del diámetro (mm de fz por mm de diámetro).
# AVISO: los valores incluidos son de REFERENCIA para metal duro recubierto en ranurado; contrástalos con el catálogo.

def limites_corte(mat, op, D, z, rpm_maq):
    """Límites de corte de la operación `op` con una fresa de diámetro D y z filos, para el material `mat`
    y una máquina con `rpm_maq` RPM máximas. Devuelve un diccionario con:
      rpm_lo / rpm_hi : RPM mínima y máxima permitidas (la máxima se recorta a la de la máquina)
      rpm_sug         : RPM sugerida (punto medio del rango de Vc, dentro de los límites)
      alcanza         : False si la máquina no llega a la velocidad mínima recomendada
      vc, fz          : rangos de Vc (m/min) y de fz (mm/diente)
      z               : número de filos"""
    m, o = MATERIALES[mat], OPERACIONES_CORTE[op]
    vc_min, vc_max = m["vc"][0] * o["fv"], m["vc"][1] * o["fv"]
    a_rpm = lambda vc: 1000.0 * vc / (math.pi * D)               # RPM = 1000·Vc / (π·D)
    rpm_min_ideal, rpm_max_calc = a_rpm(vc_min), a_rpm(vc_max)
    hi = min(rpm_max_calc, rpm_maq)
    lo = min(rpm_min_ideal, hi)
    sug = min(max(a_rpm((vc_min + vc_max) / 2), lo), hi)
    dref = min(D, o["dref_max"]) if o["dref_max"] else D
    fz = (m["fz"][0] * dref * o["ffz"], m["fz"][1] * dref * o["ffz"])
    lo_i, hi_i = int(math.ceil(lo)), int(math.floor(hi))
    return dict(rpm_lo=min(lo_i, hi_i), rpm_hi=hi_i, rpm_sug=min(max(int(round(sug)), min(lo_i, hi_i)), hi_i),
                alcanza=(rpm_maq >= rpm_min_ideal), vc=(vc_min, vc_max), fz=fz, z=z, rpm_min_ideal=rpm_min_ideal)

def limites_avance(lim, rpm):
    """Rango de avance (mm/min) para las RPM dadas: F = RPM · z · fz."""
    return rpm * lim["z"] * lim["fz"][0], rpm * lim["z"] * lim["fz"][1]

def avance_sugerido(lim, rpm):
    """Avance sugerido (mm/min): punto medio del rango de fz."""
    fmin, fmax = limites_avance(lim, rpm)
    return (fmin + fmax) / 2

def vc_de_rpm(D, rpm):
    """Velocidad de corte (m/min) con diámetro D (mm) y rpm."""
    return math.pi * D * rpm / 1000.0
