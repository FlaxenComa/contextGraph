# Informe — Proyecto 8: Context Graph del flamenco con epicentro en San Fernando

> Memoria final del proyecto. Datos de la última ejecución completa:
> 11 documentos scrapeados, 193 triplets extraídos, **170 nodos y 193
> aristas** en el grafo. Modelo de extracción y consulta:
> `openai/gpt-oss-120b:free` (OpenRouter, `temperature=0`).

## 1. Dominio y objetivos

### 1.1 Dominio
Flamenco con epicentro en **San Fernando (Cádiz)**. Núcleo en **Camarón de la
Isla** y su círculo cercano: Paco de Lucía, Tomatito, Ricardo Pachón, Niña
Pastori, Sara Baras, La Perla de Cádiz, Rancapino, Chano Lobato. Entidades
modeladas: artistas, discos, colaboraciones, palos del flamenco, sellos
discográficos, peñas flamencas, premios y lugares.

### 1.2 Por qué este dominio justifica un context graph

- Las relaciones entre cantaores, guitarristas y productores son **muy densas y
  multi-salto** (Camarón <-> Paco <-> Tomatito <-> Niña Pastori). Un RAG vectorial
  plano pierde fácilmente el hilo en preguntas multi-hop.
- Hay **eventos con fechas** (grabaciones, premios, etapas profesionales) que se
  benefician de **vigencia temporal** explícita por arista (`valido_desde`,
  `valido_hasta`).
- Las fuentes son heterogéneas (Wikipedia ES, Flamencópolis, deflamenco.com),
  así que **procedencia explícita por hecho** (`fuente`, `fecha_extraccion`) es
  imprescindible para auditar las respuestas.

### 1.3 Objetivos específicos

1. Construir un grafo dirigido multi-arista (`networkx.MultiDiGraph`) a partir
   de triplets extraídos por LLM, conservando procedencia y vigencia por arista.
2. Responder a tres preguntas (sencilla, intermedia, multi-hop) **citando** la
   fuente y la fecha de extracción de cada hecho usado.
3. Cuando el grafo no contenga evidencia suficiente, el sistema debe responder
   literalmente: *"No tengo contexto suficiente para responder esto"*.
4. Visualizar un subgrafo representativo (50-100 nodos) en HTML interactivo y
   en PNG estático.

## 2. Arquitectura

![Pipeline del sistema](diagrama.drawio.png)



**Aristas con metadatos** — cada relación del grafo lleva:
`predicado`, `fuente`, `fecha_extraccion`, `valido_desde`, `valido_hasta`,
`confianza` (0-1), `origen_fichero`.

**Nodos con tipo inferido** — `artista`, `disco`, `palo`, `lugar`, `sello`,
`premio`, `peña`, con heurísticas basadas en patrones de label y predicado
entrante.

## 3. Scripts y comentarios

> Listado y resumen de cada script. Los comentarios completos están en el
> propio código fuente, en español.

| Script | Responsabilidad |
| --- | --- |
| `src/scrapping.py` | Lee `urls.txt`, hace GET a `r.jina.ai/<URL>` con reintentos y backoff exponencial, guarda Markdown en `responses/responseN.md` y un índice JSON. |
| `src/obtainTriplets.py` | Llama a OpenRouter (`nvidia/nemotron-3-super-120b-a12b:free` por defecto, modelo gratuito con contexto 1M) con un prompt estricto que devuelve un array JSON de triplets con todos los metadatos. Normaliza nombres con `unidecode`. Si el JSON viene roto, reintenta una vez. |
| `src/contextGraph.py` | Carga todos los `triplets/*.json` en un `MultiDiGraph`, infiere tipos de nodo por patrones y predicados, y serializa a `.gpickle` y `.graphml`. |
| `src/ask.py` | Busca semillas por coincidencia textual (TODO: embeddings), expande subgrafo a radio 2, lo serializa a JSON y se lo entrega al LLM con instrucciones de citar fuentes y rechazar si no hay evidencia. |
| `src/visualize.py` | Selecciona los 80 nodos de mayor grado y produce HTML interactivo (pyvis) + PNG estático (matplotlib con backend Agg). |

## 4. Visualización parcial del grafo

![Visualización parcial del context graph](../graph/visualizacion.png)

La imagen muestra los **80 nodos de mayor grado** sobre los 170 del grafo
completo (193 aristas). El color codifica el tipo inferido del nodo:

- **Rojo** — artista (dominante; ocupa el cluster central)
- **Verde** — lugar (San Fernando y variantes, Algeciras, Madrid, …)
- **Azul** — disco
- **Amarillo / naranja** — premio / sello discográfico
- **Morado** — palo flamenco
- **Turquesa** — peña flamenca

El cluster central reúne a **Camarón de la Isla, Paco de Lucía, Tomatito**
y a los lugares "San Fernando"; del cluster radian, como satélites, los
discos y premios asociados a cada artista. Se observa el efecto típico de
un context graph: pocos nodos *hub* con grado muy alto (Camarón concentra
buena parte de las aristas `colaboro_con`, `grabo_disco`,
`recibio_premio`) y muchos nodos *leaf* de un solo enlace
(discos individuales, premios concretos).

HTML interactivo disponible en `graph/visualizacion.html` (servir con
`docker compose run --rm -p 8000:8000 app -m http.server 8000 --directory graph`).

## 5. Preguntas, respuestas y fuentes

> Ejecución sobre el grafo final: **170 nodos, 193 aristas**, modelo
> `openai/gpt-oss-120b:free` con `temperature=0`.

### 5.1 Pregunta sencilla
**Pregunta:** ¿En qué año se grabó *La leyenda del tiempo*?

**Subgrafo recuperado:** 48 nodos, 65 aristas (semillas: variantes del nodo
`la_leyenda_del_tiempo_*` + `premio_leyenda_del_flamenco_2021`).

**Respuesta del sistema:**

> El álbum **"La leyenda del tiempo"** se grabó en **1979**.

**Aristas usadas (con procedencia y fecha):**
- `camaron_de_la_isla --disco--> la_leyenda_del_tiempo_1979` — fuente: <https://es.wikipedia.org/wiki/Camar%C3%B3n_de_la_Isla>, fecha 2026-05-18, válido desde 1979-01-01
- `camaron_de_la_isla --grabo_disco--> la_leyenda_del_tiempo_album` — fuente: <https://es.wikipedia.org/wiki/La_leyenda_del_tiempo>, fecha 2026-05-18

### 5.2 Pregunta intermedia
**Pregunta:** ¿Qué discos de Camarón produjo Ricardo Pachón?

**Subgrafo recuperado:** 80 nodos, 105 aristas (semillas: `ricardo_pachon`,
`camaron_de_la_isla`, `la_leyenda_del_tiempo_camaron_de_la_isla`,
`pena_camaron_de_la_isla`, premio Grammy 1987).

**Respuesta del sistema:**

> Ricardo Pachón produjo el disco **«La leyenda del tiempo (Camarón de la Isla)»**.

**Aristas usadas:**
- `ricardo_pachon --produce_disco--> la_leyenda_del_tiempo_camaron_de_la_isla` — fuente: <https://es.wikipedia.org/wiki/Ricardo_Pach%C3%B3n>, fecha 2026-05-18

### 5.3 Pregunta multi-hop (obligatoria)
**Pregunta:** ¿Qué artistas nacidos en San Fernando han colaborado con
guitarristas que tocaron con Camarón?

**Razonamiento esperado (3 saltos):**

```
Artista X --nacio_en--> San Fernando
       |
       +-- colaboro_con --> Guitarrista G
                                |
                                +-- colaboro_con / acompano_a --> Camarón de la Isla
```

**Subgrafo recuperado:** 80 nodos, 105 aristas (semillas: 4 variantes
desnormalizadas de "San Fernando" + `pena_camaron_de_la_isla`).

**Respuesta del sistema:**

> No tengo contexto suficiente para responder esto

**Por qué esta respuesta es correcta:** el grafo conoce 3 artistas con
`nacio_en --> san_fernando_*` — Camarón de la Isla, Niña Pastori y Sara
Baras — pero ninguna cadena multi-hop está completa sobre artistas
distintos de Camarón:

- *Camarón*: cumple la cadena (Camarón -> Paco de Lucía -> Camarón), pero
  es **auto-referencial**: la pregunta busca otros artistas que pasen por
  un guitarrista de Camarón.
- *Sara Baras*: colabora con guitarristas (`paco_pena`, `javier_baron`,
  etc.), pero el grafo no contiene la arista que los conectaría con
  Camarón.
- *Niña Pastori*: tiene `relacionado_con --> camaron_de_la_isla`
  directamente, sin pasar por un guitarrista intermedio.

El sistema rechaza inventar una arista que no aparece en el subgrafo y
responde con la frase fija exigida por la rúbrica. Esta es exactamente la
disciplina anti-alucinación que justifica añadir procedencia y vigencia
sobre el grafo.

## 6. Comparativa: con metadatos vs. sin metadatos

| Aspecto | Sin metadatos (grafo plano) | Con metadatos (context graph) |
| --- | --- | --- |
| Procedencia | No se puede saber de dónde sale cada hecho | Cada arista cita `fuente` (URL) + `fecha_extraccion` |
| Vigencia temporal | Hechos atemporales mezclados | `valido_desde` / `valido_hasta` distinguen presente y pasado |
| Confianza | Todo el conocimiento es uniforme | `confianza` 0-1 permite filtrar/ordenar |
| Auditabilidad | Inviable | El usuario puede pinchar la URL y verificar |
| Coste | Triplet más pequeño | Triplet más grande, pero la diferencia es marginal frente al ahorro humano |

## 7. Reflexión: ¿cuándo merece la pena un context graph frente a un RAG vectorial?

Un **RAG vectorial** clásico convierte cada chunk del corpus en un
embedding, recupera los más cercanos a la pregunta y los inyecta como
contexto. Funciona muy bien cuando la respuesta cabe en un solo fragmento
y el corpus es texto libre. Falla en dos cosas que un **context graph**
resuelve por diseño:

- **Razonamiento multi-hop con justificación.** La pregunta 5.3 de este
  proyecto exige tres saltos (`artista --nacio_en--> lugar`, `artista
  --colaboro_con--> guitarrista`, `guitarrista --colaboro_con-->
  Camarón`). Un RAG vectorial puede encontrar pasajes sobre cada salto,
  pero no garantiza que la cadena cierre ni que el modelo no rellene
  huecos con conocimiento previo. En el grafo, la cadena solo existe si
  cada arista existe; cuando no, el sistema responde la frase fija de
  la rúbrica en vez de inventar.
- **Procedencia + vigencia auditables por hecho.** Cada arista lleva
  `fuente`, `fecha_extraccion`, `valido_desde`, `valido_hasta` y
  `confianza`. Eso permite auditar de dónde viene cada afirmación y
  filtrar por confianza o fecha — algo que un índice vectorial no hace
  estructuralmente, ya que asocia la procedencia al *chunk* completo, no
  al hecho.

**Preferir context graph cuando:** el dominio tiene entidades y
relaciones bien definidas (personas, jurisprudencia, suministros,
historia clínica), las preguntas son comparativas o multi-hop, los hechos
caducan en el tiempo, y la auditabilidad es un requisito (regulación,
docencia, periodismo).

**Preferir RAG vectorial cuando:** el corpus es texto libre poco
estructurado (transcripciones, foros, FAQs), las preguntas se resuelven
con un único paso de recuperación, y no hay exigencia de explicar el
porqué de la respuesta.

**Híbrido recomendado:** usar embeddings para *localizar* los nodos
semilla iniciales (paráfrasis, sinonimia) y a partir de ahí expandir
estrictamente por aristas tipadas con metadatos. Es la línea que sigue
Microsoft GraphRAG, y queda como mejora natural sobre este proyecto:
sustituir `buscar_nodos_relevantes` en `ask.py` por una búsqueda por
similitud coseno en `node.label`.

## 8. Limitaciones detectadas y trabajo futuro

Tras ejecutar el pipeline completo (11 docs scrapeados, 193 triplets,
170 nodos, 193 aristas) se hacen visibles los siguientes problemas:

- **Alias no resueltos / explosión de nodos para una misma entidad.**
  Solo "San Fernando" aparece como cuatro nodos distintos
  (`san_fernando`, `san_fernando_cadiz`, `san_fernando_cadiz_espana`,
  `san_fernando_cadiz_andalucia_espana`) porque cada extracción del LLM
  generó un label ligeramente distinto y `normalizar_id` se limita a
  pasar a minúsculas y eliminar tildes. Esto fragmenta el grafo y daña
  las preguntas multi-hop. La solución natural es un paso de
  *entity resolution* (alias canónicos + similitud Jaccard sobre tokens
  o embeddings) antes de `add_node` en `contextGraph.py`.
- **Búsqueda inicial puramente textual.** `ask.py` marca con `TODO`
  sustituir la búsqueda por embeddings semánticos; mientras tanto, las
  preguntas con paráfrasis ("¿cuándo se editó *La leyenda del tiempo*?")
  podrían no encontrar el nodo correcto.
- **Variabilidad de calidad entre modelos `:free`.** Esta misma rúbrica
  se ejecutó con tres modelos gratuitos distintos durante el desarrollo
  (DeepSeek, Llama, Nemotron, gpt-oss): unos saturan rate-limits, otros
  devuelven `content: null`, otros responden con un array `[]` a docs
  que claramente tienen información. Para un sistema en producción
  conviene fijar un proveedor con SLA o un modelo local.
- **Docs que el extractor abandona.** `response8.md` (Como el agua) y
  `response11.md` (deflamenco.com) devolvieron 0 triplets de forma
  consistente con varios modelos — probablemente por la estructura del
  texto (galerías, listas planas). Un *fallback* manual con prompts
  específicos por dominio (discografía, biografía) lo arreglaría.
- **Confianza autoasignada por el LLM.** Los valores 0.5-0.95 los
  inventa el modelo; convendría validar contra una muestra anotada a
  mano para calibrar.
- **Persistencia en memoria.** El grafo vive en `.gpickle`; para un
  corpus mayor convendría migrar a Neo4j / Memgraph (queda como mejora
  opcional en el README).

## 9. Anexo: código fuente comentado

Versión completa de los cinco scripts del pipeline. Comentarios y
docstrings en español. Esta misma versión vive en el repositorio
<https://github.com/FlaxenComa/contextGraph> bajo `src/`.

### `src/scrapping.py`

```python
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
```

### `src/obtainTriplets.py`

```python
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
```

### `src/contextGraph.py`

```python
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
```

### `src/ask.py`

```python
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
MODELO_POR_DEFECTO = "nvidia/nemotron-3-super-120b-a12b:free"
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
```

### `src/visualize.py`

```python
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
```
