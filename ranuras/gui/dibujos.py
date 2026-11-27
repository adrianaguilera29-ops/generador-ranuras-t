"""Dibujos con matplotlib: guía de la ranura, vistas 2D y vista 3D con la ruta de la herramienta.

Todas las funciones reciben una figura (Figure) y no dependen de la ventana, así que se pueden probar
sin abrir ninguna ventana. La vista 3D se gira con el mouse (barra de herramientas de matplotlib).
"""
import math

from matplotlib.patches import Rectangle, Polygon
from mpl_toolkits.mplot3d.art3d import Poly3DCollection, Line3DCollection

import numpy as np

from ..geometria import perfil_seccion, caras_extrusion
from ..simulacion import estado_en_pasada, partes_herramienta

NOMBRE_OP = {1: "Op1 ranura recta", 2: "Op2 ensanche en T", 3: "Op3 chaflan"}       # nombres que se muestran
COLOR_OP = {1: "tab:blue", 2: "tab:red", 3: "tab:green"}                           # color de cada operación
ALFA_PLACA_CON_RUTA = 0.60      # opacidad de la placa en 3D con la ruta visible (1 = opaca)
ALFA_PLACA_SIN_RUTA = 0.92      # opacidad de la placa en 3D sin ruta


# ============================================================
# Guía de la ranura (dibujo acotado)
# ============================================================
def _cota(ax, p0, p1, txt, off=(0, 0), color="tab:red", ha="center", va="center"):
    """Cota: flecha doble entre p0 y p1 con su texto (off desplaza el texto)."""
    ax.annotate("", xy=p1, xytext=p0, arrowprops=dict(arrowstyle="<->", color=color, lw=1.3))
    ax.text((p0[0] + p1[0]) / 2 + off[0], (p0[1] + p1[1]) / 2 + off[1], txt, color=color, ha=ha, va=va,
            fontsize=10, fontweight="bold", bbox=dict(fc="white", ec="none", alpha=0.85, pad=1.5))


def _ext(ax, p0, p1):
    """Línea de extensión (punteada fina) de una cota."""
    ax.plot([p0[0], p1[0]], [p0[1], p1[1]], color="tab:red", lw=0.6, ls=":")


def guia_seccion(ax, q):
    """Sección transversal acotada (se dibujan 2 ranuras para poder acotar el paso P)."""
    n = 2 if q["N"] >= 2 else 1
    P, A, B, C, H, E, T = q["P"], q["A"], q["B"], q["C"], q["H"], q["E"], q["T"]
    Wd = (n - 1) * P + B * 2.4
    s = max(T, Wd) / 14.0
    ax.add_patch(Polygon(perfil_seccion(dict(W=Wd, T=T, N=n, P=P, A=A, B=B, C=C, H=H, E=E), 3),
                         closed=True, fc="#cfdbe8", ec="k", lw=1.5))
    yc = [(i - (n - 1) / 2) * P for i in range(n)]
    a, b, y0 = A / 2, B / 2, yc[0]
    for y in yc:
        ax.plot([y, y], [-H, 3.6 * s if n == 2 else 1.8 * s], color="gray", ls="-.", lw=0.8)
    _ext(ax, (y0 - a, 0), (y0 - a, 1.7 * s)); _ext(ax, (y0 + a, 0), (y0 + a, 1.7 * s))
    _cota(ax, (y0 - a, 1.5 * s), (y0 + a, 1.5 * s), f"A = {A:g}", off=(0, 0.6 * s))
    zb = -H - 1.3 * s
    _ext(ax, (y0 - b, -H), (y0 - b, zb - 0.2 * s)); _ext(ax, (y0 + b, -H), (y0 + b, zb - 0.2 * s))
    _cota(ax, (y0 - b, zb), (y0 + b, zb), f"B = {B:g}", off=(0, -0.65 * s))
    xc = y0 + b + 1.3 * s
    _ext(ax, (y0 + b, -H), (xc + 0.2 * s, -H)); _ext(ax, (y0 + b, -(H - C)), (xc + 0.2 * s, -(H - C)))
    _cota(ax, (xc, -H), (xc, -(H - C)), f"C = {C:g}", off=(0.9 * s, 0), ha="left")
    xh = y0 - b - 1.3 * s
    _ext(ax, (y0 - a - E, 0), (xh - 0.2 * s, 0)); _ext(ax, (y0 - b, -H), (xh - 0.2 * s, -H))
    _cota(ax, (xh, 0), (xh, -H), f"H = {H:g}", off=(-0.9 * s, 0), ha="right")
    xt = -Wd / 2 - 1.8 * s
    _ext(ax, (-Wd / 2, 0), (xt - 0.2 * s, 0)); _ext(ax, (-Wd / 2, -T), (xt - 0.2 * s, -T))
    _cota(ax, (xt, 0), (xt, -T), f"T = {T:g}", off=(-0.9 * s, 0), ha="right")
    ax.annotate(f"E = {E:g} (chaflan 45°)", xy=(y0 + a + E * 0.5, -E * 0.5), xytext=(y0 + a + 2.4 * s, 1.1 * s),
                arrowprops=dict(arrowstyle="->", color="tab:red"), color="tab:red", fontsize=10, fontweight="bold")
    if n == 2:
        _cota(ax, (yc[0], 3.3 * s), (yc[1], 3.3 * s), f"P = {P:g} (entre ejes)", off=(0, 0.6 * s))
    ax.text(y0, -(H - C) / 2, "cuello", ha="center", va="center", fontsize=9, color="dimgray")
    ax.text(y0, -H + C / 2, "ensanche", ha="center", va="center", fontsize=8, color="dimgray")
    zmin = min(-T, zb) - 1.6 * s
    ax.set_xlim(-Wd / 2 - 4.2 * s, Wd / 2 + 4.8 * s); ax.set_ylim(zmin, 5.0 * s)
    ax.set_aspect("equal"); ax.axis("off")
    ax.set_title("Seccion transversal de la ranura en T (ISO 299)", fontsize=11)


def guia_superior(ax, q):
    """Vista superior acotada con las N ranuras y el sentido de corte en zig-zag."""
    L, W, P, A, B, N = q["L"], q["W"], q["P"], q["A"], q["B"], q["N"]
    s = max(L, W) / 13.0
    ax.add_patch(Rectangle((-L / 2, -W / 2), L, W, fc="#cfdbe8", ec="k", lw=1.5))
    ys = [(i - (N - 1) / 2) * P for i in range(N)]
    for i, y in enumerate(ys):
        ax.add_patch(Rectangle((-L / 2, y - B / 2), L, B, fill=False, ls="--", ec="tab:red", lw=0.9))
        ax.add_patch(Rectangle((-L / 2, y - A / 2), L, A, fc="white", ec="k", lw=0.9))
        d = 1 if i % 2 == 0 else -1
        ax.annotate("", xy=(d * L * 0.30, y), xytext=(-d * L * 0.30, y), arrowprops=dict(arrowstyle="->", color="tab:blue", lw=1.6))
    _ext(ax, (-L / 2, -W / 2), (-L / 2, -W / 2 - 1.5 * s)); _ext(ax, (L / 2, -W / 2), (L / 2, -W / 2 - 1.5 * s))
    _cota(ax, (-L / 2, -W / 2 - 1.3 * s), (L / 2, -W / 2 - 1.3 * s), f"L = {L:g}", off=(0, -0.55 * s))
    _ext(ax, (L / 2, -W / 2), (L / 2 + 1.6 * s, -W / 2)); _ext(ax, (L / 2, W / 2), (L / 2 + 1.6 * s, W / 2))
    _cota(ax, (L / 2 + 1.4 * s, -W / 2), (L / 2 + 1.4 * s, W / 2), f"W = {W:g}", off=(0.7 * s, 0), ha="left")
    xa = -L / 2 - 1.3 * s
    _ext(ax, (-L / 2, ys[0] - A / 2), (xa - 0.2 * s, ys[0] - A / 2)); _ext(ax, (-L / 2, ys[0] + A / 2), (xa - 0.2 * s, ys[0] + A / 2))
    _cota(ax, (xa, ys[0] - A / 2), (xa, ys[0] + A / 2), f"A = {A:g}", off=(-0.7 * s, 0), ha="right")
    if N >= 2:
        xp = -L / 2 + 0.07 * L
        _cota(ax, (xp, ys[0]), (xp, ys[1]), f"P = {P:g}", off=(0.5 * s, 0), ha="left")
    borde = W / 2 - (ys[-1] + B / 2)
    xb = L / 2 - 0.07 * L
    _cota(ax, (xb, ys[-1] + B / 2), (xb, W / 2), f"borde = {borde:.1f}", off=(-0.5 * s, 0), ha="right")
    ax.set_xlim(-L / 2 - 4.2 * s, L / 2 + 4.0 * s); ax.set_ylim(-W / 2 - 2.8 * s, W / 2 + 1.0 * s)
    ax.set_aspect("equal"); ax.axis("off")
    ax.set_title("Vista superior: ranuras pasantes a lo largo de X\n(flechas azules = sentido de corte en zig-zag; rojo punteado = ensanche B oculto)", fontsize=10)


def dibujar_guia(fig, q):
    """Dibuja la guía completa (sección + vista superior) en la figura."""
    fig.clf()
    ax1, ax2 = fig.subplots(1, 2)
    guia_seccion(ax1, q); guia_superior(ax2, q)
    fig.tight_layout()


# ============================================================
# Vistas 2D del proceso
# ============================================================
def geom_chaflan(p):
    """Geometría de la fresa de chaflán: radio a nivel de superficie r0, desfase del eje y Z de la punta."""
    r0 = min(p["D3"] / 2, p["A"] / 2 + p["E"])
    off = p["A"] / 2 + p["E"] - r0
    return r0, (off if off >= 0.05 else 0.0), -(r0 - p["dt3"] / 2)


def dibujar_2d(fig, p, moves):
    """Vista superior con la ruta de cada operación y sección con las tres herramientas en posición de corte."""
    fig.clf()
    ax1, ax2 = fig.subplots(1, 2)
    L, W, T, N, P = p["L"], p["W"], p["T"], p["N"], p["P"]
    ys = [(i - (N - 1) / 2) * P for i in range(N)]
    ax1.add_patch(Rectangle((-L / 2, -W / 2), L, W, fc="#eef2f6", ec="k", lw=2))
    for y in ys:
        ax1.add_patch(Rectangle((-L / 2, y - p["A"] / 2), L, p["A"], fc="#bbbbbb", alpha=0.6))
        ax1.add_patch(Rectangle((-L / 2, y - p["B"] / 2), L, p["B"], fill=False, ls="--", ec="tab:red", lw=0.8))
    for (op, g, x0, y0, z0, x1, y1, z1, f) in moves:
        if g == 0:
            ax1.plot([x0, x1], [y0, y1], color="0.6", lw=0.5, ls=":")
        elif abs(x1 - x0) > 1e-6:
            ax1.plot([x0, x1], [y0, y1], color=COLOR_OP[op], lw=1.0, alpha=0.75)
    for op in (1, 2, 3):
        ax1.plot([], [], color=COLOR_OP[op], label=f"{NOMBRE_OP[op]} ({p['n' + str(op)]})")
    ax1.plot([], [], color="0.6", ls=":", label="movimientos rapidos (G0)")
    ax1.set_aspect("equal"); ax1.set_title("Vista superior con la ruta de la herramienta (X-Y)", fontsize=11)
    ax1.set_xlabel("X (mm)"); ax1.set_ylabel("Y (mm)"); ax1.grid(alpha=0.2)
    ax1.legend(loc="upper center", bbox_to_anchor=(0.5, -0.20), ncol=2, fontsize=8)
    ax2.add_patch(Polygon(perfil_seccion(p, 3), closed=True, fc="#cfdbe8", ec="k", lw=1.5))
    yc = ys[N // 2] if N % 2 == 1 else ys[N // 2 - 1]
    ax2.add_patch(Rectangle((yc - p["D1"] / 2, -p["H"]), p["D1"], p["H"] + 12, fc="tab:blue", alpha=0.25, ec="tab:blue", label=f"Op1 punta D{p['D1']:g}"))
    ax2.add_patch(Rectangle((yc - p["B"] / 2, -p["H"]), p["B"], p["t2"], fc="tab:red", alpha=0.35, ec="tab:red", label=f"Op2 fresa T D{p['B']:g}"))
    r0, off, zt = geom_chaflan(p)
    for sgn in ([0] if off == 0 else [1, -1]):
        cx = yc + sgn * off
        ax2.add_patch(Polygon([(cx - p["dt3"] / 2, zt), (cx + p["dt3"] / 2, zt), (cx + r0, 0), (cx - r0, 0)],
                              closed=True, fc="tab:green", alpha=0.3, ec="tab:green", label=f"Op3 chaflan D{p['D3']:g}" if sgn in (0, 1) else None))
    ax2.set_xlim(-W / 2 - 10, W / 2 + 10); ax2.set_ylim(-T - 10, 25)
    ax2.set_aspect("equal"); ax2.set_title("Seccion transversal con las herramientas en posicion de corte (Y-Z)", fontsize=11)
    ax2.set_xlabel("Y (mm)"); ax2.set_ylabel("Z (mm)"); ax2.grid(alpha=0.2)
    ax2.legend(loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=3, fontsize=8)
    fig.subplots_adjust(left=0.06, right=0.98, top=0.93, bottom=0.30, wspace=0.18)


# ============================================================
# Vista 3D con la ruta de la herramienta (se gira con el mouse)
# ============================================================
def _color_cara(cara, alpha):
    """Color de una cara de la placa con un sombreado simple según su orientación (luz fija)."""
    (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = cara[:3]
    ux, uy, uz, vx, vy, vz = x1 - x0, y1 - y0, z1 - z0, x2 - x0, y2 - y0, z2 - z0
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    n = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    k = 0.55 + 0.45 * abs(nx * 0.35 - ny * 0.45 + nz * 0.82) / n
    return (0.62 * k, 0.72 * k, 0.82 * k, alpha)


class Vista3D:
    """Vista 3D persistente: los ejes se conservan entre pasos, así que el giro y el zoom hechos con el mouse
    no se pierden al avanzar la animación. Solo se actualizan los segmentos de la ruta y la herramienta."""

    def __init__(self, fig):
        self.fig = fig
        self.ax = None
        self.p = None
        self.moves = []
        self.fin_op = {}
        self._camara = (28, -60)          # (elevación, azimut) inicial

    # ---------------- preparación (una vez por cada macro generada)
    def preparar(self, p, moves, fin_op):
        """Crea la escena para la macro generada: placa, colecciones de la ruta y herramienta."""
        if self.ax is not None:                                   # recuerda la cámara anterior
            self._camara = (self.ax.elev, self.ax.azim)
        self.fig.clf()
        self.ax = self.fig.add_subplot(111, projection="3d")
        try:
            self.ax.computed_zorder = False                       # respeta el zorder: la ruta queda sobre la placa
        except Exception:
            pass
        self.p, self.moves, self.fin_op = p, moves, fin_op
        L, W, T = p["L"], p["W"], p["T"]
        ax = self.ax
        ax.set_xlim(-L / 2 - 15, L / 2 + 15); ax.set_ylim(-W / 2 - 15, W / 2 + 15); ax.set_zlim(-T - 5, 35)
        ax.view_init(elev=self._camara[0], azim=self._camara[1])
        ax.set_xlabel("X"); ax.set_ylabel("Y"); ax.set_zlabel("Z")
        # Segmentos de la ruta, separados por operación y tipo (corte G1 / rápido G0), con su índice de paso
        self._seg = {}
        for i, m in enumerate(moves):
            clave = ("corte", m[0]) if m[1] == 1 else ("rapido", 0)
            self._seg.setdefault(clave, []).append((i, [(m[2], m[3], m[4]), (m[5], m[6], m[7])]))
        self._col = {}
        for op in (1, 2, 3):
            for estado, lw in (("pend", 0.8), ("hecho", 1.8)):
                c = Line3DCollection([[(0, 0, 0), (0, 0, 0)]], colors=COLOR_OP[op], linewidths=lw, zorder=5)
                ax.add_collection3d(c); c.set_segments([]); self._col[("corte", op, estado)] = c   # (add_collection3d no admite listas vacías)
        for estado in ("pend", "hecho"):
            c = Line3DCollection([[(0, 0, 0), (0, 0, 0)]], colors="0.4", linewidths=0.6, linestyles="dotted", zorder=4)
            ax.add_collection3d(c); c.set_segments([]); self._col[("rapido", 0, estado)] = c
        self._mastil, = ax.plot([0, 0], [0, 0], [0, 22], color="k", lw=5, alpha=0.65, solid_capstyle="round", zorder=10)
        self._punta, = ax.plot([0], [0], [0], "o", color="gold", mec="k", ms=8, zorder=11)
        self._placa = None
        self._placa_clave = None
        ax.set_position([0.0, 0.0, 1.0, 0.92])                    # aprovecha toda la figura

    # ---------------- actualización (en cada paso de la animación)
    def actualizar(self, paso, etapa_sel=-1, mostrar_ruta=True, escala_z=2):
        """Dibuja el estado de la placa, la ruta hasta `paso` y la posición de la herramienta."""
        if self.ax is None or not self.moves:
            return
        p, moves, ax = self.p, self.moves, self.ax
        paso = max(0, min(int(paso), len(moves)))
        L, W, T = p["L"], p["W"], p["T"]
        # --- Estado de la placa (automático = operaciones ya terminadas en este paso)
        etapa = etapa_sel
        if etapa == -1:
            etapa = sum(1 for op in (1, 2, 3) if op in self.fin_op and paso >= self.fin_op[op])
        alfa = ALFA_PLACA_CON_RUTA if mostrar_ruta else ALFA_PLACA_SIN_RUTA
        clave = (etapa, alfa)
        if clave != self._placa_clave:                            # la placa solo se rehace si cambia el estado o la opacidad
            if self._placa is not None:
                self._placa.remove()
            caras = caras_extrusion(perfil_seccion(p, etapa), -L / 2, L / 2)
            self._placa = Poly3DCollection(
                caras, facecolors=[_color_cara(c, alfa) for c in caras],
                edgecolors=[(0, 0, 0, 0.0) if len(c) == 3 else (0, 0, 0, 0.18) for c in caras],
                linewidths=0.4, zorder=1)
            ax.add_collection3d(self._placa)
            self._placa_clave = clave
        # --- Ruta: lo recorrido (fuerte) y lo pendiente (tenue)
        for (tipo, op, estado), c in self._col.items():
            lista = self._seg.get((tipo, op), [])
            segs = [s for (i, s) in lista if (i < paso) == (estado == "hecho")]
            c.set_segments(segs)
            c.set_alpha((1.0 if tipo == "corte" else 0.55) if estado == "hecho" else (0.12 if tipo == "corte" else 0.10))
            c.set_visible(bool(mostrar_ruta))
        # --- Herramienta
        if paso > 0:
            m = moves[paso - 1]; xt, yt, zt = m[5], m[6], m[7]
        else:
            m = None; xt, yt, zt = moves[0][2], moves[0][3], moves[0][4]
        self._mastil.set_data_3d([xt, xt], [yt, yt], [zt, zt + 22]); self._mastil.set_visible(bool(mostrar_ruta))
        self._punta.set_data_3d([xt], [yt], [zt]); self._punta.set_visible(bool(mostrar_ruta))
        ax.set_box_aspect((L + 30, W + 30, (T + 40) * escala_z))
        if m is None:
            info = f"Paso 0 de {len(moves)} · inicio"
        else:
            info = (f"Paso {paso} de {len(moves)} · {NOMBRE_OP[m[0]]} · {'corte G1' if m[1] == 1 else 'rapido G0'} · "
                    f"X={xt:.1f} Y={yt:.1f} Z={zt:.1f}")
        ax.set_title(f"{info}\nEstado de la placa: " + ["sin mecanizar", "tras Op1", "tras Op2", "tras Op3 (final)"][etapa], fontsize=10)

    def vista(self, elev, azim):
        """Cambia el punto de vista (botones Isométrica / Superior / Frontal)."""
        if self.ax is not None:
            self.ax.view_init(elev=elev, azim=azim)
            self._camara = (elev, azim)


# ============================================================
# Simulación del arranque de material (vista de corte Y-Z)
# ============================================================
def dibujar_simulacion(fig, sim, k, mostrar_objetivo=True, mostrar_alertas=True, zoom=True):
    """Vista de corte: placa tras las primeras `k` pasadas, con la herramienta de la pasada actual,
    la geometría objetivo (línea discontinua) y, al final, el sobrecorte (rojo) y el material sin arrancar (naranja)."""
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch
    fig.clf()
    ax = fig.add_axes([0.05, 0.14, 0.60, 0.78])
    side = fig.add_axes([0.67, 0.05, 0.32, 0.88]); side.axis("off")
    W, T, p, n = sim.W, sim.T, sim.p, len(sim.pasadas)
    k = max(0, min(int(k), n))
    ext = [-W / 2, W / 2, -T, 0]
    est = estado_en_pasada(sim, k)
    ax.imshow(est, origin="lower", extent=ext, cmap=ListedColormap(["#cfdbe8", "tab:blue", "tab:red", "tab:green"]),
              vmin=0, vmax=3, interpolation="nearest", aspect="equal")
    if mostrar_objetivo:
        ax.contour(sim.Y, sim.Z, sim.objetivo.astype(float), levels=[0.5], colors="k", linestyles="--", linewidths=0.9)
    if mostrar_alertas and k >= n and n > 0:
        for mask, color in ((sim.sobrecorte, "red"), (sim.residual, "orange")):
            if mask.any():
                ax.imshow(np.ma.masked_where(~mask, mask.astype(float)), origin="lower", extent=ext,
                          cmap=ListedColormap([color]), vmin=0, vmax=1, alpha=0.9, interpolation="nearest", aspect="equal")
    titulo = "Simulación del arranque: placa sin mecanizar" if k == 0 else ""
    if k > 0:
        pa = sim.pasadas[k - 1]
        corte, mango, portah = partes_herramienta(pa["op"], pa["y"], pa["z"], p, sim.ctx)
        for parte, color, lw, relleno in ((portah, "0.35", 1.0, True), (mango, "0.5", 1.0, True), (corte, "k", 1.8, False)):
            if parte is None:
                continue
            y0, y1, z0, z1 = parte["caja"]
            Ys = np.linspace(y0 - 1, y1 + 1, 300)[None, :]; Zs = np.linspace(z0 - 1, z1 + 1, 300)[:, None]
            m = parte["f"](Ys, Zs).astype(float)
            ax.contour(Ys[0], Zs[:, 0], m, levels=[0.5], colors=color, linewidths=lw)
            if relleno:
                ax.contourf(Ys[0], Zs[:, 0], m, levels=[0.5, 1.5], colors=[color], alpha=0.18)
        titulo = (f"Pasada {k} de {n} · {NOMBRE_OP[pa['op']]} · y={pa['y']:.1f} z={pa['z']:.1f} · arranca {pa['area']:.1f} mm² "
                  f"(ae {pa['ae']:.1f}, ap {pa['ap']:.1f}) · caudal {pa['mrr']:.1f} cm³/min")
    if zoom:
        N, P = p["N"], p["P"]
        ancho = min(W, max(2.0 * (p["B"] + 12), (N - 1) * P + 3 * p["B"]))       # que quepan todas las ranuras
        ax.set_xlim(-ancho / 2, ancho / 2)
    else:
        ax.set_xlim(-W / 2, W / 2)
    ax.set_ylim(-T - 2, 30)
    ax.set_title(titulo, fontsize=9)
    ax.set_xlabel("Y (mm)"); ax.set_ylabel("Z (mm)")
    ax.legend(handles=[Patch(fc="#cfdbe8", label="material"), Patch(fc="tab:blue", label="arrancado Op1"), Patch(fc="tab:red", label="arrancado Op2"),
                       Patch(fc="tab:green", label="arrancado Op3"), Patch(fc="red", label="sobrecorte"), Patch(fc="orange", label="sin arrancar")],
              loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=6, fontsize=8)
    # --- Panel lateral: resumen por operación y alertas
    y = 0.99
    side.text(0, y, "Resumen por operación", fontsize=10, fontweight="bold", va="top"); y -= 0.05
    for op, r in sim.resumen.items():
        side.text(0, y, f"{NOMBRE_OP[op]}\n  {r['pasadas']} pasadas · {r['vol']:.1f} cm³ · caudal máx {r['mrr_max']:.1f} cm³/min\n"
                        f"  ae máx {r['ae_max']:.1f} mm · ap máx {r['ap_max']:.1f} mm", fontsize=8, va="top"); y -= 0.12
    side.text(0, y, f"Volumen arrancado: {sum(pa['vol'] for pa in sim.pasadas):.1f} cm³ (objetivo {sim.vol_objetivo:.1f})", fontsize=8, va="top"); y -= 0.07
    side.text(0, y, "Alertas", fontsize=10, fontweight="bold", va="top"); y -= 0.05
    marca = {"error": "[ERROR]", "aviso": "[AVISO]", "info": "[OK]"}
    for a in sim.alertas[:8]:
        txt = marca[a["nivel"]] + " " + a["texto"]
        lineas = [txt[i:i + 52] for i in range(0, len(txt), 52)]
        side.text(0, y, "\n".join(lineas), fontsize=7.5, va="top", color={"error": "#b00020", "aviso": "#b36b00", "info": "#1b7f3b"}[a["nivel"]])
        y -= 0.035 * len(lineas) + 0.02
