#!/usr/bin/env python3
"""Extrae triplets con metadatos llamando al LLM vía OpenRouter.

Para cada documento descargado en ``responses/`` invoca al modelo y le pide un
array JSON con triplets (sujeto, predicado, objeto, fuente, fecha_extraccion,
valido_desde, valido_hasta, confianza). Si el JSON viene roto, reintenta una
vez pidiéndole al modelo que lo corrija.
"""
from __future__ import annotations

import json
import logging
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from unidecode import unidecode

# tomllib es estándar desde Python 3.11; mantenemos fallback a tomli por si se
# usa una imagen base más antigua en el futuro.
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
log = logging.getLogger("obtainTriplets")

ROOT = Path("/app")
SECRETS_FILE = ROOT / "secrets.toml"
RESPONSES_DIR = ROOT / "responses"
TRIPLETS_DIR = ROOT / "triplets"
INDEX_FILE = RESPONSES_DIR / "index.json"

# Modelo por defecto. Para cambiarlo: editar secrets.toml o exportar
# la variable de entorno OPENROUTER_MODEL.
MODELO_POR_DEFECTO = "nvidia/nemotron-3-super-120b-a12b:free"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
TIMEOUT = 180  # algunos modelos tardan en documentos largos

# Prompt de sistema: estricto con el formato para minimizar parseo defensivo.
PROMPT_SISTEMA = """Eres un extractor experto de conocimiento sobre flamenco.

Tu única tarea es leer el documento Markdown que se te entrega y devolver un
ARRAY JSON con triplets sobre el dominio. NO escribas texto antes ni después,
NO uses bloques ``` ni envolturas. Solo el array.

Esquema EXACTO de cada elemento del array:
{
  "sujeto":           string,           // entidad fuente (ej. "Camarón de la Isla")
  "predicado":        string,           // relación en minúsculas con guiones bajos
                                        // (ej. "colaboro_con", "grabo_disco", "nacio_en")
  "objeto":           string,           // entidad o literal destino
  "fuente":           string,           // URL exacta del documento original
  "fecha_extraccion": string,           // ISO-8601, fecha de hoy
  "valido_desde":     string|null,      // ISO-8601 si el hecho tiene inicio (opcional)
  "valido_hasta":     string|null,      // ISO-8601 si dejó de ser válido (opcional)
  "confianza":        number            // 0..1
}

Reglas estrictas:
- NO inventes hechos. Si no aparece en el texto, no lo incluyas.
- Prioriza relaciones útiles para un grafo: nacimientos, fallecimientos,
  lugares de nacimiento/fallecimiento, colaboraciones (cantaor<->guitarrista),
  producciones (productor<->disco), discos (artista<->disco), palos del flamenco
  interpretados, sellos discográficos, premios recibidos.
- Usa nombres canónicos completos ("Camarón de la Isla", no "Camarón").
- En caso de duda sobre la confianza, usa valores conservadores (0.5-0.7).
- Devuelve solo el array JSON, sin envoltorios ni explicaciones.
"""


# ---------------------------------------------------------------------------
# Configuración y llamada al modelo
# ---------------------------------------------------------------------------

def cargar_config() -> dict[str, str]:
    """Lee ``secrets.toml`` y aplica overrides de variables de entorno."""
    if not SECRETS_FILE.exists():
        log.error(
            "Falta %s. Copia secrets_template.toml a secrets.toml y rellena la api_key.",
            SECRETS_FILE,
        )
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
        log.error(
            "OPENROUTER_API_KEY no configurada (ni en secrets.toml ni como variable de entorno)."
        )
        sys.exit(1)
    log.info("Modelo a usar: %s", cfg["model"])
    return cfg


def llamar_modelo(cfg: dict[str, str], mensajes: list[dict[str, str]]) -> str:
    """Envía mensajes al endpoint de OpenRouter y devuelve el contenido textual.

    Los modelos gratuitos a veces devuelven ``content: null`` o cadena vacía
    cuando el proveedor está saturado. Reintentamos hasta 3 veces con backoff
    antes de propagar la excepción al bucle del documento.
    """
    headers = {
        "Authorization": f"Bearer {cfg['api_key']}",
        "Content-Type": "application/json",
        "X-Title": "contextGraph-flamenco",
    }
    payload = {
        "model": cfg["model"],
        "messages": mensajes,
        "temperature": 0.0,
        # Topamos la respuesta para que no se trunque a medio JSON (free tier suele
        # capar a 2k-4k por defecto). 8000 cabe holgadamente en cualquier modelo free.
        "max_tokens": 8000,
    }
    ultima_excepcion: Exception | None = None
    for intento in range(1, 4):
        try:
            resp = requests.post(
                OPENROUTER_URL, headers=headers, json=payload, timeout=TIMEOUT
            )
            # 429 (rate limit) merece una espera mayor antes de reintentar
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
            # Backoff agresivo para 429: 15s, 30s, 60s. Resto: 2s, 4s, 6s.
            es_rate_limit = "429" in str(exc)
            espera = (15.0 * intento) if es_rate_limit else (2.0 * intento)
            log.warning("Llamada al modelo falló (%s). Reintento %d/3 en %.1fs", exc, intento, espera)
            time.sleep(espera)
    raise RuntimeError(f"Fallo al llamar al modelo tras 3 intentos: {ultima_excepcion}")


# ---------------------------------------------------------------------------
# Parseo y normalización
# ---------------------------------------------------------------------------

_RE_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", flags=re.MULTILINE)


def extraer_array_json(texto: str) -> list[dict[str, Any]]:
    """Busca el primer array JSON en el texto y lo parsea.

    Tolera bloques ``` que algunos modelos siguen añadiendo aunque se les pida
    lo contrario. Devuelve la lista parseada o lanza ``ValueError``.
    """
    limpio = _RE_FENCE.sub("", texto.strip())
    inicio = limpio.find("[")
    fin = limpio.rfind("]")
    if inicio == -1 or fin == -1 or fin <= inicio:
        raise ValueError("No se encontró un array JSON en la respuesta del modelo")
    return json.loads(limpio[inicio : fin + 1])


def normalizar_id(nombre: str) -> str:
    """Convierte un nombre legible en un id estable (minúsculas, sin tildes)."""
    base = unidecode(nombre).lower().strip()
    base = re.sub(r"[^a-z0-9]+", "_", base)
    return base.strip("_") or "desconocido"


def normalizar_triplet(t: dict[str, Any], fuente_url: str) -> dict[str, Any] | None:
    """Valida campos obligatorios y enriquece con ids normalizados."""
    requeridos = ("sujeto", "predicado", "objeto")
    if not all(k in t and isinstance(t[k], str) and t[k].strip() for k in requeridos):
        return None
    t.setdefault("fuente", fuente_url)
    t.setdefault("fecha_extraccion", datetime.now(timezone.utc).date().isoformat())
    t.setdefault("valido_desde", None)
    t.setdefault("valido_hasta", None)
    try:
        t["confianza"] = float(t.get("confianza", 0.5))
    except (TypeError, ValueError):
        t["confianza"] = 0.5
    # Mantener el label legible aparte del id normalizado
    t["sujeto_label"] = t["sujeto"].strip()
    t["objeto_label"] = t["objeto"].strip()
    t["sujeto_id"] = normalizar_id(t["sujeto"])
    t["objeto_id"] = normalizar_id(t["objeto"])
    t["predicado"] = normalizar_id(t["predicado"])
    return t


# ---------------------------------------------------------------------------
# Procesamiento por documento
# ---------------------------------------------------------------------------

def procesar_documento(
    cfg: dict[str, str], path_md: Path, fuente_url: str
) -> list[dict[str, Any]]:
    """Pide triplets al LLM, los parsea y los normaliza. Reintenta si rompe el JSON."""
    contenido = path_md.read_text(encoding="utf-8")
    mensajes: list[dict[str, str]] = [
        {"role": "system", "content": PROMPT_SISTEMA},
        {"role": "user", "content": f"FUENTE: {fuente_url}\n\n{contenido}"},
    ]
    bruto = llamar_modelo(cfg, mensajes)
    try:
        crudos = extraer_array_json(bruto)
    except (ValueError, json.JSONDecodeError) as exc:
        log.warning(
            "JSON inválido en %s (%s). Pido corrección al modelo (una vez).",
            path_md.name,
            exc,
        )
        mensajes.append({"role": "assistant", "content": bruto})
        mensajes.append(
            {
                "role": "user",
                "content": (
                    "Tu respuesta anterior no es JSON válido. Devuelve SOLO el array JSON "
                    "corregido, sin texto adicional, sin bloques ``` y sin explicaciones."
                ),
            }
        )
        bruto = llamar_modelo(cfg, mensajes)
        crudos = extraer_array_json(bruto)

    salida: list[dict[str, Any]] = []
    for t in crudos:
        if not isinstance(t, dict):
            continue
        norm = normalizar_triplet(t, fuente_url)
        if norm is not None:
            salida.append(norm)
    return salida


# ---------------------------------------------------------------------------
# Punto de entrada
# ---------------------------------------------------------------------------

def main() -> None:
    """Recorre el índice de responses/ y produce ``triplets/triplets_N.json``."""
    cfg = cargar_config()
    TRIPLETS_DIR.mkdir(parents=True, exist_ok=True)
    if not INDEX_FILE.exists():
        log.error("No existe %s. Ejecuta src/scrapping.py primero.", INDEX_FILE)
        sys.exit(1)
    indice = json.loads(INDEX_FILE.read_text(encoding="utf-8"))

    for entrada in indice:
        n = entrada["n"]
        url = entrada["url"]
        md_path = RESPONSES_DIR / entrada["fichero"]
        salida_path = TRIPLETS_DIR / f"triplets_{n}.json"
        if salida_path.exists():
            log.info("[%d] %s ya existe; salto.", n, salida_path.name)
            continue
        if not md_path.exists():
            log.warning("[%d] No existe %s; salto.", n, md_path)
            continue
        log.info("[%d] Extrayendo triplets de %s", n, md_path.name)
        try:
            triplets = procesar_documento(cfg, md_path, url)
            salida_path.write_text(
                json.dumps(triplets, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            log.info("[%d] %d triplets -> %s", n, len(triplets), salida_path.name)
        except Exception as exc:  # noqa: BLE001 - queremos no interrumpir el lote
            log.error("[%d] Falló la extracción: %s", n, exc)
        finally:
            # Pausa entre docs (en éxito y fallo) para no saturar el rate-limit
            # del tier gratuito de OpenRouter.
            time.sleep(3.0)


if __name__ == "__main__":
    main()
