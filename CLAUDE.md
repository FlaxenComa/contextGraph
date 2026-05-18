# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Proyecto

Proyecto 8 del módulo "Modelos de IA" del CE de IA y Big Data (IES Rafael Alberti).
Sistema experto moderno basado en **context graph** (knowledge graph + procedencia + vigencia
temporal) sobre el flamenco con epicentro en San Fernando (núcleo: Camarón de la Isla y su círculo:
Paco de Lucía, Tomatito, Ricardo Pachón, Niña Pastori, Sara Baras, etc.).

Enunciado oficial: https://davidlms.github.io/material-modelos-ia/docs/proyectos/proyecto8/

## Restricción fundamental: todo va en Docker

**No instalar nada en el host fuera de Docker Desktop.** Todos los scripts se ejecutan
dentro del contenedor. Punto de entrada del contenedor: `ENTRYPOINT ["python"]`, así que
los comandos tienen la forma `docker compose run --rm app src/<script>.py ...`.

## Pipeline (4 fases secuenciales)

```
urls.txt ──► scrapping.py ──► responses/*.md ──► obtainTriplets.py ──► triplets/*.json
                                                                            │
                                                                            ▼
                                                         contextGraph.py ──► graph/context_graph.gpickle
                                                                            │
                                                              ┌─────────────┴────────────┐
                                                              ▼                          ▼
                                                          ask.py                    visualize.py
                                                       (LLM + grafo)         (HTML pyvis + PNG matplotlib)
```

1. **scrapping.py** — Lee `urls.txt`, hace GET a `https://r.jina.ai/<URL>` por cada entrada,
   guarda Markdown en `responses/responseN.md` y un índice en `responses/index.json`.
2. **obtainTriplets.py** — Para cada `responses/*.md` llama a OpenRouter
   (`nvidia/nemotron-3-super-120b-a12b:free` por defecto, gratuito en OpenRouter, contexto 1M) y pide triplets en JSON estricto con
   metadatos: sujeto, predicado, objeto, fuente, fecha_extraccion, valido_desde,
   valido_hasta, confianza. Normaliza nombres con `unidecode`. Sale un JSON por documento.
3. **contextGraph.py** — Carga todos los `triplets/*.json` en un `networkx.MultiDiGraph`
   (nodos con tipo inferido: artista/disco/palo/lugar/sello/premio; aristas con todos los
   metadatos del triplet). Serializa a `.gpickle` y `.graphml`.
4. **ask.py** — CLI `ask.py "pregunta"`. Busca nodos relevantes por coincidencia textual
   (queda TODO para embeddings), expande subgrafo a radio 2, lo serializa como JSON, y se
   lo manda al LLM con la pregunta. **Obligación dura**: el LLM debe citar fuente y fecha
   de cada hecho, o responder literalmente "No tengo contexto suficiente para responder esto".
5. **visualize.py** — 50-100 nodos representativos → HTML interactivo (pyvis) + PNG
   estático (matplotlib con backend `Agg`).

## Comandos canónicos (siempre desde la raíz del repo)

| Acción                       | Comando                                                                                    |
| ---------------------------- | ------------------------------------------------------------------------------------------ |
| Construir imagen             | `docker compose build`                                                                     |
| Scraping                     | `docker compose run --rm app src/scrapping.py`                                             |
| Extraer triplets             | `docker compose run --rm app src/obtainTriplets.py`                                        |
| Construir grafo              | `docker compose run --rm app src/contextGraph.py`                                          |
| Preguntar                    | `docker compose run --rm app src/ask.py "¿pregunta?"`                                      |
| Visualizar                   | `docker compose run --rm app src/visualize.py`                                             |
| Servir HTML pyvis            | `docker compose run --rm -p 8000:8000 app -m http.server 8000 --directory graph`           |

## Configuración (una sola vez)

1. `cp secrets_template.toml secrets.toml` (en Windows: `Copy-Item secrets_template.toml secrets.toml`).
2. Editar `secrets.toml` y pegar la API key de OpenRouter.
3. Alternativa para CI o sesiones puntuales: exportar `OPENROUTER_API_KEY=...` antes de
   `docker compose run`; el script da prioridad a la variable de entorno sobre el TOML.

## Convenciones de código en este repo

- **Python 3.11+**. Type hints obligatorios, docstrings cortas en español, `logging` (no `print` salvo en `ask.py` para la respuesta final).
- **Comentarios en español**.
- Rutas dentro de los scripts ancladas a `/app` (el WORKDIR del contenedor); el host monta el repo ahí.
- TOML: `import tomllib` con fallback a `tomli` para entornos anteriores a 3.11.
- Sin Neo4j ni Memgraph: enriquecimiento dejado como opcional comentado en el README.
- Las respuestas del LLM se piden con `temperature=0` para reproducibilidad.

## Tres preguntas obligatorias de la rúbrica

a) Sencilla — `"¿En qué año se grabó La leyenda del tiempo?"`
b) Intermedia — `"¿Qué discos de Camarón produjo Ricardo Pachón?"`
c) **Multi-hop (obligatoria)** — `"¿Qué artistas nacidos en San Fernando han colaborado con guitarristas que tocaron con Camarón?"`

## Qué NO hacer

- Llamar de verdad a OpenRouter o a r.jina.ai sin confirmación del usuario (cuesta dinero y datos).
- **Leer `secrets.toml` salvo que el usuario lo pida explícitamente.** Contiene una API key real. Si necesitas sincronizar el modelo entre TOML y código, pide al usuario que actualice la línea él mismo o explota que `OPENROUTER_API_KEY` y `OPENROUTER_MODEL` (variables de entorno) tienen prioridad sobre el TOML; no necesitas tocar el fichero. Tampoco lo modifiques con `Edit` (que requiere `Read` previo).
- Modificar `secrets.toml` o commitearlo (está en `.gitignore`).
- Añadir dependencias del sistema al `Dockerfile` salvo que una rueda lo exija (`build-essential` queda comentado).
- Tocar los volúmenes `responses/`, `triplets/`, `graph/` desde la imagen: van montados desde el host.
- Cambiar `ENTRYPOINT` del contenedor: rompe los comandos de `docker compose run app src/...`.
