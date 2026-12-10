# The agent killed the DevOps Star · El agente mató a la DevOps Star

*English below · [Español](#español)*

A light, fourteen-slide talk (~20 minutes): it starts from what an agent is, per Anthropic and IBM; coding agents now write the YAML, pipelines and IaC that made the DevOps Star famous, and the talk shows how AI accelerates the lifecycle and the company (accelerationism) and forces the classic roles to change, how the SDLC changes, how DevOps and the platform engineer transform, and compares the new engineering profiles (FDE, SDD engineer, AI platform engineer, eval engineer) with the classic ones (DevOps, SRE, platform engineer, solutions architect). Each definition carries its source (Anthropic, OpenAI, Palantir, Google, IBM, Red Hat, Accenture), and a references slide gives the links. It is drawn in the block style of the proposal diagrams, with tin-toy robots, and records the field as of December 2026. The cover and the licence slide come from the author's talk *Plataformas Agentic IA en Entornos Empresariales*; the CV comes from the same talk, redrawn in the block style beside the author's illustration. It is not part of the specification.

| File | What |
|---|---|
| [`en/agent-killed-the-devops-star.html`](en/agent-killed-the-devops-star.html) | the deck: one self-contained file, slides as inline SVG |
| [`en/agent-killed-the-devops-star.pptx`](en/agent-killed-the-devops-star.pptx) | PowerPoint, 16:9, one 1920×1080 image per slide, speaker notes included |
| [`en/agent-killed-the-devops-star.pdf`](en/agent-killed-the-devops-star.pdf) | PDF, 16:9, one page per slide, vector with selectable text except the licence, which is an image; no speaker notes |
| `en/slides/NN.svg` | the fourteen slides as SVG |
| `build.py` | the source of the text of both languages and of the drawing. Everything else is generated |
| `source/` | inputs that are not drawn: the cover photo, the author's illustration on the CV (`author-desk.jpg`), `imported.pptx` (the licence slide; its CV slide is no longer rendered), the Open Sans Bold font of the cover, and `robots/xmas/` and `robots/plain/`, the robot pictures with and without a holiday touch |

In the HTML: `→` `←` `Space` move, `N` shows the speaker notes, `F` goes fullscreen, `P` prints one slide per page. A click on the right or left half also moves.

**Rebuilding.** Edit `build.py`, never the generated files, and run `python3 build.py` (`--no-raster` skips the PowerPoint and the PDF; `--season plain` uses the robots without the holiday touch, `xmas` by default). A robot with no picture in `source/robots/` is drawn as a vector cartoon, and the build says so with a `NOTE`. It needs `python-pptx`, Pillow, the Playwright Chromium (which rasterises the slides for the PowerPoint and prints the PDF from the HTML deck), LibreOffice and `pdftoppm` (which render the licence from `source/imported.pptx`, with this talk's date and, in English, the licence translated), and the Open Sans font installed (`fonts-open-sans`), without which the build stops rather than render the licence in another font. The build fails when a text is estimated to overflow its box. The estimate is only an approximation, so look at the slides afterwards.

**Licence.** The talk is CC BY-NC 4.0 © the author. The cover photo is «Steam Machine» by lopezlago, Wikimedia Commons, CC BY-SA 2.0. The robots were made by the author with an image model and share the talk's licence. Open Sans is under the SIL Open Font License (`source/open-sans-LICENSE.txt`).

---

## Español

Una charla distendida de catorce diapositivas (~20 minutos): parte de qué es un agente según Anthropic e IBM; los agentes de código ya escriben el YAML, los pipelines y la IaC que hicieron famosa a la DevOps Star, y la charla muestra cómo la IA acelera el ciclo de vida y la empresa (aceleracionismo) y obliga a cambiar los roles clásicos, cómo cambia el SDLC y cómo se transforman DevOps y el platform engineer, y compara los perfiles de ingeniería nuevos (FDE, ingeniero SDD, ingeniero de plataforma de IA, ingeniero de evals) con los clásicos (DevOps, SRE, platform engineer, solutions architect). Cada definición lleva su fuente (Anthropic, OpenAI, Palantir, Google, IBM, Red Hat, Accenture), y una diapositiva de referencias da los enlaces. Está dibujada con el estilo de bloques de los diagramas de las propuestas, con robots de hojalata, y refleja el estado a diciembre de 2026. La portada y la diapositiva de licencia vienen de su charla *Plataformas Agentic IA en Entornos Empresariales*; el CV viene de la misma charla, redibujado con el estilo de bloques junto a la ilustración del autor. No forma parte de la especificación.

| Fichero | Qué es |
|---|---|
| [`es/agent-killed-the-devops-star.html`](es/agent-killed-the-devops-star.html) | la presentación: un único fichero autocontenido, con las diapositivas como SVG inline |
| [`es/agent-killed-the-devops-star.pptx`](es/agent-killed-the-devops-star.pptx) | PowerPoint 16:9, una imagen de 1920×1080 por diapositiva, con las notas del ponente |
| [`es/agent-killed-the-devops-star.pdf`](es/agent-killed-the-devops-star.pdf) | PDF 16:9, una página por diapositiva, vectorial y con el texto seleccionable salvo la licencia, que es imagen; sin notas del ponente |
| `es/slides/NN.svg` | las catorce diapositivas en SVG |
| `build.py` | la fuente del texto de los dos idiomas y del dibujo. Todo lo demás se genera |
| `source/` | lo que no se dibuja: la foto de la portada, la ilustración del autor del CV (`author-desk.jpg`), `imported.pptx` (la diapositiva de la licencia; la del CV ya no se renderiza), la fuente Open Sans Bold de la portada, y `robots/xmas/` y `robots/plain/`, las imágenes de los robots con y sin el toque navideño |

En el HTML: `→` `←` `Espacio` para moverse, `N` muestra las notas del ponente, `F` pasa a pantalla completa y `P` imprime una diapositiva por página. Un clic en la mitad derecha o izquierda también avanza o retrocede.

**Regenerar.** Se edita `build.py`, nunca los ficheros generados, y se ejecuta `python3 build.py` (`--no-raster` omite el PowerPoint y el PDF; `--season plain` usa los robots sin el toque navideño, `xmas` por defecto). Un robot sin imagen en `source/robots/` se dibuja como robot vectorial, y la construcción lo avisa con un `NOTE`. Necesita `python-pptx`, Pillow, el Chromium de Playwright (que convierte las diapositivas en imágenes para el PowerPoint e imprime el PDF a partir de la presentación HTML), LibreOffice y `pdftoppm` (que renderizan la licencia desde `source/imported.pptx`, con la fecha de esta charla y, en inglés, la licencia traducida), y la fuente Open Sans instalada (`fonts-open-sans`); sin ella la construcción se detiene en lugar de renderizar la licencia con otra fuente. La construcción falla si estima que un texto se sale de su caja. La estimación es aproximada, así que después hay que mirar las diapositivas.

**Licencia.** La charla es CC BY-NC 4.0 © el autor. La foto de la portada es «Steam Machine» de lopezlago, Wikimedia Commons, CC BY-SA 2.0. Los robots los ha hecho el autor con un modelo de imagen y comparten la licencia de la charla. Open Sans está bajo la SIL Open Font License (`source/open-sans-LICENSE.txt`).
