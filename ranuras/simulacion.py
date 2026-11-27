"""Simulación del arranque de material (corte transversal Y-Z) y revisión de alertas.

Como las ranuras son pasantes y la sección es la misma a lo largo de X, el arranque se simula en la sección
transversal de la placa con una rejilla fina: cada pasada de la macro (corte G1 horizontal) resta de la placa la
silueta de la parte cortante de la herramienta. Con eso se obtiene, pasada a pasada:
  - el material arrancado y quién lo arrancó (Op1/Op2/Op3), volumen, compromiso radial/axial y caudal de arranque;
  - alertas: corte en vacío, sobrecorte (se arranca material de más), material sin arrancar, contactos del mango o del
    portaherramientas con la placa o las mordazas, y recorridos de la máquina.
"""
import math

import numpy as np
from matplotlib.path import Path

from .geometria import perfil_seccion

TOL_AREA = 0.5         # mm²: áreas menores a esto se consideran ruido de la rejilla
TOL_CHOQUE = 0.2       # mm²: contacto mínimo para avisar de una colisión


class Simulacion:
    """Resultado de la simulación (contenedor simple de datos)."""


# ------------------------------------------------------------------
# Formas de las herramientas en el plano Y-Z (cada una devuelve una máscara sobre una ventana de la rejilla)
# ------------------------------------------------------------------
def _rect(cy, semi, z0, z1):
    return dict(caja=(cy - semi, cy + semi, z0, z1),
                f=lambda Y, Z: (np.abs(Y - cy) <= semi + 1e-9) & (Z >= z0 - 1e-9) & (Z <= z1 + 1e-9))


def _fresa_punta(cy, D, R, z0, z1):
    """Fresa de punta: cilindro de diámetro D con esquinas inferiores redondeadas de radio R."""
    r = D / 2.0
    Rr = min(R, r)

    def f(Y, Z):
        dy = np.abs(Y - cy)
        dentro = (dy <= r + 1e-9) & (Z >= z0 - 1e-9) & (Z <= z1 + 1e-9)
        if Rr > 0:
            zona = (Z < z0 + Rr) & (dy > r - Rr)
            fuera = zona & (((dy - (r - Rr)) ** 2 + (Z - (z0 + Rr)) ** 2) > Rr ** 2 + 1e-9)
            dentro &= ~fuera
        return dentro
    return dict(caja=(cy - r, cy + r, z0, z1), f=f)


def _cono(cy, dt, D, zt, cc, z1):
    """Fresa de chaflán a 45°: punta plana dt en zt, ensancha hasta D en zt+cc y sigue cilíndrica hasta z1."""
    def f(Y, Z):
        dy = np.abs(Y - cy)
        semi = np.where(Z <= zt + cc, dt / 2.0 + (Z - zt), D / 2.0)
        return (Z >= zt - 1e-9) & (Z <= z1 + 1e-9) & (dy <= semi + 1e-9)
    return dict(caja=(cy - D / 2.0, cy + D / 2.0, zt, z1), f=f)


def partes_herramienta(op, y, z, p, ctx):
    """Partes de la herramienta de la operación `op` con su punta (o cara inferior) en (y, z):
    (parte cortante, mango/cuello, portaherramientas). El mango puede ser None."""
    vol = ctx["vol"][op]
    hold = ctx["holder"]
    if op == 1:
        D, FL = p["D1"], p["FL1"]
        corte = _fresa_punta(y, D, p.get("R1", 0.0), z, z + min(FL, vol))
        mango = _rect(y, D / 2.0, z + FL, z + vol) if vol > FL else None
    elif op == 2:
        t = p["t2"]
        corte = _rect(y, p["B"] / 2.0, z, z + t)
        mango = _rect(y, p["ND2"] / 2.0, z + t, z + vol) if vol > t else None
    else:
        D, dt, FL = p["D3"], p["dt3"], p.get("FL3", 25.0)
        corte = _cono(y, dt, D, z, (D - dt) / 2.0, z + min(FL, vol))
        mango = _rect(y, D / 2.0, z + FL, z + vol) if vol > FL else None
    portah = _rect(y, hold["D"] / 2.0, z + vol, z + vol + hold["L"])
    return corte, mango, portah


def _ventana(caja, Y, Z):
    """Índices (filas, columnas) de la rejilla que cubre la caja (y0, y1, z0, z1); None si no toca la rejilla."""
    y0, y1, z0, z1 = caja
    ry = Y[1] - Y[0]; rz = Z[1] - Z[0]
    c0 = max(0, int(math.floor((y0 - (Y[0] - ry / 2)) / ry)) - 1); c1 = min(len(Y), int(math.ceil((y1 - (Y[0] - ry / 2)) / ry)) + 1)
    r0 = max(0, int(math.floor((z0 - (Z[0] - rz / 2)) / rz)) - 1); r1 = min(len(Z), int(math.ceil((z1 - (Z[0] - rz / 2)) / rz)) + 1)
    if c1 <= c0 or r1 <= r0:
        return None
    return slice(r0, r1), slice(c0, c1)


def _dilatar(m):
    out = m.copy()
    out[1:, :] |= m[:-1, :]; out[:-1, :] |= m[1:, :]; out[:, 1:] |= m[:, :-1]; out[:, :-1] |= m[:, 1:]
    out[1:, 1:] |= m[:-1, :-1]; out[:-1, :-1] |= m[1:, 1:]; out[1:, :-1] |= m[:-1, 1:]; out[:-1, 1:] |= m[1:, :-1]
    return out


def _erosionar(m):
    return ~_dilatar(~m)


def _toca_mordaza(parte, W, T, mordazas):
    """True si la parte de herramienta se cruza con alguna de las dos mordazas (a los lados Y de la placa)."""
    if not mordazas or parte is None:
        return False
    y0, y1, z0, z1 = parte["caja"]
    zt, zb = -mordazas["sobresale"], -T - 40.0
    for ya, yb in ((-W / 2 - mordazas["ancho"], -W / 2), (W / 2, W / 2 + mordazas["ancho"])):
        if y1 < ya or y0 > yb or z1 < zb or z0 > zt:
            continue
        Yj = np.arange(max(y0, ya), min(y1, yb) + 0.25, 0.25)[None, :]
        Zj = np.arange(max(z0, zb), min(z1, zt) + 0.25, 0.25)[:, None]
        if Yj.size and Zj.size and parte["f"](Yj, Zj).any():
            return True
    return False


# ------------------------------------------------------------------
# Simulación
# ------------------------------------------------------------------
def simular_arranque(p, moves, ctx, max_celdas=300000):
    """Simula el arranque pasada a pasada y revisa alertas. Devuelve un objeto Simulacion.

    ctx = {"holder": {"nombre", "D", "L"}, "vol": {1: mm, 2: mm, 3: mm} (voladizo de cada herramienta),
           "mordazas": {"ancho", "sobresale"} o None, "maquina": {recorrido_x, recorrido_y, recorrido_z, ...}}"""
    W, T, L = p["W"], p["T"], p["L"]
    res = max(0.1, math.sqrt(W * T / max_celdas))
    ny = max(2, int(math.ceil(W / res))); nz = max(2, int(math.ceil(T / res)))
    ry, rz = W / ny, T / nz
    Y = -W / 2 + (np.arange(ny) + 0.5) * ry
    Z = -T + (np.arange(nz) + 0.5) * rz
    material = np.ones((nz, ny), bool)
    idx = np.full((nz, ny), -1, np.int32)
    pasadas, choques = [], {}
    k = 0
    for m in moves:
        op, g, x0, y0, z0, x1, y1, z1, f = m
        if g != 1 or abs(x1 - x0) < 1e-6 or op not in (1, 2, 3):
            continue
        corte, mango, portah = partes_herramienta(op, y0, z0, p, ctx)
        area = ae = ap = 0.0
        sl = _ventana(corte["caja"], Y, Z)
        if sl is not None:
            dentro = corte["f"](Y[sl[1]][None, :], Z[sl[0]][:, None]) & material[sl]
            n = int(dentro.sum())
            if n:
                sub = material[sl]; sub &= ~dentro
                v = idx[sl]; v[dentro] = k
                area = n * ry * rz
                filas = np.where(dentro.any(axis=1))[0]; cols = np.where(dentro.any(axis=0))[0]
                ap, ae = (filas.max() - filas.min() + 1) * rz, (cols.max() - cols.min() + 1) * ry
        # --- Contactos del mango / portaherramientas con la placa y de cualquier parte con las mordazas
        for nombre, parte in (("mango", mango), ("portaherramientas", portah)):
            if parte is None:
                continue
            sw = _ventana(parte["caja"], Y, Z)
            if sw is not None:
                solapa = (parte["f"](Y[sw[1]][None, :], Z[sw[0]][:, None]) & material[sw]).sum() * ry * rz
                if solapa > TOL_CHOQUE:
                    choques.setdefault((op, nombre), k)
        for nombre, parte in (("corte", corte), ("mango", mango), ("portaherramientas", portah)):
            if _toca_mordaza(parte, W, T, ctx.get("mordazas")):
                choques.setdefault((op, "mordaza"), k)
        pasadas.append(dict(k=k, op=op, y=y0, z=z0, f=f, area=area, ae=float(ae), ap=float(ap),
                            mrr=area * f / 1000.0, vol=area * L / 1000.0))
        k += 1
    # --- Geometría objetivo (sección final con T + chaflán) y comparación con lo simulado
    cy, cz = np.meshgrid(Y, Z)
    obj = Path(perfil_seccion(p, 3)).contains_points(np.column_stack([cy.ravel(), cz.ravel()])).reshape(nz, ny)
    removido = ~material
    sobrecorte = removido & _erosionar(obj)
    residual = material & _erosionar(~obj)
    a_sobre, a_resid = sobrecorte.sum() * ry * rz, residual.sum() * ry * rz
    # --- Alertas
    al = []
    nombres_choque = {"mango": "el mango/cuello de la herramienta roza material de la placa",
                      "portaherramientas": "el portaherramientas choca con la placa (aumenta el voladizo o usa otro portaherramientas)",
                      "mordaza": "la herramienta o el portaherramientas choca con la mordaza"}
    for (op, nombre), kk in sorted(choques.items()):
        al.append(dict(nivel="error", op=op, texto=f"Op{op}: {nombres_choque[nombre]} (primera vez en la pasada {kk + 1})."))
    for op in (1, 2, 3):
        vacias = [pa for pa in pasadas if pa["op"] == op and pa["area"] < 1e-9]
        if vacias:
            al.append(dict(nivel="aviso", op=op, texto=f"Op{op}: {len(vacias)} pasada(s) no arrancan material (corte en vacío), p. ej. la pasada {vacias[0]['k'] + 1}."))
    if a_sobre > TOL_AREA:
        al.append(dict(nivel="error", op=0, texto=f"Sobrecorte: se arranca {a_sobre:.1f} mm² de material que debía quedar (marcado en rojo en la vista de corte)."))
    if a_resid > TOL_AREA:
        al.append(dict(nivel="error", op=0, texto=f"Material sin arrancar: quedan {a_resid:.1f} mm² que debían quitarse (marcado en naranja en la vista de corte)."))
    maq = ctx.get("maquina")
    if maq and moves:
        util = moves[1:] if len(moves) > 1 else moves
        for eje, ix, clave in (("X", (2, 5), "recorrido_x"), ("Y", (3, 6), "recorrido_y"), ("Z", (4, 7), "recorrido_z")):
            vals = [m[i] for m in util for i in ix]
            span = max(vals) - min(vals)
            if span > maq[clave]:
                al.append(dict(nivel="error", op=0, texto=f"La ruta recorre {span:.0f} mm en {eje} y la máquina tiene {maq[clave]:.0f} mm de recorrido."))
    if not al:
        al.append(dict(nivel="info", op=0, texto="La simulación no detectó problemas: la geometría final coincide con la objetivo y no hay contactos."))
    # --- Resumen por operación
    resumen = {}
    for op in (1, 2, 3):
        ps = [pa for pa in pasadas if pa["op"] == op]
        if ps:
            resumen[op] = dict(pasadas=len(ps), vol=sum(pa["vol"] for pa in ps), mrr_max=max(pa["mrr"] for pa in ps),
                               ae_max=float(max(pa["ae"] for pa in ps)), ap_max=float(max(pa["ap"] for pa in ps)))
    s = Simulacion()
    s.res, s.ry, s.rz, s.Y, s.Z, s.W, s.T, s.L = res, ry, rz, Y, Z, W, T, L
    s.material, s.idx, s.pasadas, s.objetivo = material, idx, pasadas, obj
    s.sobrecorte, s.residual, s.alertas, s.resumen = sobrecorte, residual, al, resumen
    s.op_pasada = np.array([pa["op"] for pa in pasadas] or [0])
    s.vol_objetivo = (~obj).sum() * ry * rz * L / 1000.0       # cm³ que deberían arrancarse
    s.p, s.ctx = p, ctx
    return s


def estado_en_pasada(sim, k):
    """Matriz con 0 = material y 1/2/3 = material ya arrancado por Op1/2/3, tras las primeras `k` pasadas."""
    out = np.zeros(sim.idx.shape, np.int8)
    quitado = (sim.idx >= 0) & (sim.idx < k)
    out[quitado] = sim.op_pasada[sim.idx[quitado]]
    return out
