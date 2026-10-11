#!/usr/bin/env python3
"""Assembles talks/<name>.html from engine.css, engine.js and a slides body file.

usage: build.py <body.html> <out.html> <title> <accent> <accent-soft> [en|es]
"""
import pathlib
import sys

here = pathlib.Path(__file__).parent
body, out, title, accent, soft = sys.argv[1:6]
lang = sys.argv[6] if len(sys.argv) > 6 else "en"
css = (here / "engine.css").read_text()
js = (here / "engine.js").read_text()
help_text = "← → · N notes · O overview · F full · P print"
if lang == "es":
    help_text = "← → · N notas · O vista general · F completa · P imprimir"
    for a, b in [("'<i>No notes.</i>'", "'<i>Sin notas.</i>'"), ("'Next: '", "'Siguiente: '"), ("'Last slide'", "'Última diapositiva'"),
                 ("←/→ to move (focus either window) · the timer starts when this window first opens",
                  "←/→ para avanzar (desde cualquiera de las dos ventanas) · el cronómetro arranca al abrir esta ventana"),
                 ("'<!doctype html><meta charset=\"utf-8\"><title>Presenter — '", "'<!doctype html><meta charset=\"utf-8\"><title>Ponente — '")]:
        assert a in js, a
        js = js.replace(a, b)
slides = pathlib.Path(body).read_text()
html = f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<!-- Self-contained slide deck. Keys: ←/→ move · N presenter notes · O overview · F fullscreen · P print to PDF. -->
<style>
{css}
:root {{ --accent: {accent}; --accent-soft: {soft}; }}
</style>
</head>
<body>
<div id="stage">
<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>
<marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path class="ah" d="M0,0 L10,5 L0,10 z"/></marker>
<marker id="aha" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path class="aha" d="M0,0 L10,5 L0,10 z"/></marker>
<marker id="ahb" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path class="ahb" d="M0,0 L10,5 L0,10 z"/></marker>
</defs></svg>
{slides}
</div>
<div id="progress"></div>
<div id="help">{help_text}</div>
<script>
{js}
</script>
</body>
</html>
"""
pathlib.Path(out).write_text(html)
