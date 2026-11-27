"""Controles auxiliares de la ventana: panel desplazable, lista con valores y campo numérico con rango."""
import tkinter as tk
from tkinter import ttk


class PanelDesplazable(ttk.Frame):
    """Marco con barras de desplazamiento: el contenido va en `.interior`."""

    def __init__(self, padre):
        super().__init__(padre)
        self.canvas = tk.Canvas(self, highlightthickness=0)
        vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        hsb = ttk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        vsb.pack(side="right", fill="y"); hsb.pack(side="bottom", fill="x")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.interior = ttk.Frame(self.canvas)
        self.canvas.create_window((0, 0), window=self.interior, anchor="nw")
        self.interior.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Enter>", lambda e: self.canvas.bind_all("<MouseWheel>", self._rueda))
        self.canvas.bind("<Leave>", lambda e: self.canvas.unbind_all("<MouseWheel>"))

    def _rueda(self, e):
        self.canvas.yview_scroll(int(-e.delta / 120), "units")


class Lista:
    """Etiqueta + lista desplegable de solo lectura. Cada opción es (texto, valor); `.valor` devuelve el valor."""

    def __init__(self, padre, texto, fila, cmd=None, ancho=40):
        ttk.Label(padre, text=texto).grid(row=fila, column=0, sticky="w", padx=4, pady=2)
        self.var = tk.StringVar()
        self.cb = ttk.Combobox(padre, textvariable=self.var, state="readonly", width=ancho)
        self.cb.grid(row=fila, column=1, sticky="we", padx=4, pady=2)
        self.items = []
        self.cmd = cmd
        self.cb.bind("<<ComboboxSelected>>", lambda e: self.cmd(self) if self.cmd else None)

    @property
    def valor(self):
        i = self.cb.current()
        return self.items[i][1] if 0 <= i < len(self.items) else None

    def valores(self):
        return [v for _, v in self.items]

    def opciones(self, items, vacio="-", conservar=True):
        """Cambia las opciones. Con conservar=True mantiene la selección previa si sigue siendo válida."""
        previo = self.valor
        self.items = list(items) if items else [(vacio, None)]
        self.cb["values"] = [t for t, _ in self.items]
        vals = self.valores()
        self.poner(previo if (conservar and previo in vals) else vals[0])

    def poner(self, valor):
        """Selecciona el valor (sin disparar eventos). Devuelve False si no está entre las opciones."""
        vals = self.valores()
        if valor in vals:
            self.cb.current(vals.index(valor))
            return True
        return False


class Campo:
    """Etiqueta + campo numérico con rango. Los eventos solo ocurren cuando el USUARIO confirma un valor nuevo
    (Enter, flechas o al salir del campo). `.poner()` y `.rango()` no disparan eventos."""

    def __init__(self, padre, texto, fila, valor, lo, hi, paso=1.0, dec=1, cmd=None):
        self.lo, self.hi, self.dec, self.cmd = float(lo), float(hi), dec, cmd
        ttk.Label(padre, text=texto).grid(row=fila, column=0, sticky="w", padx=4, pady=2)
        self.var = tk.StringVar()
        self.sb = ttk.Spinbox(padre, textvariable=self.var, from_=lo, to=hi, increment=paso, width=12, command=self._confirmar)
        self.sb.grid(row=fila, column=1, sticky="w", padx=4, pady=2)
        self.sb.bind("<Return>", self._confirmar)
        self.sb.bind("<FocusOut>", self._confirmar)
        self._valor = None
        self.poner(valor)

    def _fmt(self, v):
        return f"{v:.{self.dec}f}"

    @property
    def valor(self):
        return self._valor

    @property
    def entero(self):
        return int(round(self._valor))

    def poner(self, v):
        v = min(max(float(v), self.lo), self.hi)
        self._valor = v
        self.var.set(self._fmt(v))

    def rango(self, lo, hi):
        """Cambia el rango permitido (y ajusta el valor actual a él)."""
        self.lo, self.hi = float(lo), float(hi)
        self.sb.configure(from_=lo, to=hi)
        self.poner(self._valor)

    def _confirmar(self, *_):
        try:
            v = float(self.var.get().replace(",", "."))
        except ValueError:
            v = self._valor
        v = min(max(v, self.lo), self.hi)
        self.var.set(self._fmt(v))
        if abs(v - self._valor) > 1e-12:
            self._valor = v
            if self.cmd:
                self.cmd(self)


def caja(padre, titulo, fila=None, col=None):
    """Recuadro con título (LabelFrame) listo para poner filas de controles."""
    f = ttk.LabelFrame(padre, text=titulo)
    f.columnconfigure(1, weight=1)
    if fila is None:
        f.pack(fill="x", padx=6, pady=5)
    return f
