# contextGraph — sistema experto sobre el flamenco con epicentro en San Fernando

Proyecto 8 del módulo *Modelos de IA* del CE de IA y Big Data (IES Rafael Alberti).

> Enunciado oficial: <https://davidlms.github.io/material-modelos-ia/docs/proyectos/proyecto8/>

## 1. Dominio

Flamenco con epicentro en **San Fernando (Cádiz)** y núcleo en **Camarón de la Isla**
y su círculo: Paco de Lucía, Tomatito, Ricardo Pachón, Niña Pastori, Sara Baras, La
Perla de Cádiz, Rancapino, Chano Lobato. Entidades modeladas: artistas, discos,
colaboraciones, palos del flamenco, sellos discográficos, peñas flamencas, premios
y lugares.

**¿Por qué este dominio?**
- Relaciones densas y multi-salto entre cantaores, guitarristas y productores que un
  RAG vectorial plano resuelve mal.
- Eventos con fechas (grabaciones, premios, etapas) que se benefician de **vigencia
  temporal** en cada arista (`valido_desde`/`valido_hasta`).
- Mezcla de fuentes (Wikipedia, Flamencópolis, deflamenco.com) que hace imprescindible
  la **procedencia** (`fuente`, `fecha_extraccion`) por hecho.

## 2. Arquitectura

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

Cada arista del grafo conserva: `predicado`, `fuente` (URL), `fecha_extraccion`,
`valido_desde`, `valido_hasta`, `confianza` (0-1) y el `fichero` de origen. Cada nodo
tiene `label` legible y `tipo` inferido (`artista`, `disco`, `palo`, `lugar`, `sello`,
`premio`, `peña`).

## 3. Requisitos

**Solo Docker Desktop** en el host. No hace falta instalar Python, pip ni nada más:
todo se ejecuta dentro de la imagen.

- Docker Desktop ≥ 4.x con Compose v2 (incluido por defecto).
- API key de [OpenRouter](https://openrouter.ai/) para las llamadas al LLM.

## 4. Configuración (una sola vez)

```powershell
# Windows PowerShell
Copy-Item secrets_template.toml secrets.toml
notepad secrets.toml   # pega tu api_key
```

```bash
# Linux / macOS
cp secrets_template.toml secrets.toml
$EDITOR secrets.toml   # pega tu api_key
```

Alternativa sin tocar el fichero: exporta `OPENROUTER_API_KEY` antes de cada `docker
compose run`. La variable de entorno tiene prioridad sobre el TOML.

`secrets.toml` está incluido en `.gitignore`.

## 5. Uso

```bash
# 1. Construir la imagen (una vez, o cuando cambien dependencias)
docker compose build

# 2. Descargar las páginas de urls.txt y convertir a Markdown vía r.jina.ai
docker compose run --rm app src/scrapping.py

# 3. Extraer triplets con metadatos (sujeto-predicado-objeto + fuente + fecha + vigencia + confianza)
docker compose run --rm app src/obtainTriplets.py

# 4. Construir el MultiDiGraph y exportarlo (.gpickle + .graphml)
docker compose run --rm app src/contextGraph.py

# 5. Generar visualizaciones (HTML interactivo + PNG estático)
docker compose run --rm app src/visualize.py

# 6. Servir el HTML de pyvis en http://localhost:8000/visualizacion.html
docker compose run --rm -p 8000:8000 app -m http.server 8000 --directory graph
#   (alternativa con perfil: docker compose --profile viz up viz)

# 7. Hacer preguntas
docker compose run --rm app src/ask.py "¿En qué año se grabó La leyenda del tiempo?"
```

## 6. Preguntas de prueba (las tres de la rúbrica)

| Nivel | Pregunta |
| --- | --- |
| Sencilla | ¿En qué año se grabó *La leyenda del tiempo*? |
| Intermedia | ¿Qué discos de Camarón produjo Ricardo Pachón? |
| **Multi-hop** | ¿Qué artistas nacidos en San Fernando han colaborado con guitarristas que tocaron con Camarón? |

La respuesta a cada pregunta debe citar **fuente y fecha de extracción** de cada hecho
usado. Si el subgrafo no es suficiente, `ask.py` responde literalmente:
`No tengo contexto suficiente para responder esto`.

## 7. Estructura del repo

```
contextGraph/
├── CLAUDE.md                # Guía para futuras sesiones de Claude Code
├── README.md                # Este fichero
├── Dockerfile               # Imagen python:3.11-slim, usuario no root
├── docker-compose.yml       # Servicio `app` + servicio opcional `viz`
├── .dockerignore
├── .gitignore
├── requirements.txt
├── secrets_template.toml    # Plantilla (copiar a secrets.toml)
├── urls.txt                 # Fuentes a scrapear, con comentarios
├── responses/               # Salida de scrapping (markdown + index.json)
├── triplets/                # Salida de obtainTriplets (un JSON por documento)
├── graph/                   # .gpickle, .graphml, .html, .png
├── src/
│   ├── scrapping.py
│   ├── obtainTriplets.py
│   ├── contextGraph.py
│   ├── ask.py
│   └── visualize.py
└── docs/
    └── informe.md           # Memoria del proyecto (rúbrica)
```

## 8. Notas y extensiones opcionales

- **Embeddings semánticos**: `ask.py` resuelve la búsqueda inicial por coincidencia
  textual con un `TODO` marcado en el código. Para mejorar paráfrasis y sinonimia
  basta con añadir `sentence-transformers` + FAISS/Chroma y embeber `node.label`.
- **Neo4j / Memgraph**: el proyecto se construye sobre `networkx` para no salir de
  Docker básico. Si se quiere migrar, basta con añadir un servicio `neo4j` al
  `docker-compose.yml` y reemplazar el `MultiDiGraph` por escritura con Cypher.
  Se deja **como mejora opcional**, no es necesario para la rúbrica.
- **SHACL / validación de triplets**: opcional. Podría añadirse antes de pasar de
  `obtainTriplets.py` a `contextGraph.py`.

## 9. Restricciones del proyecto

- Comentarios y mensajes en **español**.
- Python 3.11+, type hints, docstrings cortas, `logging`.
- Nada de llamadas reales hasta que el usuario configure `secrets.toml`.
- Todas las rutas de los scripts apuntan a `/app` (el WORKDIR del contenedor).
