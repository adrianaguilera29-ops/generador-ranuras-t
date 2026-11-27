"""Trayectoria esperada, comprobación de la ruta y resumen del proceso."""
import math

# ============================================================
# VERIFICACIÓN DE LA RUTA Y RESUMEN DEL PROCESO
# ============================================================
# --- Trayectoria ESPERADA: se calcula por geometría, sin leer la macro. Sirve para comprobar que la macro hace
#     lo que debe (si no coinciden, la interfaz avisa).
def n_pasadas_z(H, ap):
    """Número de pasadas en Z para la profundidad H con pasada máxima ap."""
    return math.ceil(H / ap - 1e-9)

def segmentos_corte(p):
    """Segmentos de corte horizontales esperados: lista de (op, x0, y0, z0, x1, y1, z1).
    Replica la lógica de los bloques de la macro (patrones zig-zag/unidireccional, orden y sentido de corte)."""
    segs = []
    L, N, P, A, H, C = p["L"], p["N"], p["P"], p["A"], p["H"], p["C"]
    y_primera = (1 - N) * P / 2                                  # Y de la primera ranura
    s0 = -1 if p.get("sentido", "oposicion") == "concordancia" else 1     # sentido inicial (igual que _s0)
    # --- Op1: ranura recta
    zig = p.get("pat1", "zigzag") == "zigzag"
    xo = L / 2 + p["D1"] / 2 + 5                                 # X fuera de la placa
    nz = n_pasadas_z(H, p["ap"]); dz = H / nz                    # niveles y profundidad de cada uno
    off = (A - p["D1"]) / 2 if (A - p["D1"]) >= 0.1 else 0.0     # desfase radial si la fresa es menor que A
    nr = 2 if off > 0 else 1
    s, so = s0, 1                                                # sentido de la pasada y signo del desfase
    if p.get("orden1", "ranura") == "nivel":                     # nivel por nivel en todas las ranuras
        orden = [(i, k) for k in range(1, nz + 1) for i in range(N)]
    else:                                                        # cada ranura completa
        orden = [(i, k) for i in range(N) for k in range(1, nz + 1)]
    for (i, k) in orden:
        yc = y_primera + i * P
        for _ in range(nr):
            y = yc + so * off
            segs.append((1, s * xo, y, -k * dz, -s * xo, y, -k * dz))
            so = -so
            if zig: s = -s
    # --- Op2: ensanche en T (diámetro de la fresa = B)
    zig = p.get("pat2", "zigzag") == "zigzag"
    xo2 = L / 2 + p["B"] / 2 + 5
    extra = C - p["t2"]                                          # altura que la fresa no cubre en un nivel
    if extra < 0.05:
        nl, paso = 1, 0.0
    else:
        nl = math.ceil(extra / p["t2"] - 1e-9) + 1
        paso = extra / (nl - 1)
    s = 1
    for i in range(N):
        yc = y_primera + i * P
        for j in range(nl):
            z = -H + j * paso
            segs.append((2, s * xo2, yc, z, -s * xo2, yc, z))
            if zig: s = -s
    # --- Op3: chaflán E a 45°
    zig = p.get("pat3", "zigzag") == "zigzag"
    r0 = min(p["D3"] / 2, A / 2 + p["E"])                        # radio de la fresa a nivel de superficie
    off3 = (A / 2 + p["E"] - r0)
    if off3 < 0.05: off3 = 0.0
    nr3 = 2 if off3 > 0 else 1
    z3 = -(r0 - p["dt3"] / 2)                                    # profundidad de la punta
    xo3 = L / 2 + p["D3"] / 2 + 5
    s, so = s0, 1
    for i in range(N):
        yc = y_primera + i * P
        for _ in range(nr3):
            y = yc + so * off3
            segs.append((3, s * xo3, y, z3, -s * xo3, y, z3))
            so = -so
            if zig: s = -s
    return segs

def ruta_coincide(p, moves):
    """True si los cortes horizontales leídos de la macro coinciden con la geometría esperada."""
    horiz = [m for m in moves if m[1] == 1 and abs(m[2] - m[5]) > 1e-6]
    esperado = segmentos_corte(p)
    return len(horiz) == len(esperado) and all(
        a[0] == b[0] and all(abs(u - v) < 1e-6 for u, v in zip(a[2:8], b[1:])) for a, b in zip(horiz, esperado))

def resumen_proceso(moves):
    """Por operación: pasadas de corte, longitud de corte, longitud en rápido y tiempo de corte estimado (min)."""
    res = {}
    for (op, g, x0, y0, z0, x1, y1, z1, f) in moves:
        L = math.sqrt((x1 - x0) ** 2 + (y1 - y0) ** 2 + (z1 - z0) ** 2)
        d = res.setdefault(op, dict(pasadas=0, corte=0.0, rapido=0.0, min=0.0))
        if g == 1:                                               # G1 = corte
            d["corte"] += L
            d["min"] += L / f if f > 0 else 0.0                  # tiempo = longitud / avance
            if abs(x1 - x0) > 1e-6: d["pasadas"] += 1            # pasada horizontal
        else:                                                    # G0 = rápido (no cuenta para el tiempo)
            d["rapido"] += L
    return res
