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
touch_text = "swipe or tap the sides · tap the centre for the menu"
if lang == "es":
    help_text = "← → · N notas · O vista general · F completa · P imprimir"
    touch_text = "desliza o toca los lados · toca el centro para el menú"
    for a, b in [("'<i>No notes.</i>'", "'<i>Sin notas.</i>'"), ("'Next: '", "'Siguiente: '"), ("'Last slide'", "'Última diapositiva'"),
                 ("←/→ to move (focus either window) · the timer starts when this window first opens",
                  "←/→ para avanzar (desde cualquiera de las dos ventanas) · el cronómetro arranca al abrir esta ventana"),
                 ("'<!doctype html><meta charset=\"utf-8\"><title>Presenter — '", "'<!doctype html><meta charset=\"utf-8\"><title>Ponente — '"),
                 ('{"prev":"Previous","next":"Next","overview":"Overview","notes":"Notes","fullscreen":"Fullscreen","close":"Close","back":"Back"}',
                  '{"prev":"Anterior","next":"Siguiente","overview":"Vista general","notes":"Notas","fullscreen":"Pantalla completa","close":"Cerrar","back":"Volver"}')]:
        assert a in js, a
        js = js.replace(a, b)
slides = pathlib.Path(body).read_text()
html = f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<script>document.documentElement.className += ' js';</script>
<!-- Self-contained slide deck. Keys: ←/→ move · N presenter notes · O overview · F fullscreen · P print to PDF.
     Touch: swipe or tap the left/right third to move; tap the centre for the toolbar (overview, notes, fullscreen). -->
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
<div id="help" data-touch="{touch_text}">{help_text}</div>
<script>
{js}
</script>
</body>
</html>
"""
pathlib.Path(out).write_text(html)
