"""Geometría 3D de la placa (sección extruida) y triangulación."""


# ============================================================
# GEOMETRÍA 3D DE LA PLACA (sección extruida)
# ============================================================
# La placa se modela como su sección transversal (plano Y-Z) extruida a lo largo de X. Hay 4 estados:
#   0 sin mecanizar, 1 tras Op1 (cuello), 2 tras Op2 (T), 3 tras Op3 (T + chaflán).

def perfil_seccion(p, etapa):
    """Contorno (y, z) en sentido antihorario de la sección de la placa en el estado `etapa`."""
    W, T, N, P = p["W"], p["T"], p["N"], p["P"]
    a, b, C, H, e = p["A"] / 2, p["B"] / 2, p["C"], p["H"], p["E"]
    pts = [(-W / 2, -T), (W / 2, -T), (W / 2, 0.0)]                  # base y esquina superior derecha
    for i in reversed(range(N)):                                     # recorre la cara superior de derecha a izquierda
        yc = (i - (N - 1) / 2) * P                                   # eje de la ranura i
        if etapa == 1:                                               # solo el cuello (rectángulo A x H)
            pts += [(yc + a, 0.0), (yc + a, -H), (yc - a, -H), (yc - a, 0.0)]
        elif etapa >= 2:                                             # ranura en T (con chaflán si etapa == 3)
            ini = [(yc + a + e, 0.0), (yc + a, -e)] if etapa == 3 else [(yc + a, 0.0)]
            fin = [(yc - a, -e), (yc - a - e, 0.0)] if etapa == 3 else [(yc - a, 0.0)]
            pts += ini + [(yc + a, -(H - C)), (yc + b, -(H - C)), (yc + b, -H),
                          (yc - b, -H), (yc - b, -(H - C)), (yc - a, -(H - C))] + fin
    pts.append((-W / 2, 0.0))                                        # esquina superior izquierda
    return pts

def _area2(a, b, c):
    """Doble del área con signo del triángulo abc (>0 si es antihorario)."""
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

def triangular(poly):
    """Triangulación por recorte de orejas de un polígono simple antihorario. Devuelve índices (i, j, k)."""
    idx = list(range(len(poly))); tris = []
    while len(idx) > 3:
        n = len(idx); hecho = False
        for k in range(n):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % n]
            a, b, c = poly[i0], poly[i1], poly[i2]
            if _area2(a, b, c) <= 1e-12: continue                    # vértice no convexo: no es oreja
            if any(_area2(a, b, poly[j]) > 1e-9 and _area2(b, c, poly[j]) > 1e-9 and _area2(c, a, poly[j]) > 1e-9
                   for j in idx if j not in (i0, i1, i2)):
                continue                                             # hay otro vértice dentro del triángulo
            tris.append((i0, i1, i2)); idx.pop(k); hecho = True; break
        if not hecho:
            idx.pop(0)                                               # polígono degenerado: evita bucle infinito
    if len(idx) == 3: tris.append(tuple(idx))
    return tris

def caras_extrusion(poly, x0, x1):
    """Caras (listas de puntos 3D) del sólido: sección poly (y, z) extruida de x0 a x1."""
    caras = []
    for (i, j, k) in triangular(poly):                               # tapas de los extremos
        for x, orden in ((x0, (i, k, j)), (x1, (i, j, k))):
            caras.append([(x, poly[t][0], poly[t][1]) for t in orden])
    n = len(poly)
    for i in range(n):                                               # caras laterales (una por arista)
        (ya, za), (yb, zb) = poly[i], poly[(i + 1) % n]
        caras.append([(x0, ya, za), (x1, ya, za), (x1, yb, zb), (x0, yb, zb)])
    return caras
