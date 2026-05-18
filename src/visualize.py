#!/usr/bin/env python3
"""Genera dos visualizaciones del context graph: HTML interactivo + PNG estático.

- HTML interactivo (pyvis): ``graph/visualizacion.html``.
- PNG estático (matplotlib, backend ``Agg`` para entornos sin pantalla):
  ``graph/visualizacion.png``.

Se muestra un subgrafo representativo de hasta 80 nodos (los de mayor grado),
para respetar el límite 50-100 de la rúbrica del proyecto.
"""
from __future__ import annotations

import logging
import pickle
import random
from pathlib import Path

import matplotlib

# El backend "Agg" no necesita ninguna pantalla y funciona dentro del contenedor
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (importación post-backend a propósito)
import networkx as nx  # noqa: E402
from pyvis.network import Network  # noqa: E402

# ---------------------------------------------------------------------------
# Configuración
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("visualize")

ROOT = Path("/app")
GPICKLE_FILE = ROOT / "graph" / "context_graph.gpickle"
HTML_OUT = ROOT / "graph" / "visualizacion.html"
PNG_OUT = ROOT / "graph" / "visualizacion.png"

LIMITE_NODOS = 80  # rúbrica: 50-100

COLORES_POR_TIPO: dict[str, str] = {
    "artista": "#e74c3c",
    "disco": "#3498db",
    "palo": "#9b59b6",
    "lugar": "#27ae60",
    "sello": "#f39c12",
    "premio": "#f1c40f",
    "peña": "#1abc9c",
}
COLOR_POR_DEFECTO = "#7f8c8d"


# ---------------------------------------------------------------------------
# Lógica
# ---------------------------------------------------------------------------

def subgrafo_representativo(g: nx.MultiDiGraph, limite: int) -> nx.MultiDiGraph:
    """Devuelve los ``limite`` nodos con mayor grado como vista parcial."""
    grados = sorted(g.degree, key=lambda x: x[1], reverse=True)
    nodos = [n for n, _ in grados[:limite]]
    return g.subgraph(nodos).copy()


def render_pyvis(sub: nx.MultiDiGraph, salida: Path) -> None:
    """Genera el HTML interactivo con pyvis (force-directed)."""
    net = Network(
        height="900px",
        width="100%",
        directed=True,
        notebook=False,
        cdn_resources="in_line",  # autocontenido: no depende de CDN al servir
    )
    net.force_atlas_2based()
    for nid, data in sub.nodes(data=True):
        tipo = data.get("tipo", "artista")
        net.add_node(
            nid,
            label=data.get("label", nid),
            color=COLORES_POR_TIPO.get(tipo, COLOR_POR_DEFECTO),
            title=f"{tipo}: {data.get('label', nid)}",
        )
    for u, v, data in sub.edges(data=True):
        tooltip = (
            f"fuente: {data.get('fuente','')}<br>"
            f"fecha: {data.get('fecha_extraccion','')}<br>"
            f"confianza: {data.get('confianza','')}"
        )
        net.add_edge(u, v, label=data.get("predicado", ""), title=tooltip)
    salida.parent.mkdir(parents=True, exist_ok=True)
    # ``save_graph`` escribe el HTML sin abrir el navegador. En versiones recientes
    # de pyvis ``write_html(..., open_browser=False)`` también vale; usamos
    # ``save_graph`` por compatibilidad máxima.
    net.save_graph(str(salida))
    log.info("HTML escrito en %s", salida)


def render_matplotlib(sub: nx.MultiDiGraph, salida: Path) -> None:
    """Genera un PNG estático del subgrafo con matplotlib."""
    random.seed(0)
    pos = nx.spring_layout(sub, k=0.5, iterations=80, seed=42)
    plt.figure(figsize=(18, 12))
    colores = [
        COLORES_POR_TIPO.get(d.get("tipo", "artista"), COLOR_POR_DEFECTO)
        for _, d in sub.nodes(data=True)
    ]
    nx.draw_networkx_nodes(sub, pos, node_color=colores, node_size=400, alpha=0.9)
    nx.draw_networkx_edges(sub, pos, alpha=0.3, arrowsize=8)
    etiquetas = {n: str(d.get("label", n))[:24] for n, d in sub.nodes(data=True)}
    nx.draw_networkx_labels(sub, pos, etiquetas, font_size=8)
    plt.axis("off")
    plt.tight_layout()
    plt.savefig(salida, dpi=150, bbox_inches="tight")
    plt.close()
    log.info("PNG escrito en %s", salida)


def main() -> None:
    """Carga el grafo y produce las dos visualizaciones."""
    if not GPICKLE_FILE.exists():
        log.error(
            "No existe %s. Ejecuta src/contextGraph.py primero.", GPICKLE_FILE
        )
        return
    with GPICKLE_FILE.open("rb") as fh:
        g: nx.MultiDiGraph = pickle.load(fh)
    log.info(
        "Grafo cargado: %d nodos, %d aristas",
        g.number_of_nodes(),
        g.number_of_edges(),
    )
    sub = subgrafo_representativo(g, LIMITE_NODOS)
    log.info(
        "Subgrafo representativo: %d nodos, %d aristas",
        sub.number_of_nodes(),
        sub.number_of_edges(),
    )
    render_pyvis(sub, HTML_OUT)
    render_matplotlib(sub, PNG_OUT)


if __name__ == "__main__":
    main()
