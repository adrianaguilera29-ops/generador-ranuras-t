"""Reglas de compatibilidad: qué herramientas de la biblioteca (datos/*.csv) sirven para cada ranura."""
import math
from .config import A_MAX
from .norma import ISO299
from .datos import FRESAS_PUNTA, FRESAS_T, FRESAS_CHAFLAN

def punta_chaflan(ch):
    """Diámetro de la punta plana de la fresa de chaflán: D - 2*C*tan(B). (Con 45° y C=4,5 en D12 da 3 mm.)"""
    return round(ch[1] - 2 * ch[3] * math.tan(math.radians(ch[4])), 4)

# ============================================================
# REGLAS DE COMPATIBILIDAD: qué herramientas sirven para cada ranura
# ============================================================
# Cada función devuelve las herramientas compatibles YA ORDENADAS: la primera es la sugerida por defecto.
# Para cambiar la preferencia, modifica el criterio de orden (parámetro key= de sorted).

def t_compatibles(A):
    """Fresas T para la ranura A.
    Reglas: B = D debe estar dentro del rango de B de la norma; el cuello ND debe ser menor que A;
            C = máx(espesor FL, C mínimo de la norma) no debe superar el C máximo.
    Orden: primero las de mayor espesor (menos niveles de corte)."""
    Bmin, Bmax, Cmin, Cmax = ISO299[A][:4]
    res = []
    for (ref, D, ND, FL, z, num) in FRESAS_T:
        C = max(FL, Cmin)                                   # altura del ensanche que resulta con esta fresa
        if Bmin <= D <= Bmax and ND < A and C <= Cmax:
            res.append(dict(ref=ref, D=D, ND=ND, FL=FL, B=D, C=C, z=z, num=num))
    return sorted(res, key=lambda t: (-t["FL"], t["ref"]))

def punta_compatibles(A, H):
    """Fresas de punta para la ranura A con profundidad H.
    Reglas: A/2 <= D <= A (cabe en el cuello y, si D<A, se hacen 2 pasadas radiales) y longitud de filo FL >= H.
    Orden: sin radio de esquina, mayor diámetro, menor FL (más rígida)."""
    res = [dict(ref=r, D=D, FL=FL, R=R, z=z, num=num) for (r, D, FL, R, z, num) in FRESAS_PUNTA
           if A / 2 - 1e-9 <= D <= A + 1e-9 and FL >= H - 1e-9]
    return sorted(res, key=lambda t: (t["R"] > 0, -t["D"], t["FL"], t["ref"]))

def chaflan_compatibles(A, E):
    """Fresas de chaflán para la ranura A y el chaflán E.
    Reglas: ángulo de 45°, diámetro de punta <= A (debe entrar en el cuello) y altura de cono C >= E.
    Orden: primero las que lo hacen en 1 pasada (D >= A + 2E), luego las de menor diámetro."""
    res = []
    for ch in FRESAS_CHAFLAN:
        ref, D, FL, C, ang, R1, z, num = ch
        dt = punta_chaflan(ch)
        if abs(ang - 45) < 0.01 and dt <= A + 1e-9 and C >= E - 1e-9:
            res.append(dict(ref=ref, D=D, dt=dt, C=C, z=z, num=num, FL=FL, una_pasada=(D >= A + 2 * E - 1e-9)))
    return sorted(res, key=lambda t: (not t["una_pasada"], t["D"], t["ref"]))

def A_disponibles():
    """Anchos A (<= A_MAX) para los que existe al menos una fresa T compatible. Son las opciones del formulario."""
    return [A for A in sorted(ISO299) if A <= A_MAX and t_compatibles(A)]
