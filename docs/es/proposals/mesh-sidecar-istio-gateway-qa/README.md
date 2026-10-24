# S2 · Istio sidecar con el gateway de Istio — Coraza, sidecar crítico, Tetragon y NeuVector

| | |
|---|---|
| **Estado** | Propuesta · revisión 1 · variante **S2** de [`mesh-options-qa`](../mesh-options-qa/README.md), la alternativa si hace falta L7 en todo (DF1) |
| **Alcance** | Istio clásico: el plano de datos de S1 (sidecar inyectado en la hidratación) con el gateway de A2 (la implementación de Gateway API de Istio). Lo que suma la combinación y lo que cambia respecto a cada una |
| **Por qué ahora** | Es la combinación más probada de las cuatro y la que da L7 y Coraza en cualquier servicio con un solo plano de control. Es la referencia contra la que se mide el ahorro de ambient |
| **Especificación de referencia** | `istio-qa` (identidad, autorización, CA), [`mesh-sidecar-envoy-gateway-qa`](../mesh-sidecar-envoy-gateway-qa/README.md) (S1: sidecar, inyección, Jobs, Cloud SQL), [`mesh-ambient-istio-gateway-qa`](../mesh-ambient-istio-gateway-qa/README.md) (A2: gateway de Istio, `ingress` 4.0.0, `oauth2-proxy`) |
| **Diagramas** | `diagrams/*.mmd` (fuente Mermaid) y `diagrams/*.svg` (renderizados). `diagrams/01-presentation-blocks.svg` (1920×1080, para presentaciones) se genera con `01-presentation-blocks.py`, no con Mermaid |
| **Identificadores locales** | Decisiones `DY1…`, riesgos candidatos `RY1…`, verificaciones `VY1…` |

**Reabre una decisión de `CLAUDE.md`:** "Envoy Gateway para ingress", con el motivo de A2 §0.

![S2 en bloques](diagrams/01-presentation-blocks.svg)

Fuente: [`diagrams/01-presentation-blocks.py`](diagrams/01-presentation-blocks.py) — vista de presentación; el detalle está en §1–§5.

---

## 0. De dónde sale cada pieza

| Pieza | Como en | Matiz en S2 |
|---|---|---|
| Sidecar nativo con istio-cni | S1 §1 | — |
| Inyección en la hidratación (post-renderer) | S1 §2 | La excepción del webhook pasa de `envoy-gateway-system` a `istio-ingress` (§1) |
| Jobs, migraciones, Cloud SQL, metadata server | S1 §7 | — |
| Gateway de Istio en `istio-ingress`, `ClusterIP` y NEG | A2 §1 | Mismo plano de control que los sidecars |
| `oauth2-proxy`, límites de tasa, `ingress` 4.0.0 | A2 §2 | — |
| Ciclo de arranque de Keycloak | A2 §4 | — |
| Coraza | — | **Un solo formato** (Wasm) en el gateway y en cualquier sidecar (§2) |
| Keycloak en 8080 por el mesh, política L7 | A1 §1.2, DJ5 | En su sidecar, como en S1 §4 |

![El camino de una petición](diagrams/02-traffic-path.svg)

Fuente: [`diagrams/02-traffic-path.mmd`](diagrams/02-traffic-path.mmd)

---

## 1. El gateway

| Aspecto | Diseño |
|---|---|
| Objeto | `Gateway` `qa`, clase `istio`, en `istio-ingress`, como en A2 §1 |
| Proxy | Los pods los crea istiod (despliegue automático) y reciben el proxy por la plantilla `gateway` del inyector, no por la hidratación **(verificar, VY1)** |
| Webhook | El `objectSelector` de S1 §2 se limita a `istio-ingress`: P14 reserva `sidecar.istio.io/inject: "true"` y la plantilla `gateway` a ese namespace |
| Entrada | El gateway es un proxy del mesh, no una aplicación capturada: recibe en claro del GLB y habla mTLS con los sidecars. Sin `PERMISSIVE` (R77 no aplica) |
| Identidad | `istio-ingress/sa/qa-istio`, admitida por principal en las `AuthorizationPolicy` de los backends |

---

## 2. Coraza en un formato

| Punto | Objeto |
|---|---|
| Gateway | `TrafficExtension` con `targetRefs` al `Gateway` `qa` (A2 §3) |
| Servicio crítico | `TrafficExtension` con `selector` sobre los pods del consumidor con el trait `waf-critical` (S1 §4) |

Un solo Wasm por digest y una sola configuración desde `waf/`; VF3 se reduce a comprobar el Wasm, como en A2. Las exclusiones siguen acotadas al hostname del consumidor (A1 RJ1). Es la única variante en la que cualquier servicio puede recibir Coraza sin desplegar nada más y con el mismo mecanismo que el gateway.

---

## 3. Políticas

| Regla | Dueño | Qué comprueba |
|---|---|---|
| P14 invertida, anotaciones de captura, UID 1337 | `policy-gatekeeper` | Como en S1 §5, con `istio-ingress` en lugar de `envoy-gateway-system` |
| `Gateway` clase `istio`, `EnvoyFilter`, `AuthorizationPolicy` `CUSTOM` | `gateway-istio-gke`, `mesh-istio-gke` | Como en A2 §5 |
| `url` de `TrafficExtension` | `mesh-istio-gke` | Como en A1 §5 |
| **G1:** sidecar en `_rendered/` | conftest | Como en S1 §5 |

`EnvoyExtensionPolicy` deja de existir: no hay Envoy Gateway.

---

## 4. Tetragon y NeuVector

Como en S1 §6. El gateway es un pod `proxyv2` más: Tetragon admite sus binarios por digest y NeuVector aprende sus conexiones. NeuVector ve HTTP en el loopback de cada pod con sidecar **(VF5)**, y es la variante donde su inspección L7 tiene más alcance.

---

## 5. Ejecución y upgrades

| Paso | Contenido | Criterio de salida |
|---|---|---|
| 1 | Tetragon (`Post`) y NeuVector (Discover) | Eventos en Loki; línea base sin mesh |
| 2 | istiod, istio-cni, post-renderer; P14 en `dryrun` | `_rendered/` con sidecar; G0 y G1 en verde |
| 3 | `gateway-istio-gke` y `gcp-qa-edge` al NEG nuevo | SonarQube por el gateway de Istio; A2 VU1 y VU2 |
| 4 | Consumidores uno a uno, Keycloak a 8080 | STRICT en cada uno; S1 VV4 |
| 5 | Coraza en `DetectionOnly`, `oauth2-proxy` para NeuVector, bloqueo por ruta | Dos semanas sin falsos positivos |

**Upgrades.** Un solo plano de control: la revisión canaria de istiod lleva el gateway, los sidecars y el Wasm de Coraza en el mismo PR. Es el upgrade de mayor alcance de las cuatro variantes: reinicia todo `qa`, el gateway incluido, y por eso se despliega por namespace con el gateway el último (RY1).

---

## 6. Cambios a otros documentos

| Documento | Cambio | Estado |
|---|---|---|
| `CLAUDE.md` | "Envoy Gateway para ingress" reabierta y sustituida | Pendiente de la elección |
| `istio-qa` | Modo sidecar; P14 invertida | Pendiente de la elección |
| `envoy-gateway-qa` | Sustituida (A2 §7) | Pendiente de la elección |
| `source-hydration` | Post-renderer de inyección (S1 §9) | Pendiente de la elección |
| `edge-qa`, consumidores, `keycloak-qa`, `gatekeeper-qa`, `postgres-cloudsql` | Los de A2 §7 y S1 §9 | Pendiente de la elección |

---

## 7. Decisiones

| # | Decisión | Estado | Recomendación | Alternativa |
|---|---|---|---|---|
| DY1 | Combinación | Propuesta | Elegir S2 solo si A1 VJ3 o VF1 lo exigen (`mesh-options-qa` §6) | Elegirla de partida por madurez |
| DY2 | Inyección del gateway | Propuesta | Plantilla `gateway` del inyector, por webhook, solo en `istio-ingress` | Gateway desplegado con Helm e inyectado en la hidratación |
| DY3 | Coraza fuera de los críticos | Propuesta | Solo con `waf-critical` | En todos los sidecars |

---

## 8. Riesgos candidatos

| # | Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|---|
| RY1 | **Un upgrade de istiod rompe a la vez el gateway y los sidecars**: un solo plano de control para todo | Media en cada upgrade | Crítico — `qa` sin borde ni mesh | Revisión canaria; gateway el último; reversión por revisión |
| RY2 | **Coraza en muchos sidecars** multiplica la latencia y la memoria | Media si se extiende | Medio | `waf-critical` como condición; coste medido (VF7) |
| — | Los de S1 (RV1–RV5, con `istio-ingress`) y A2 (RU1–RU4) | — | — | Allí |

---

## 9. Verificaciones

| # | Verificación | Resultado que la cierra |
|---|---|---|
| VY1 | Gateway de Istio con el webhook limitado a `istio-ingress` | istiod crea los pods del gateway con proxy; un pod de otro namespace con la etiqueta lo rechaza P14 |
| VY2 | Upgrade canario completo | Revisión nueva con gateway y sidecars; vuelta atrás a la anterior sin corte del borde |
| — | Las de S1 (VV1–VV6) y A2 (VU1–VU5) | — |

---

## 10. Plan

| Fase | Contenido | Criterio de salida |
|---|---|---|
| 0 | VF1, S1 VV1–VV2, A2 VU1–VU2, VY1 en un entorno efímero | Un consumidor con sidecar por el gateway de Istio en STRICT |
| 1 | Pasos 1–3 de §5 | Sus criterios |
| 2 | Pasos 4–5 | Dos semanas sin falsos positivos; VY2 |

Esfuerzo añadido sobre `istio-qa`: 7 días, la suma de S1 y del cambio de gateway de A2.
