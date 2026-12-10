# Talks · Charlas

*English below · [Español](#español)*

One-hour talks as self-contained HTML slide decks. Each file works offline: open it in a browser, nothing is loaded from the network. Every deck exists in **English** (this folder) and **Spanish** (`es/`, same file names); a content change is made in both. The decks are **not** part of the specification. Where they describe this platform, `docs/` is authoritative, and the decks cite its sections.

| # | Deck | Slides | About |
|---|---|---|---|
| 1 | [`01-gitops-and-shim.html`](01-gitops-and-shim.html) | 44 | GitOps and source-hydrated infrastructure models (SHIM): principles, the hydration gap, gates, trade-offs, adoption |
| 2 | [`02-platform-as-shim.html`](02-platform-as-shim.html) | 42 | This platform as a source-hydrated model: intent, resolver and generators, `_rendered/`, gates G0–G3, push delivery |
| 3 | [`03-agent-platforms-evolution.html`](03-agent-platforms-evolution.html) | 45 | From prompts to agent platforms, vendor-agnostic: history, protocols (MCP, A2A), standards, reference architecture. Status as of October 2026 |
| 4 | [`04-agent-monitoring.html`](04-agent-monitoring.html) | 41 | Agnostic monitoring of agents and models: traces as the backbone, OpenTelemetry GenAI, the collector as the seam (redaction, tail sampling, cost), golden signals, online evals, the swap test |
| 5 | [`05-agent-memory.html`](05-agent-memory.html) | 41 | Agent memory models: semantic, episodic and procedural memory, substrates, write/read/forget, architectures, memory poisoning, privacy and erasure, agnostic design |
| 6 | [`06-mcp-in-depth.html`](06-mcp-in-depth.html) | 50 | MCP in depth, revision 2026-07-28: stateless core, authorization (resource metadata, CIMD, PKCE, resource indicators, step-up, enterprise-managed authorization, agent identity), tasks and multi round-trip requests, extensions, the registry, security, and a map of stable and in-development standards |

**Short talks.** [`short/`](short/) holds short, light talks drawn in the block style of the proposal diagrams rather than with the slide engine below. Each has one generator, `build.py`, which writes the SVG slides, a self-contained HTML deck, a PowerPoint file (one image per slide, speaker notes included) and a PDF in both languages.

| Talk | Slides | About |
|---|---|---|
| [`short/agent-killed-the-devops-star/`](short/agent-killed-the-devops-star/) | 14 | The agent killed the DevOps Star: what an agent is, per Anthropic and IBM; AI accelerates the lifecycle and the company (accelerationism); agents take the tasks, the SDLC changes shape, DevOps and the platform engineer transform; new engineering profiles (FDE, SDD engineer, AI platform, evals) against the classic ones (DevOps, SRE, platform engineering, solutions architect), each defined from its reference source (Anthropic, OpenAI, Palantir, Google, IBM, Red Hat, Accenture). As of December 2026 |

## Presenting

| Key | Action |
|---|---|
| `→` `Space` `PgDn` / `←` `PgUp` | Next / previous slide (`Home`, `End` also work) |
| `N` | Presenter window: speaker notes, next slide, timer |
| `O` or `Esc` | Overview grid; click a slide to jump to it |
| `F` | Fullscreen |
| `P` | Print. Choose *Save as PDF*: one slide per page, 16:9 |

The URL hash is the slide number (`…/01-gitops-and-shim.html#12`), and `?print` opens the print dialog directly. Speaker notes live in each slide's `<aside class="notes">`, with timing hints per section.

**On a tablet or phone**, swipe or tap the right or left third to move; tap the centre for a toolbar (overview, notes in the page, fullscreen where the browser has it, back to the list). The decks need a browser that runs JavaScript: GitHub's file view shows the source, and file previews (iOS Files, Drive) do not run scripts, so there they show every slide stacked instead. Open them from a published copy or any web server; after a change, republish it (the `/talk-deck` skill).

## Editing

Each deck carries its own copy of the slide engine (CSS and JS) inline, so it can be sent as a single file. The built decks are generated: edit the sources and rebuild, never the HTML.

| Path | What |
|---|---|
| `src/en/NN.body.html`, `src/es/NN.body.html` | slide sources: `<section class="slide">` elements with an `<aside class="notes">`; diagrams are inline SVG that use the theme's CSS variables |
| `tools/engine.css`, `tools/engine.js` | the engine shared by every deck |
| `tools/decks.tsv` | number, file name, accent colours and title per language |
| `tools/build-all.sh [NN …]` | rebuilds decks in both languages; with no source change the output is byte-identical |
| `tools/check-all.sh [shotdir]` | headless-browser check of every deck: page errors, overflow, notes, en/es slide counts, touch navigation on a tablet viewport, and every slide visible without JavaScript |
| `tools/check.js`, `tools/montage.js` | screenshots of chosen slides, and a 2×2 montage for review; SVG text is checked only by eye |

The Spanish decks translate the prose, notes and diagram labels; code, identifiers and file names stay in English. The `/talk-deck` skill describes the whole workflow.

Talks 3–6 record the state of the field in October 2026. Re-check their protocol, standard-status and benchmark slides before each delivery.

---

## Español

Charlas de una hora como presentaciones HTML autocontenidas. Cada fichero funciona sin conexión: se abre en el navegador y no carga nada de la red. Cada presentación existe en **inglés** (esta carpeta) y en **español** (`es/`, con los mismos nombres de fichero); un cambio de contenido se hace en las dos. Las presentaciones **no** forman parte de la especificación. Donde describen esta plataforma, la referencia es `docs/`, y las presentaciones citan sus secciones.

| # | Presentación | Diapositivas | Tema |
|---|---|---|---|
| 1 | [`es/01-gitops-and-shim.html`](es/01-gitops-and-shim.html) | 44 | GitOps y modelos de infraestructura hidratados en la fuente (SHIM): principios, el hueco de la hidratación, puertas, compromisos, adopción |
| 2 | [`es/02-platform-as-shim.html`](es/02-platform-as-shim.html) | 42 | Esta plataforma como modelo hidratado en la fuente: intención, resolver y generadores, `_rendered/`, puertas G0–G3, entrega push |
| 3 | [`es/03-agent-platforms-evolution.html`](es/03-agent-platforms-evolution.html) | 45 | De los prompts a las plataformas de agentes, agnóstica: historia, protocolos (MCP, A2A), estándares, arquitectura de referencia. Estado a octubre de 2026 |
| 4 | [`es/04-agent-monitoring.html`](es/04-agent-monitoring.html) | 41 | Monitorización agnóstica de agentes y modelos: las trazas como columna vertebral, OpenTelemetry GenAI, el collector como costura (redacción, muestreo de cola, coste), señales clave, evaluación en línea, la prueba de sustitución |
| 5 | [`es/05-agent-memory.html`](es/05-agent-memory.html) | 41 | Modelos de memoria de agentes: memoria semántica, episódica y procedimental, sustratos, escribir/leer/olvidar, arquitecturas, envenenamiento de memoria, privacidad y borrado, diseño agnóstico |
| 6 | [`es/06-mcp-in-depth.html`](es/06-mcp-in-depth.html) | 50 | MCP en profundidad, revisión 2026-07-28: núcleo sin estado, autorización (metadatos del recurso, CIMD, PKCE, indicadores de recurso, ámbitos incrementales, autorización gestionada por la empresa, identidad de agentes), tasks y peticiones de varias vueltas, extensiones, el registro, seguridad, y un mapa de estándares estables y en desarrollo |

**Charlas cortas.** [`short/`](short/) recoge charlas breves y distendidas dibujadas con el estilo de bloques de los diagramas de las propuestas, no con el motor de diapositivas. Cada una tiene un único generador, `build.py`, que escribe las diapositivas en SVG, una presentación HTML autocontenida, un PowerPoint (una imagen por diapositiva, con las notas del ponente) y un PDF en los dos idiomas.

| Charla | Diapositivas | Tema |
|---|---|---|
| [`short/agent-killed-the-devops-star/`](short/agent-killed-the-devops-star/) | 14 | El agente mató a la DevOps Star: qué es un agente según Anthropic e IBM; la IA acelera el ciclo de vida y la empresa (aceleracionismo); los agentes se quedan con las tareas, el SDLC cambia de forma, y DevOps y el platform engineer se transforman; los perfiles nuevos (FDE, ingeniero SDD, plataforma de IA, evals) frente a los clásicos (DevOps, SRE, platform engineering, solutions architect), cada uno definido desde su fuente de referencia (Anthropic, OpenAI, Palantir, Google, IBM, Red Hat, Accenture). Estado a diciembre de 2026 |

En **tablet o móvil**: desliza, o toca el tercio derecho o izquierdo, para avanzar o retroceder; un toque en el centro muestra una barra (vista general, notas dentro de la página, pantalla completa si el navegador la tiene, volver a la lista). Necesitan un navegador que ejecute JavaScript: la vista de ficheros de GitHub muestra el código fuente y las vistas previas de ficheros (Archivos de iOS, Drive) no ejecutan scripts, así que ahí se ven todas las diapositivas seguidas. Se abren desde una copia publicada o cualquier servidor web; tras un cambio se vuelve a publicar (skill `/talk-deck`). Teclas: `→`/`←` para avanzar y retroceder; `N` abre la ventana del ponente (notas, siguiente diapositiva, cronómetro); `O` muestra la vista general; `F` pasa a pantalla completa; `P` imprime (*Guardar como PDF*: una diapositiva por página). El motor de diapositivas va copiado dentro de cada fichero. Las presentaciones construidas se generan: se editan las fuentes (`src/en/`, `src/es/`) y se reconstruye con `tools/build-all.sh`, nunca el HTML; `tools/check-all.sh` comprueba en un navegador todas las presentaciones y que cada versión en español tenga las mismas diapositivas que la inglesa. La skill `/talk-deck` describe el proceso completo. Las versiones en español traducen el texto, las notas y las etiquetas de los diagramas; el código, los identificadores y los nombres de fichero siguen en inglés. Las charlas 3 a 6 reflejan el estado a octubre de 2026: sus diapositivas de protocolos, estado de estándares y benchmarks se revisan antes de cada exposición.
