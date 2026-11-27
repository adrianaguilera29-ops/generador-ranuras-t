"""Montaje de la pieza y de las herramientas: portaherramientas, voladizos, mordazas y máquina.

Estos datos NO cambian la macro (con G54 y los offsets H la macro funciona igual); solo se usan para la
simulación del arranque, la revisión de colisiones y la hoja de proceso.
"""
from . import datos
from .config import DEFECTOS


def voladizo_sugerido(H):
    """Voladizo sugerido: longitud desde la punta de la herramienta hasta la cara del portaherramientas = H + margen."""
    return float(H) + DEFECTOS["voladizo_extra"]


def nombres_portaherramientas():
    return [n for n, _d, _l in datos.PORTAHERRAMIENTAS]


def contexto(holder_nombre, vol, usar_mordazas=True, mordaza_ancho=None, mordaza_sobresale=None, maquina=None):
    """Arma el contexto de la simulación.
    vol: {1: mm, 2: mm, 3: mm} voladizo de cada herramienta. Si el portaherramientas no existe, se usa el primero."""
    ph = {n: (d, l) for n, d, l in datos.PORTAHERRAMIENTAS}
    if holder_nombre not in ph:
        holder_nombre = nombres_portaherramientas()[0]
    d, l = ph[holder_nombre]
    return dict(holder=dict(nombre=holder_nombre, D=d, L=l), vol=dict(vol),
                mordazas=dict(ancho=mordaza_ancho if mordaza_ancho is not None else DEFECTOS["mordaza_ancho"],
                              sobresale=mordaza_sobresale if mordaza_sobresale is not None else DEFECTOS["mordaza_sobresale"]) if usar_mordazas else None,
                maquina=dict(maquina) if maquina else dict(datos.MAQUINA))
