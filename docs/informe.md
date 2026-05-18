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
  multi-salto** (Camarón ↔ Paco ↔ Tomatito ↔ Niña Pastori). Un RAG vectorial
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

```mermaid
flowchart LR
    A[urls.txt] --> B(scrapping.py<br/>r.jina.ai)
    B --> C[responses/*.md<br/>+ index.json]
    C --> D(obtainTriplets.py<br/>OpenRouter LLM)
    D --> E[triplets/*.json]
    E --> F(contextGraph.py<br/>networkx)
    F --> G[graph/context_graph<br/>.gpickle / .graphml]
    G --> H(ask.py<br/>LLM con citación)
    G --> I(visualize.py<br/>pyvis + matplotlib)
    H --> J[Respuesta con<br/>fuentes y fechas]
    I --> K[visualizacion.html<br/>visualizacion.png]
```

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
       │
       └─ colaboro_con --> Guitarrista G
                              │
                              └─ colaboro_con / acompano_a --> Camarón de la Isla
```

**Subgrafo recuperado:** 80 nodos, 105 aristas (semillas: 4 variantes
desnormalizadas de "San Fernando" + `pena_camaron_de_la_isla`).

**Respuesta del sistema:**

> No tengo contexto suficiente para responder esto

**Por qué esta respuesta es correcta:** el grafo conoce 3 artistas con
`nacio_en --> san_fernando_*` — Camarón de la Isla, Niña Pastori y Sara
Baras — pero ninguna cadena multi-hop está completa sobre artistas
distintos de Camarón:

- *Camarón*: cumple la cadena (Camarón → Paco de Lucía → Camarón), pero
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
