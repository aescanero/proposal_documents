#!/usr/bin/env python3
"""Genera 01-presentation-blocks.svg (1920x1080, orientado a presentación).

Diagrama dibujado a mano, sin Mermaid: la fuente es este script. Para cambiar
el SVG se edita aquí y se ejecuta `python3 01-presentation-blocks.py`.
Mismo estilo que source-hydration/diagrams/02-presentation-blocks.py, con una
matriz 2x2 en el centro.
"""
import os
from xml.sax.saxutils import escape as e
W,H=1920,1080
FONT="'Inter','Segoe UI','Helvetica Neue',Arial,sans-serif"
MONO="'JetBrains Mono','SFMono-Regular',Consolas,monospace"
TXT="#1f2937"; SUB="#4b5563"
pal={'fund':('#eaf1ff','#2563eb'),'prot':('#fff5e6','#c2410c'),'app':('#e9f7ee','#15803d'),'ops':('#f4ecff','#7e22ce'),'plat':('#f3f4f6','#6b7280'),'out':('#ecfeff','#0e7490'),'up':('#fef9c3','#a16207')}
o=[]
def rect(x,y,w,h,fill,stroke,rx=14,sw=2,dash=None):
    d=f' stroke-dasharray="{dash}"' if dash else ''
    o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')
def text(x,y,s,size=16,weight=400,fill=TXT,anchor='start',font=FONT,italic=False):
    st=' font-style="italic"' if italic else ''
    o.append(f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}"{st}>{e(s)}</text>')
def arrow(x1,y1,x2,y2,color='#9ca3af',w=3):
    o.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{w}" marker-end="url(#ah)"/>')
def card(x,y,w,h,key,tag,name,bullets,badge=None,dash=None):
    bg,fg=pal[key]
    rect(x,y,w,h,'#ffffff',fg,rx=12,sw=2,dash=dash)
    o.append(f'<rect x="{x}" y="{y}" width="{w}" height="46" rx="12" fill="{bg}"/>')
    o.append(f'<rect x="{x}" y="{y+34}" width="{w}" height="12" fill="{bg}"/>')
    o.append(f'<line x1="{x}" y1="{y+46}" x2="{x+w}" y2="{y+46}" stroke="{fg}" stroke-width="1"/>')
    o.append(f'<rect x="{x+12}" y="{y+9}" width="46" height="28" rx="8" fill="{fg}"/>')
    text(x+35,y+29,tag,16,800,'#ffffff','middle',font=MONO)
    text(x+70,y+30,name,19,700,fg,font=MONO)
    if badge:
        bw=len(badge)*10+32
        o.append(f'<rect x="{x+w-bw-16}" y="{y+h-46}" width="{bw}" height="32" rx="16" fill="{fg}"/>')
        text(x+w-bw/2-16,y+h-24,badge,15,700,'#ffffff','middle')
    yy=y+86
    for b in bullets:
        o.append(f'<circle cx="{x+24}" cy="{yy-6}" r="3.5" fill="{fg}"/>')
        text(x+36,yy,b,18,400,SUB); yy+=34

T=dict(
 aria="Service mesh en qa: cuatro variantes de Istio y Cilium, en bloques",
 title="Service mesh en qa: cuatro variantes y Cilium",
 subtitle="misma identidad, autorización y capa de seguridad · varían el plano de datos y el gateway · ninguna elegida todavía",
 left="Común a todas", left_sub="istio-qa y §1–§4",
 caps=[("identidad","istio-csr · mesh-ca"),("autorización","STRICT · default-deny"),("Coraza","gateway y servicio crítico"),
       ("Tetragon","bloqueo en el kernel"),("NeuVector","línea base · Monitor")],
 colh=["Envoy Gateway","Gateway de Istio"], rowh=["ambient","sidecar"],
 cells=[[("A1","ambient + Envoy GW",["no toca los pods","Coraza: módulo y Wasm","PERMISSIVE ante el GLB","no reabre CLAUDE.md"],"recomendada"),
         ("A2","ambient + gateway Istio",["un solo plano de control","Coraza: solo Wasm","sin SecurityPolicy OIDC","reabre Envoy Gateway"],None)],
        [("S1","sidecar + Envoy GW",["un sidecar por pod","L7 en todos los servicios","inyección al hidratar","P14 invertida"],None),
         ("S2","sidecar + gateway Istio",["la combinación más probada","L7 y Coraza en cualquiera","reinicio en cada upgrade","reabre Envoy Gateway"],"si L7 en todo")]],
 cil=("C","Cilium + Envoy GW",["CNI y mesh en uno","ztunnel de Cilium: beta","exige quitar Dataplane V2","Google no lo soporta","Tetragon nativo","L7 en el Envoy del nodo","cluster nuevo en gke-qa"],"no en GKE"),
 controls="Verificaciones que deciden",
 ctrl=[("VF1","istio-cni en Dataplane V2"),("VF3","Coraza: módulo = Wasm"),("VF4","Tetragon en COS"),
       ("VF5","visibilidad NeuVector"),("VJ3","¿cuántos waypoints?")],
 foot="docs/es/proposals/mesh-options-qa/README.md")

o.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{e(T["aria"])}">')
o.append('<defs><marker id="ah" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#9ca3af"/></marker>'
         '<filter id="sh" x="-5%" y="-5%" width="110%" height="115%"><feDropShadow dx="0" dy="3" stdDeviation="6" flood-color="#111827" flood-opacity="0.08"/></filter></defs>')
o.append(f'<rect width="{W}" height="{H}" fill="#ffffff"/>')
text(60,72,T['title'],40,800)
text(60,108,T['subtitle'],19,400,SUB)
o.append(f'<rect x="60" y="124" width="120" height="5" rx="2" fill="{pal["fund"][1]}"/>')

LX,LY,LW,LH=40,160,330,670
rect(LX,LY,LW,LH,pal['plat'][0],'#d1d5db',rx=18,sw=1.5)
text(LX+24,LY+44,T['left'],22,700)
text(LX+24,LY+70,T['left_sub'],15,400,SUB,italic=True)
y=LY+92
for c,d in T['caps']:
    rect(LX+20,y,LW-40,96,'#ffffff','#d1d5db',rx=10,sw=1.5)
    text(LX+38,y+40,c,18,700,'#374151',font=MONO)
    text(LX+38,y+70,d,15,400,SUB)
    y+=112

CX,CY,CW,CH=420,160,1050,670
o.append('<g filter="url(#sh)">'); rect(CX,CY,CW,CH,'#fbfcff',pal['fund'][1],rx=22,sw=3); o.append('</g>')
gx=CX+130; gw=(CW-130-30-20)/2; gy=CY+70; gh=(CH-70-30-20)/2
for i,h in enumerate(T['colh']):
    text(gx+i*(gw+20)+gw/2,CY+48,h,22,800,pal['fund'][1],'middle',font=MONO)
keys=[['app','ops'],['prot','up']]
for r,h in enumerate(T['rowh']):
    yc=gy+r*(gh+20)+gh/2
    o.append(f'<text x="{CX+70}" y="{yc}" font-family="{MONO}" font-size="22" font-weight="800" fill="{pal["fund"][1]}" text-anchor="middle" transform="rotate(-90 {CX+70} {yc})">{e(h)}</text>')
    for c in range(2):
        tag,name,bl,badge=T['cells'][r][c]
        card(gx+c*(gw+20),gy+r*(gh+20),gw,gh,keys[r][c],tag,name,bl,badge)
arrow(LX+LW+4,CY+CH/2,CX-6,CY+CH/2)

RX,RY,RW,RH=1520,160,360,670
tag,name,bl,badge=T['cil']
card(RX,RY,RW,RH,'plat',tag,name,bl,badge,dash="8 6")

BY=858
text(60,BY+30,T['controls'],20,700)
x=60; cw=364
for i,(a,b) in enumerate(T['ctrl']):
    rect(x,BY+48,cw-20,74,'#ffffff','#d1d5db',rx=10,sw=1.5)
    text(x+18,BY+78,a,17,700,'#374151',font=MONO); text(x+18,BY+104,b,14,400,SUB)
    x+=cw
text(W-60,H-20,T['foot'],13,400,'#9ca3af','end',font=MONO)
o.append('</svg>')
open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'01-presentation-blocks.svg'),'w').write('\n'.join(o))
