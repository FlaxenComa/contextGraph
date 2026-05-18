#!/usr/bin/env python3
"""Construye un ``MultiDiGraph`` con todos los triplets normalizados.

- Cada nodo lleva ``label`` (texto legible) y ``tipo`` (inferido heurísticamente:
  artista, disco, palo, lugar, sello, premio, peña).
- Cada arista conserva TODOS los metadatos del triplet: predicado, fuente,
  fecha_extraccion, valido_desde, valido_hasta, confianza, fichero de origen.
- Serializa a ``.gpickle`` (binario, conserva tipos Python) y a ``.graphml``
  (intercambiable con Gephi, yEd, etc.).
"""
from __future__ import annotations

import json
import logging
import pickle
import re
from pathlib import Path
from typing import Any

import networkx as nx

# ---------------------------------------------------------------------------
# Configuración
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("contextGraph")

ROOT = Path("/app")
TRIPLETS_DIR = ROOT / "triplets"
GRAPH_DIR = ROOT / "graph"
GPICKLE_FILE = GRAPH_DIR / "context_graph.gpickle"
GRAPHML_FILE = GRAPH_DIR / "context_graph.graphml"


# Heurísticas de inferencia de tipo a partir de patrones en el label
# (se aplica si el predicado entrante no aporta información clara).
PATRONES_TIPO: list[tuple[str, re.Pattern[str]]] = [
    (
        "palo",
        re.compile(
            r"\b(buler[ií]as?|sole[aá]|seguiriya|alegr[ií]as?|fandangos?|tangos?|"
            r"tanguillos?|rumba|tient[oa]s?|martinete|canti[ñn]as|farruca|granaina|"
            r"taranta|mineras?|peteneras?|sevillanas?)\b",
            re.I,
        ),
    ),
    (
        "disco",
        re.compile(
            r"(\b[áa]lbum\b|\bdisco\b|leyenda del tiempo|como el agua|potro de rabia|"
            r"caja de m[úu]sica|sole[aá] por buler[ií]as|castillo de arena|"
            r"calle real|son tus ojos)",
            re.I,
        ),
    ),
    ("premio", re.compile(r"(grammy|premio|llave de oro|medalla|galard[oó]n)", re.I)),
    (
        "sello",
        re.compile(
            r"(philips|polygram|universal music|emi|sony|warner|nuevos medios|"
            r"\brecord(s|ings)?\b|\bsello\b|discos\s+\w+)",
            re.I,
        ),
    ),
    ("peña", re.compile(r"pe[ñn]a\s+flamenca", re.I)),
    (
        "lugar",
        re.compile(
            r"(san fernando|c[áa]diz|sevilla|jerez|madrid|isla de le[oó]n|"
            r"barrio|provincia|comunidad|espa[ñn]a|andaluc[ií]a)",
            re.I,
        ),
    ),
]

# Predicados que delatan el tipo del objeto destino
PREDICADO_A_TIPO_OBJETO: dict[str, str] = {
    "nacio_en": "lugar",
    "fallecio_en": "lugar",
    "vivio_en": "lugar",
    "reside_en": "lugar",
    "grabo_disco": "disco",
    "publico_disco": "disco",
    "produjo_disco": "disco",
    "produjo": "disco",
    "fichado_por": "sello",
    "publicado_por": "sello",
    "editado_por": "sello",
    "recibio_premio": "premio",
    "gano_premio": "premio",
    "interpreta_palo": "palo",
    "canto_por": "palo",
}


# ---------------------------------------------------------------------------
# Lógica
# ---------------------------------------------------------------------------

def inferir_tipo(label: str, predicado_entrante: str | None = None) -> str:
    """Adivina el tipo de un nodo. Tipo por defecto: ``artista``."""
    if predicado_entrante and predicado_entrante in PREDICADO_A_TIPO_OBJETO:
        return PREDICADO_A_TIPO_OBJETO[predicado_entrante]
    for tipo, patron in PATRONES_TIPO:
        if patron.search(label):
            return tipo
    return "artista"


def cargar_triplets() -> list[dict[str, Any]]:
    """Lee todos los ficheros ``triplets/triplets_*.json`` y los concatena."""
    ficheros = sorted(TRIPLETS_DIR.glob("triplets_*.json"))
    todos: list[dict[str, Any]] = []
    for path in ficheros:
        try:
            datos = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            log.warning("JSON inválido en %s: %s", path.name, exc)
            continue
        if not isinstance(datos, list):
            log.warning("%s no es un array JSON. Salto.", path.name)
            continue
        for t in datos:
            if not isinstance(t, dict):
                continue
            t["_fichero"] = path.name
            todos.append(t)
    log.info("Cargados %d triplets desde %d ficheros", len(todos), len(ficheros))
    return todos


def construir_grafo(triplets: list[dict[str, Any]]) -> nx.MultiDiGraph:
    """Construye el ``MultiDiGraph`` preservando todos los metadatos en aristas."""
    g: nx.MultiDiGraph = nx.MultiDiGraph()
    for t in triplets:
        sid = t.get("sujeto_id") or ""
        oid = t.get("objeto_id") or ""
        pred = t.get("predicado", "")
        if not sid or not oid or not pred:
            continue
        s_label = t.get("sujeto_label") or t.get("sujeto") or sid
        o_label = t.get("objeto_label") or t.get("objeto") or oid
        if sid not in g:
            g.add_node(sid, label=s_label, tipo=inferir_tipo(s_label))
        if oid not in g:
            g.add_node(oid, label=o_label, tipo=inferir_tipo(o_label, pred))
        g.add_edge(
            sid,
            oid,
            predicado=pred,
            fuente=t.get("fuente", ""),
            fecha_extraccion=t.get("fecha_extraccion", ""),
            valido_desde=t.get("valido_desde"),
            valido_hasta=t.get("valido_hasta"),
            confianza=float(t.get("confianza", 0.5)),
            origen_fichero=t.get("_fichero", ""),
        )
    log.info(
        "Grafo construido: %d nodos, %d aristas",
        g.number_of_nodes(),
        g.number_of_edges(),
    )
    return g


def serializar(g: nx.MultiDiGraph) -> None:
    """Guarda el grafo en ``.gpickle`` y ``.graphml``.

    GraphML no admite valores ``None`` ni ``dict``/``list`` en atributos, así que
    los reemplazamos por cadena vacía antes de exportar.
    """
    GRAPH_DIR.mkdir(parents=True, exist_ok=True)
    with GPICKLE_FILE.open("wb") as fh:
        pickle.dump(g, fh)
    log.info("Guardado %s", GPICKLE_FILE)

    g2 = g.copy()
    for _, _, data in g2.edges(data=True):
        for k, v in list(data.items()):
            if v is None:
                data[k] = ""
    for _, data in g2.nodes(data=True):
        for k, v in list(data.items()):
            if v is None:
                data[k] = ""
    nx.write_graphml(g2, GRAPHML_FILE)
    log.info("Guardado %s", GRAPHML_FILE)


def main() -> None:
    """Construye el grafo a partir de los triplets disponibles."""
    triplets = cargar_triplets()
    if not triplets:
        log.error(
            "No hay triplets en %s. Ejecuta src/obtainTriplets.py primero.",
            TRIPLETS_DIR,
        )
        return
    g = construir_grafo(triplets)
    serializar(g)


if __name__ == "__main__":
    main()
