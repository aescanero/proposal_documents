# A2 · Istio ambient con el gateway de Istio — Coraza, waypoint crítico, Tetragon y NeuVector

| | |
|---|---|
| **Estado** | Propuesta · revisión 1 · variante **A2** de [`mesh-options-qa`](../mesh-options-qa/README.md) |
| **Alcance** | A1 con el gateway de Istio en lugar de Envoy Gateway: la implementación de Gateway API de Istio como proveedor de `ingress`, lo que se gana (un plano de control, un formato de Coraza, sin `PERMISSIVE` delante del gateway) y lo que se pierde (`SecurityPolicy` OIDC, límites de tasa, la operación ya diseñada de Envoy Gateway) |
| **Por qué ahora** | Es la comparación que decide si Envoy Gateway sigue siendo el gateway una vez que hay un mesh con su propio gateway |
| **Especificación de referencia** | `istio-qa` (base), [`mesh-ambient-envoy-gateway-qa`](../mesh-ambient-envoy-gateway-qa/README.md) (A1: waypoint de Keycloak, Tetragon, NeuVector), `envoy-gateway-qa` (lo que se sustituye), `edge-qa` |
| **Diagramas** | `diagrams/*.mmd` (fuente Mermaid) y `diagrams/*.svg` (renderizados). `diagrams/01-presentation-blocks.svg` (1920×1080, para presentaciones) se genera con `01-presentation-blocks.py`, no con Mermaid |
| **Identificadores locales** | Decisiones `DU1…`, riesgos candidatos `RU1…`, verificaciones `VU1…` |

**Reabre una decisión de `CLAUDE.md`:** "Envoy Gateway para ingress". Si se elige A2, esa fila cambia en el mismo PR, con el motivo de §0.

![A2 en bloques](diagrams/01-presentation-blocks.svg)

Fuente: [`diagrams/01-presentation-blocks.py`](diagrams/01-presentation-blocks.py) — vista de presentación; el detalle está en §1–§6.

---

## 0. Qué cambia respecto a A1

| Pieza | A1 | A2 |
|---|---|---|
| Proveedor de `ingress` | `gateway-envoy-gke` | **`gateway-istio-gke`** (nuevo): `GatewayClass` `istio`, desplegado por istiod |
| Planos de control | istiod y Envoy Gateway | **istiod** |
| Tramo GLB → gateway | `PERMISSIVE` en `envoy-gateway-system` (R77) | **Sin excepción**: el gateway de Istio no lo captura ztunnel; recibe en claro y habla HBONE con los backends con su propia identidad |
| Coraza | Dynamic module en el gateway y Wasm en el waypoint | **Wasm en los dos**, con la misma `TrafficExtension` |
| OIDC en el gateway | `SecurityPolicy` nativa | `oauth2-proxy` con `AuthorizationPolicy` `CUSTOM` (§2) |
| Waypoint de Keycloak, Tetragon, NeuVector | A1 §1, §4 | Igual |

**El motivo para reabrir.** Envoy Gateway se eligió como implementación de referencia de Gateway API con OIDC nativo, cuando no había mesh. Con Istio en el cluster, su gateway habla el mismo protocolo, la misma identidad y la misma política que el resto del mesh. A2 mide si eso compensa lo que se pierde.

![El camino de una petición](diagrams/02-traffic-path.svg)

Fuente: [`diagrams/02-traffic-path.mmd`](diagrams/02-traffic-path.mmd)

---

## 1. El gateway de Istio

| Aspecto | Diseño |
|---|---|
| Objeto | `Gateway` `qa` con `gatewayClassName: istio` en el namespace **`istio-ingress`**, generado por `gateway-istio-gke` |
| Despliegue | Automático por istiod a partir del `Gateway`; réplicas, recursos, afinidad y PDB por `spec.infrastructure.parametersRef` (un `ConfigMap` del arquetipo) |
| Service | `ClusterIP`, nunca `LoadBalancer`: la anotación `networking.istio.io/service-type: ClusterIP` en el `Gateway`. Sin ella istiod crea un `LoadBalancer` y P5 lo deniega |
| NEG | La anotación `cloud.google.com/neg` propagada al Service por `spec.infrastructure.annotations` **(verificar, VU1)**. El nombre sigue siendo determinista: `ig-qa-neg` |
| Salud vista desde el GLB | Puerto 15021, `/healthz/ready`: la salida `health_check` del contrato cambia |
| Identidad | El gateway tiene la suya (`istio-ingress/sa/qa-istio`): las `AuthorizationPolicy` de los backends la admiten por principal, como admitían la de Envoy Gateway |
| IP del cliente | `numTrustedProxies: 1` para leer `X-Forwarded-For` del GLB (`envoy-gateway-qa` §2.4) |
| Pool | `system`: es de capa 3, dueño por P11 |

---

## 2. Lo que se pierde y cómo se sustituye

| Función en `envoy-gateway-qa` | En A2 | Coste |
|---|---|---|
| `SecurityPolicy` OIDC (`oidc-security-policy`) | `oauth2-proxy` en `istio-ingress` y una `AuthorizationPolicy` `CUSTOM` por ruta que lo pida | Un servicio más que operar; ningún consumidor de `qa` lo pide hoy, la consola de NeuVector sí (`mesh-options-qa` §4) |
| `SecurityPolicy` JWT (`jwt-auth`) | `RequestAuthentication` y `AuthorizationPolicy`, nativas | Ninguno |
| `BackendTrafficPolicy`: timeouts | `HTTPRoute` `timeouts.request` (canal estándar). Los 120 s de SonarQube se mantienen | Ninguno |
| `BackendTrafficPolicy`: límite de tasa local | Solo con `EnvoyFilter`, reservado a la plataforma. El trait `local-rate-limit` **no** se ofrece | Se pierde para los tenants |
| Tamaño del cuerpo (`envoy-gateway-qa` §2.3) | `EnvoyFilter` de la plataforma, un único valor por gateway | Sin valor por ruta |
| `BackendTLSPolicy` (`backend-tls`) | Innecesaria dentro del mesh; para un backend fuera del mesh, soporte de Istio por verificar (`mesh-options-qa` VF6) | — |
| `EnvoyProxy`, `ClientTrafficPolicy` | `parametersRef` y `ProxyConfig` | Menos superficie, menos control |

### 2.1 El contrato `ingress`

| Salida | `gateway-envoy-gke` (3.2.0) | `gateway-istio-gke` |
|---|---|---|
| `gateway_namespace` | `envoy-gateway-system` | `istio-ingress` |
| `security_policy_label` | Sí | **No existe** |
| `neg_name` | `eg-qa-neg` | `ig-qa-neg` |
| `health_check` | Puerto del proxy, `/ready` | `{ port: 15021, path: "/healthz/ready" }` |

Quitar una salida es un cambio **MAJOR** (AM §4.5): `ingress` **4.0.0**. Cada consumidor que pide `ingress` `^3` cambia su manifiesto en el mismo PR que el binding.

---

## 3. Coraza en un solo formato

| Punto | Objeto |
|---|---|
| Gateway | `TrafficExtension` con `targetRefs` al `Gateway` `qa` |
| Waypoint de Keycloak | `TrafficExtension` con `targetRefs` al `Gateway` `waypoint` (A1 §1) |

El mismo Wasm por digest y la misma configuración, generada desde `waf/`. VF3 se reduce a comprobar el Wasm. Las exclusiones siguen acotadas al hostname del consumidor (A1 RJ1).

---

## 4. El ciclo de arranque de Keycloak

La trampa de `CLAUDE.md` se mantiene con otros objetos: la ruta de Keycloak no lleva la `AuthorizationPolicy` `CUSTOM` de `oauth2-proxy`, y `oauth2-proxy` descubre el emisor por el Service interno de Keycloak, no por el hostname público. Sin las dos cosas, un entorno en frío no arranca.

---

## 5. Políticas

| Regla | Dueño | Qué comprueba |
|---|---|---|
| `Gateway` con clase `istio` | `gateway-istio-gke` (kinds reservados) | Solo el suyo, en `istio-ingress`, con `service-type: ClusterIP` |
| `EnvoyFilter` | `mesh-istio-gke` | Solo de la plataforma, en `istio-ingress` o `istio-system` |
| `AuthorizationPolicy` `CUSTOM` | `gateway-istio-gke` | Solo en `istio-ingress`, generada por el arquetipo |
| P5 | `policy-gatekeeper` | Sin cambio: atrapa un `LoadBalancer` creado por istiod si falta la anotación |
| Las de A1 §5 | — | Igual, salvo `EnvoyExtensionPolicy`, que deja de existir |

---

## 6. El arquetipo `gateway-istio-gke`

| Aspecto | Diseño |
|---|---|
| Capa | 3, `kind: catalog`, provee `ingress` 4.0.0 |
| Requiere | `cluster`, `policy` `[gatekeeper]`, `mesh` `^1.1.0` `[ambient, authz-policy]`, `certs` `[cert-manager]` (para `oauth2-proxy`) |
| Traits que ofrece | `gateway-api`, `http-route`, `cross-namespace-refgrant`, `jwt-auth`, `waf-coraza`; `oidc-security-policy` cuando `oauth2-proxy` esté desplegado (DU3) |
| Stacks | `gateway` (namespace, `Gateway`, `parametersRef`, `NetworkPolicy`) y `oauth2-proxy` |
| Orden | Después de `gcp-qa-mesh-control-plane`; `gcp-qa-edge` después de `gateway` (el NEG) |

**Requiere `mesh`.** En A1, `mesh` no podía requerir `ingress` porque el Gateway requería `mesh`. En A2 el gateway es parte del mesh: `gateway-istio-gke` requiere `mesh` y nada del mesh requiere `ingress`. No hay ciclo.

---

## 7. Cambios a otros documentos

| Documento | Cambio | Estado |
|---|---|---|
| `CLAUDE.md` | "Envoy Gateway para ingress" reabierta y sustituida | Pendiente de la elección |
| `envoy-gateway-qa` | Sustituida por esta propuesta; su §2 (timeouts, IP del cliente) se conserva como requisitos | Pendiente de la elección |
| `edge-qa` | NEG `ig-qa-neg`; health check en 15021 | Pendiente de la elección |
| Consumidores (Keycloak, SonarQube, monitorización) | `ingress` `^4.0.0` | Pendiente de la elección |
| Las de A1 §8, salvo `envoy-gateway-qa` | — | Pendiente de la elección |

---

## 8. Decisiones

| # | Decisión | Estado | Recomendación | Alternativa |
|---|---|---|---|---|
| DU1 | Gateway | Propuesta | Gateway de Istio con despliegue automático | Despliegue manual del gateway con Helm |
| DU2 | Namespace | Propuesta | `istio-ingress`, separado de `istio-system` | En `istio-system` |
| DU3 | OIDC | Propuesta | `oauth2-proxy` solo cuando alguien lo pida (la consola de NeuVector lo pide) | Ninguno: consola por port-forward |
| DU4 | Límite de tasa | Propuesta | No se ofrece a los tenants | `EnvoyFilter` por consumidor, revisado por la plataforma |

---

## 9. Riesgos candidatos

| # | Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|---|
| RU1 | **Un `LoadBalancer` creado por istiod**: el gateway expuesto fuera del GLB y de Cloud Armor | Media sin la anotación | Crítico | Anotación generada; P5; regla de kinds reservados |
| RU2 | **`oauth2-proxy` mal configurado**: una ruta con OIDC que deja pasar sin sesión | Media | Alto | `AuthorizationPolicy` `CUSTOM` generada; prueba que espera 302 sin sesión |
| RU3 | **Un `EnvoyFilter` de la plataforma rompe con un upgrade de Istio**: la API de Envoy por debajo cambia | Media en cada upgrade | Medio | Los mínimos `EnvoyFilter`; probados en la revisión canaria |
| RU4 | **El NEG no se crea** porque la anotación no llega al Service | Media hasta VU1 | Alto — el borde sin backends | VU1 en la fase 0; `after` de `gcp-qa-edge` |

---

## 10. Verificaciones

| # | Verificación | Resultado que la cierra |
|---|---|---|
| VU1 | NEG por `spec.infrastructure.annotations` | El Service del gateway lleva la anotación; el NEG existe por zona con los pods del gateway |
| VU2 | GLB → gateway en claro con el mesh STRICT | Los GFE llegan a 8080 sin excepción `PERMISSIVE` |
| VU3 | `oauth2-proxy` con `CUSTOM` | Sin sesión: 302 a Keycloak; con sesión: 200; la ruta de Keycloak, sin redirección |
| VU4 | Timeouts por `HTTPRoute` | El envío de análisis de SonarQube de 110 s termina |
| VU5 | `TrafficExtension` en el gateway | Coraza registra y bloquea como en el waypoint (`mesh-options-qa` VF2) |

---

## 11. Plan

| Fase | Contenido | Criterio de salida |
|---|---|---|
| 0 | VF1, VU1, VU2 en un entorno efímero | El borde llega al gateway de Istio con el mesh STRICT |
| 1 | `istio-qa` fases 1–2, Tetragon y NeuVector | Sus criterios |
| 2 | `gateway-istio-gke` y `gcp-qa-edge` al NEG nuevo | SonarQube por el gateway |
| 3 | Keycloak (waypoint, 8080), Coraza en `DetectionOnly`, `oauth2-proxy` para NeuVector | VU3, A1 VJ2 |
| 4 | Bloqueo por ruta | Dos semanas sin falsos positivos |
