"""Norma ISO 299:1987: tablas de ranuras en T, chaflán E y pasos P."""


# ============================================================
# NORMA ISO 299:1987 (T-slots for machine tool tables), medidas en mm
# ============================================================
# Tabla 1 de la norma. Cada fila:  A: (B_min, B_max, C_min, C_max, H_min, H_max, [pasos P], [pasos entre paréntesis])
#   A = ancho del cuello (parte angosta)      B = ancho del ensanche inferior
#   C = altura del ensanche                   H = profundidad total de la ranura
#   Los pasos entre paréntesis conviene evitarlos (dejan poco material entre ranuras).
# Si necesitas corregir un valor transcrito del PDF, hazlo aquí.
ISO299 = {
    5:  (10.0, 11.0,  3.5,  4.5,   8.0,  10.0, [20, 25, 32],         []),
    6:  (11.0, 12.5,  5.0,  6.0,  11.0,  13.0, [25, 32, 40],         []),
    8:  (14.5, 16.0,  7.0,  8.0,  15.0,  18.0, [32, 40, 50],         []),
    10: (16.0, 18.0,  7.0,  8.0,  17.0,  21.0, [40, 50, 63],         []),
    12: (19.0, 21.0,  8.0,  9.0,  20.0,  25.0, [50, 63, 80],         [40]),
    14: (23.0, 25.0,  9.0, 11.0,  23.0,  28.0, [63, 80, 100],        [50]),
    18: (30.0, 32.0, 12.0, 14.0,  30.0,  36.0, [80, 100, 125],       [63]),
    22: (37.0, 40.0, 16.0, 18.0,  38.0,  45.0, [100, 125, 160],      [80]),
    28: (46.0, 50.0, 20.0, 22.0,  48.0,  56.0, [100, 125, 160, 200], []),
    36: (56.0, 60.0, 25.0, 28.0,  61.0,  71.0, [125, 160, 200, 250], []),
    42: (68.0, 72.0, 32.0, 35.0,  74.0,  85.0, [160, 200, 250, 320], []),
    48: (80.0, 85.0, 36.0, 40.0,  84.0,  95.0, [200, 250, 320, 400], []),
    54: (90.0, 95.0, 40.0, 44.0,  94.0, 106.0, [250, 320, 400, 500], []),
}

# Columna E de la Tabla 1: altura máxima del chaflán a 45° en el borde superior del cuello, según A.
E_MAX = {5: 1.0, 6: 1.0, 8: 1.0, 10: 1.0, 12: 1.0, 14: 1.6, 18: 1.6, 22: 1.6, 28: 1.6,
         36: 2.5, 42: 2.5, 48: 2.5, 54: 2.5}

def pasos_iso(A):
    """Pasos P de la norma para la ranura A: lista ordenada de (valor, evitar). evitar=True si va entre paréntesis."""
    ps, par = ISO299[A][6], ISO299[A][7]
    return sorted([(p, False) for p in ps] + [(p, True) for p in par])

def tolerancia_paso(P):
    """Tabla 3 de ISO 299: tolerancia (mm) sobre el paso P; no es acumulativa."""
    if P <= 25:  return 0.2
    if P <= 100: return 0.3
    if P <= 250: return 0.5
    return 0.8
