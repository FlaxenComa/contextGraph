#!/usr/bin/env python3
"""CLI de consulta al context graph con citación obligatoria de fuentes.

Uso:
    docker compose run --rm app src/ask.py "¿pregunta?"

Estrategia:
    1) Encuentra nodos relevantes por coincidencia textual con tokens de la
       pregunta (TODO: complementar/sustituir con embeddings semánticos).
    2) Expande un subgrafo a radio configurable alrededor de esas semillas.
    3) Serializa el subgrafo como JSON compacto y se lo entrega al LLM junto
       con la pregunta y las reglas: citar fuente + fecha, o responder
       "No tengo contexto suficiente para responder esto".
"""
from __future__ import annotations

import json
import logging
import os
import pickle
import sys
from pathlib import Path
from typing import Any

import networkx as nx
import requests
from unidecode import unidecode

try:  # pragma: no cover
    import tomllib  # type: ignore[attr-defined]
except ImportError:  # pragma: no cover
    import tomli as tomllib  # type: ignore[no-redef]

# ---------------------------------------------------------------------------
# Configuración
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("ask")

ROOT = Path("/app")
SECRETS_FILE = ROOT / "secrets.toml"
GPICKLE_FILE = ROOT / "graph" / "context_graph.gpickle"

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
MODELO_POR_DEFECTO = "meta-llama/llama-3.3-70b-instruct:free"
TIMEOUT = 180

# Tamaño máximo del subgrafo enviado al modelo y profundidad de expansión
MAX_NODOS_CONTEXTO = 80
PROFUNDIDAD_VECINOS = 2
MAX_SEMILLAS = 10

# Tokens muy comunes que no aportan a la búsqueda
STOPWORDS = {
    "que", "qu", "para", "como", "con", "los", "las", "del", "por", "una",
    "uno", "este", "esta", "esto", "esos", "esas", "fueron", "donde", "cuando",
    "cuales", "quien", "quienes", "anos", "ano", "tien", "tienen", "tiene",
    "han", "ha", "haber", "sido", "sobre", "entre", "tras", "desde", "hasta",
    "muy", "mas", "menos", "aqui", "alli", "alla", "porque", "pero", "ese",
}

RESPUESTA_INSUFICIENTE = "No tengo contexto suficiente para responder esto"

PROMPT_SISTEMA = """Eres un asistente experto en flamenco que responde EXCLUSIVAMENTE
con base en el SUBGRAFO de contexto que se te entrega como JSON.

Reglas obligatorias (no negociables):
1. Cada hecho que utilices DEBE citarse con su fuente (URL) y su fecha de extracción
   tal y como aparecen en las aristas del subgrafo.
2. Si el subgrafo NO contiene evidencia suficiente para responder, responde
   exactamente con esta cadena literal (sin nada más):
       No tengo contexto suficiente para responder esto
3. No inventes datos, no completes con conocimiento general, no parafrasees fuentes
   que no estén en el subgrafo. Solo el subgrafo.
4. Cuando uses una relación, transcríbela como:
       SUJETO --predicado--> OBJETO   (fuente: URL, fecha: AAAA-MM-DD)
5. Estructura de la respuesta:
   - Primero, respuesta en lenguaje natural breve.
   - Después, una sección "Aristas usadas:" con la lista de relaciones citadas.
"""


# ---------------------------------------------------------------------------
# Configuración / grafo
# ---------------------------------------------------------------------------

def cargar_config() -> dict[str, str]:
    """Lee ``secrets.toml`` aplicando overrides por variable de entorno."""
    if not SECRETS_FILE.exists():
        log.error("Falta %s.", SECRETS_FILE)
        sys.exit(1)
    with SECRETS_FILE.open("rb") as fh:
        data = tomllib.load(fh)
    seccion = data.get("openrouter", {})
    cfg = {
        "api_key": str(seccion.get("api_key", "")),
        "model": str(seccion.get("model", MODELO_POR_DEFECTO)),
    }
    if env_key := os.environ.get("OPENROUTER_API_KEY"):
        cfg["api_key"] = env_key
    if env_model := os.environ.get("OPENROUTER_MODEL"):
        cfg["model"] = env_model
    if not cfg["api_key"] or cfg["api_key"] == "TU_API_KEY":
        log.error("API key de OpenRouter no configurada.")
        sys.exit(1)
    return cfg


def cargar_grafo() -> nx.MultiDiGraph:
    """Carga el ``MultiDiGraph`` serializado en pickle."""
    if not GPICKLE_FILE.exists():
        log.error("No existe %s. Ejecuta src/contextGraph.py primero.", GPICKLE_FILE)
        sys.exit(1)
    with GPICKLE_FILE.open("rb") as fh:
        g = pickle.load(fh)
    log.info(
        "Grafo cargado: %d nodos, %d aristas",
        g.number_of_nodes(),
        g.number_of_edges(),
    )
    return g


# ---------------------------------------------------------------------------
# Recuperación de subgrafo relevante
# ---------------------------------------------------------------------------

def tokenizar(consulta: str) -> list[str]:
    """Tokeniza la consulta: minúsculas, sin tildes, sin stopwords y palabras > 3 chars."""
    limpio = unidecode(consulta).lower()
    limpio = limpio.replace("¿", " ").replace("?", " ").replace("¡", " ").replace("!", " ")
    crudos = [t.strip(".,;:()\"'") for t in limpio.split()]
    return [t for t in crudos if len(t) > 3 and t not in STOPWORDS]


def buscar_nodos_relevantes(g: nx.MultiDiGraph, consulta: str) -> list[str]:
    """Busca nodos cuyo label o id casen con tokens de la consulta.

    TODO: sustituir/complementar con embeddings semánticos (p. ej.
    sentence-transformers + FAISS o ChromaDB) para captar paráfrasis y
    sinónimos. Por ahora, coincidencia exacta de tokens.
    """
    tokens = tokenizar(consulta)
    if not tokens:
        return []
    candidatos: list[tuple[int, str]] = []
    for nid, data in g.nodes(data=True):
        label_norm = unidecode(str(data.get("label", nid))).lower()
        puntos = sum(1 for tok in tokens if tok in label_norm or tok in nid)
        if puntos > 0:
            candidatos.append((puntos, nid))
    candidatos.sort(reverse=True)
    return [nid for _, nid in candidatos[:MAX_SEMILLAS]]


def expandir_subgrafo(
    g: nx.MultiDiGraph, semillas: list[str], radio: int
) -> nx.MultiDiGraph:
    """Crece un subgrafo a partir de las semillas hasta el radio indicado."""
    nodos: set[str] = set(semillas)
    frontera: set[str] = set(semillas)
    for _ in range(radio):
        nueva: set[str] = set()
        for nodo in frontera:
            nueva.update(g.successors(nodo))
            nueva.update(g.predecessors(nodo))
        frontera = nueva - nodos
        nodos |= frontera
        if len(nodos) >= MAX_NODOS_CONTEXTO:
            break
    # Tope duro de nodos para no saturar el prompt
    if len(nodos) > MAX_NODOS_CONTEXTO:
        # Conservamos las semillas y rellenamos con los nodos de mayor grado del subgrafo
        completo = g.subgraph(nodos).copy()
        ordenados = sorted(
            completo.nodes(),
            key=lambda n: completo.degree(n),
            reverse=True,
        )
        prioridad = list(dict.fromkeys(semillas + ordenados))[:MAX_NODOS_CONTEXTO]
        return g.subgraph(prioridad).copy()
    return g.subgraph(nodos).copy()


# ---------------------------------------------------------------------------
# Serialización y llamada al modelo
# ---------------------------------------------------------------------------

def serializar_subgrafo(sub: nx.MultiDiGraph) -> str:
    """Convierte el subgrafo en JSON compacto para el prompt."""
    nodos = [
        {"id": n, "label": d.get("label", n), "tipo": d.get("tipo", "")}
        for n, d in sub.nodes(data=True)
    ]
    aristas = [
        {
            "sujeto": u,
            "predicado": d.get("predicado", ""),
            "objeto": v,
            "fuente": d.get("fuente", ""),
            "fecha_extraccion": d.get("fecha_extraccion", ""),
            "valido_desde": d.get("valido_desde"),
            "valido_hasta": d.get("valido_hasta"),
            "confianza": d.get("confianza"),
        }
        for u, v, d in sub.edges(data=True)
    ]
    return json.dumps({"nodos": nodos, "aristas": aristas}, ensure_ascii=False, indent=2)


def llamar_modelo(cfg: dict[str, str], pregunta: str, contexto: str) -> str:
    """Envía la pregunta y el subgrafo serializado al LLM con reintentos.

    Los modelos gratuitos de OpenRouter devuelven 429 (rate limit) o
    ``content: null`` cuando el proveedor está saturado. Reintentamos hasta
    3 veces con backoff agresivo en 429.
    """
    import time

    headers = {
        "Authorization": f"Bearer {cfg['api_key']}",
        "Content-Type": "application/json",
        "X-Title": "contextGraph-flamenco",
    }
    user_msg = f"PREGUNTA: {pregunta}\n\nSUBGRAFO (JSON):\n{contexto}"
    payload = {
        "model": cfg["model"],
        "messages": [
            {"role": "system", "content": PROMPT_SISTEMA},
            {"role": "user", "content": user_msg},
        ],
        "temperature": 0.0,
        "max_tokens": 4000,
    }
    ultima_excepcion: Exception | None = None
    for intento in range(1, 4):
        try:
            resp = requests.post(
                OPENROUTER_URL, headers=headers, json=payload, timeout=TIMEOUT
            )
            if resp.status_code == 429:
                raise RuntimeError("429 rate limit")
            resp.raise_for_status()
            data = resp.json()
            choices = data.get("choices") or []
            if not choices:
                raise RuntimeError(f"Respuesta sin 'choices': {data}")
            contenido = choices[0].get("message", {}).get("content")
            if contenido and contenido.strip():
                return contenido
            raise RuntimeError(
                f"Contenido vacío del modelo (finish_reason={choices[0].get('finish_reason')})"
            )
        except (requests.RequestException, RuntimeError) as exc:
            ultima_excepcion = exc
            es_rate_limit = "429" in str(exc)
            espera = (20.0 * intento) if es_rate_limit else (2.0 * intento)
            log.warning(
                "Llamada al modelo falló (%s). Reintento %d/3 en %.1fs",
                exc, intento, espera,
            )
            time.sleep(espera)
    raise RuntimeError(f"Fallo al llamar al modelo tras 3 intentos: {ultima_excepcion}")


def imprimir_aristas(sub: nx.MultiDiGraph) -> None:
    """Imprime las aristas del subgrafo con su procedencia completa."""
    print("\n--- Aristas del subgrafo (procedencia completa) ---")
    for u, v, d in sub.edges(data=True):
        print(
            f"  {u} --{d.get('predicado','')}--> {v} "
            f"| fuente={d.get('fuente','')} "
            f"fecha={d.get('fecha_extraccion','')} "
            f"valido_desde={d.get('valido_desde')} "
            f"valido_hasta={d.get('valido_hasta')} "
            f"confianza={d.get('confianza')}"
        )


# ---------------------------------------------------------------------------
# Punto de entrada
# ---------------------------------------------------------------------------

def main() -> None:
    """Punto de entrada CLI."""
    if len(sys.argv) < 2:
        print('Uso: ask.py "pregunta"')
        sys.exit(2)
    pregunta = " ".join(sys.argv[1:]).strip()
    cfg = cargar_config()
    g = cargar_grafo()

    semillas = buscar_nodos_relevantes(g, pregunta)
    if not semillas:
        log.warning("La búsqueda textual no encontró ningún nodo relevante.")
        print(RESPUESTA_INSUFICIENTE)
        return

    sub = expandir_subgrafo(g, semillas, PROFUNDIDAD_VECINOS)
    log.info(
        "Subgrafo enviado al LLM: %d nodos, %d aristas (semillas=%s)",
        sub.number_of_nodes(),
        sub.number_of_edges(),
        semillas[:5],
    )
    contexto = serializar_subgrafo(sub)

    try:
        respuesta = llamar_modelo(cfg, pregunta, contexto)
        print("\n=== Respuesta ===\n")
        print(respuesta)
    except RuntimeError as exc:
        log.error("No se pudo obtener respuesta del LLM: %s", exc)
        print(
            "\n[No se pudo contactar con el LLM tras reintentos. "
            "Mostrando solo el subgrafo recuperado del grafo de contexto.]"
        )
    imprimir_aristas(sub)


if __name__ == "__main__":
    main()
