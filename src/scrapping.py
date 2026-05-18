#!/usr/bin/env python3
"""Descarga las URLs de ``urls.txt`` vía r.jina.ai y guarda Markdown en responses/.

Diseñado para ejecutarse dentro del contenedor Docker (``docker compose run --rm app
src/scrapping.py``). Las rutas absolutas apuntan a ``/app``, que es el WORKDIR del
contenedor y donde el host monta el proyecto como volumen.
"""
from __future__ import annotations

import json
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

# ---------------------------------------------------------------------------
# Configuración global
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("scrapping")

# Rutas dentro del contenedor (el repo se monta en /app)
ROOT = Path("/app")
URLS_FILE = ROOT / "urls.txt"
RESPONSES_DIR = ROOT / "responses"
INDEX_FILE = RESPONSES_DIR / "index.json"

# r.jina.ai devuelve la versión "Markdown limpia" de cualquier URL pública
JINA_PREFIX = "https://r.jina.ai/"

# Parámetros de reintento (backoff exponencial)
MAX_RETRIES = 4
BASE_BACKOFF = 2.0  # segundos
TIMEOUT = 60  # segundos por petición


# ---------------------------------------------------------------------------
# Funciones auxiliares
# ---------------------------------------------------------------------------

def leer_urls(path: Path) -> list[str]:
    """Lee URLs del fichero ignorando comentarios y líneas vacías.

    Soporta comentarios al final de la línea cuando van precedidos de " #".
    """
    if not path.exists():
        log.error("No existe %s. Revisa que urls.txt esté en la raíz del repo.", path)
        sys.exit(1)
    urls: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        linea = raw.strip()
        if not linea or linea.startswith("#"):
            continue
        if " #" in linea:
            linea = linea.split(" #", 1)[0].strip()
        urls.append(linea)
    return urls


def descargar(url: str) -> str:
    """Descarga la versión Markdown de la URL vía r.jina.ai con reintentos.

    Lanza ``RuntimeError`` si tras MAX_RETRIES sigue fallando.
    """
    destino = JINA_PREFIX + url
    for intento in range(1, MAX_RETRIES + 1):
        try:
            log.info("GET %s (intento %d/%d)", destino, intento, MAX_RETRIES)
            resp = requests.get(
                destino,
                timeout=TIMEOUT,
                headers={"Accept": "text/markdown", "User-Agent": "contextGraph/0.1"},
            )
            resp.raise_for_status()
            return resp.text
        except requests.RequestException as exc:
            espera = BASE_BACKOFF ** intento
            log.warning("Fallo (%s). Reintentando en %.1fs", exc, espera)
            time.sleep(espera)
    raise RuntimeError(f"No se pudo descargar {url} tras {MAX_RETRIES} intentos")


# ---------------------------------------------------------------------------
# Punto de entrada
# ---------------------------------------------------------------------------

def main() -> None:
    """Ejecuta el scraping completo: descarga, guarda y construye el índice."""
    RESPONSES_DIR.mkdir(parents=True, exist_ok=True)
    urls = leer_urls(URLS_FILE)
    if not urls:
        log.warning("No hay URLs en %s; nada que hacer.", URLS_FILE)
        return

    indice: list[dict[str, object]] = []
    for n, url in enumerate(urls, start=1):
        try:
            md = descargar(url)
        except RuntimeError as exc:
            log.error("Saltando %s: %s", url, exc)
            continue
        fichero = RESPONSES_DIR / f"response{n}.md"
        fichero.write_text(md, encoding="utf-8")
        indice.append(
            {
                "n": n,
                "url": url,
                "fichero": fichero.name,
                "fecha_descarga": datetime.now(timezone.utc).isoformat(),
                "bytes": len(md),
            }
        )
        log.info("Guardado %s (%d bytes)", fichero, len(md))

    INDEX_FILE.write_text(
        json.dumps(indice, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    log.info("Índice escrito en %s con %d entradas", INDEX_FILE, len(indice))


if __name__ == "__main__":
    main()
