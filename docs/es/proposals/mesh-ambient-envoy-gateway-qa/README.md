# A1 · Istio ambient con Envoy Gateway — Coraza, waypoint crítico, Tetragon y NeuVector

| | |
|---|---|
| **Estado** | Propuesta · revisión 1 · variante **A1** de [`mesh-options-qa`](../mesh-options-qa/README.md), recomendada allí (DF1) |
| **Alcance** | Lo que A1 añade a [`istio-qa`](../istio-qa/README.md): Coraza en Envoy Gateway, un waypoint con Coraza y política L7 delante de Keycloak, el tramo del mesh de Keycloak en HTTP, y Tetragon y NeuVector con el plano de datos ambient |
| **Por qué ahora** | Es la variante que no reabre ninguna decisión de `CLAUDE.md`. Con esta propuesta, `istio-qa` más la capa común de `mesh-options-qa` §1–§4 quedan concretados para ambient con Envoy Gateway |
| **Especificación de referencia** | `istio-qa` (base), `mesh-options-qa` (capa común y comparación), `envoy-gateway-qa`, `keycloak-qa`, `gatekeeper-qa` |
| **Diagramas** | `diagrams/*.mmd` (fuente Mermaid) y `diagrams/*.svg` (renderizados). `diagrams/01-presentation-blocks.svg` (1920×1080, para presentaciones) se genera con `01-presentation-blocks.py`, no con Mermaid |
| **Identificadores locales** | Decisiones `DJ1…`, riesgos candidatos `RJ1…`, verificaciones `VJ1…` |

![A1 en bloques](diagrams/01-presentation-blocks.svg)

Fuente: [`diagrams/01-presentation-blocks.py`](diagrams/01-presentation-blocks.py) — vista de presentación; el detalle está en §1–§7.

---

## 0. Qué añade a `istio-qa`

| Pieza | En `istio-qa` | En A1 |
|---|---|---|
| Plano de datos | ztunnel por nodo, sin waypoints | Igual, más **un waypoint** en `keycloak` (§1) |
| Gateway | Envoy Gateway, `PERMISSIVE` en 8080 y readiness (VS2) | Igual, más **Coraza** como dynamic module (§2) |
| Envoy → Keycloak | TLS de la aplicación en 8443 dentro del mTLS del mesh | **HTTP en 8080** dentro del mTLS del mesh, para que el waypoint vea la petición (§1.2) |
| Runtime | — | Tetragon y NeuVector (`mesh-options-qa` §3–§4), con los matices de ambient (§4) |

![El camino de una petición](diagrams/02-traffic-path.svg)

Fuente: [`diagrams/02-traffic-path.mmd`](diagrams/02-traffic-path.mmd)

---

## 1. El waypoint de Keycloak

### 1.1 Diseño

| Aspecto | Diseño |
|---|---|
| Quién lo pide | El manifiesto de Keycloak: `requires: mesh` con `traits: [ambient, authz-policy, waypoint, waf-critical]` |
| Quién lo crea | El generador del mesh (`istio-qa` §2.2): `Gateway` `waypoint`, clase `istio-waypoint`, en el namespace `keycloak`; nunca el tenant |
| Enganche | Etiqueta del namespace `istio.io/use-waypoint: waypoint`, emitida por `gen_tenant_namespace` |
| Réplicas | 2, con PDB `minAvailable: 1`, en el pool `apps` (`keycloak` no es dueño de `system`, P11) |
| Recursos | 100m / 128 MiB de petición, 512 MiB de límite **(medir, VJ5)** |
| Política L7 | `AuthorizationPolicy` con `targetRefs` al Service `keycloak`: `/admin/` y `/realms/master/` **denegados** a todo principal salvo el del reconciliador (`qa-keycloak-config`); el resto según `allow-callers` |
| Coraza | `TrafficExtension` con `targetRefs` al `Gateway` `waypoint`, en `DetectionOnly` (`mesh-options-qa` §2.3) |

**Lo que cambia para Keycloak.** Hoy `/admin/` y `/realms/master/` no se enrutan desde el Gateway (`keycloak-qa` §8.1), pero cualquier pod con permiso de red hacia el Service puede llamarlos. El waypoint cierra ese camino interno por identidad, no por IP.

### 1.2 Por qué el tramo del mesh va en HTTP

El waypoint lee HTTP. Si Keycloak sirve TLS propio en 8443, el waypoint recibe bytes cifrados: ni la `AuthorizationPolicy` L7 ni Coraza pueden ver la ruta. Por eso, en A1:

| Tramo | Antes | En A1 |
|---|---|---|
| Envoy → Keycloak | `BackendTLSPolicy` a 8443, verificando `internal-ca-bundle` | HTTP a **8080**, dentro del mTLS del mesh (ztunnel → waypoint → ztunnel) |
| Otros llamantes → Keycloak | 8443 | 8080 por el mesh |
| Fuera del mesh → Keycloak | 8443 permitido por `NetworkPolicy` | **Ninguno**: la `NetworkPolicy` admite solo el 15008 y las sondas; STRICT rechaza lo que no lleve identidad **(verificar, VJ4)** |

El certificado `.svc` de Keycloak (`cert-manager-qa`) deja de usarse en ese tramo. Se conserva mientras exista algún cliente fuera del mesh y se retira después.

---

## 2. Coraza en Envoy Gateway

| Aspecto | Diseño |
|---|---|
| Mecanismo | `EnvoyExtensionPolicy` con un **dynamic module** de Envoy (`coraza-waf`) |
| Entrega del módulo | Un `initContainer` en los proxies (vía `EnvoyProxy`) copia el `.so` desde una imagen del Artifact Registry por digest a un `emptyDir`. Lo cubre P2. Se descarta el volumen de imagen mientras no sea GA en la versión de GKE de `qa` |
| Política | **Una sola** `EnvoyExtensionPolicy` sobre el `Gateway` `qa`, generada por `gateway-envoy-gke`. Envoy Gateway admite una política por objetivo, y una política por ruta haría que los consumidores compitieran por ella |
| Reglas | El CRS 4 de `mesh-options-qa` §2.3 más las exclusiones de cada consumidor, **acotadas a su propio hostname** (G1, RJ1) |
| Modo | `DetectionOnly`; el bloqueo se activa por hostname y ruta |
| Versión | Envoy Gateway y Envoy con dynamic modules soportados **(verificar en la versión fijada, VJ1)** |

R77 sigue: `envoy-gateway-system` lleva `PERMISSIVE` en 8080 y readiness (`istio-qa` §7, VS2).

---

## 3. Dos formatos de Coraza, una fuente

| Punto | Formato | Generado desde |
|---|---|---|
| Envoy Gateway | Directivas para el dynamic module | `waf/` del repositorio de despliegue: CRS 4, ajustes y exclusiones por consumidor |
| Waypoint de Keycloak | Configuración del Wasm en la `TrafficExtension` | La misma fuente |

El mismo corpus de pruebas del CRS (`go-ftw`) se ejecuta contra los dos en el entorno efímero de la fase 0 y en cada cambio de versión de Coraza o del CRS (`mesh-options-qa` VF3). Un resultado distinto entre los dos bloquea el cambio.

---

## 4. Tetragon y NeuVector con ambient

| Aspecto | Diseño |
|---|---|
| Tetragon y ztunnel | Las `TracingPolicy` excluyen por digest de imagen a ztunnel, istio-cni y el waypoint: modifican la red del pod y abren conexiones por diseño |
| NeuVector y HBONE | El enforcer ve conexiones a 15008 cifradas, no las peticiones. La línea base de red de NeuVector se aprende en Discover con ztunnel ya activo, o marcará todo el mesh como anómalo (`mesh-options-qa` VF5) |
| NeuVector y el waypoint | El waypoint es un pod: NeuVector aprende sus conexiones como las de cualquier otro |
| Orden | Tetragon y NeuVector antes que el mesh (`mesh-options-qa` §8.4), para tener la línea base sin mesh y compararla |

---

## 5. Políticas

| Regla | Dueño | Qué comprueba |
|---|---|---|
| P14 | `policy-gatekeeper` | Como en `istio-qa` §11.2, más `istio.io/use-waypoint` solo en namespaces con el trait `waypoint` |
| `url` de `TrafficExtension` | `mesh-istio-gke` | Solo `oci://` del Artifact Registry de la landing zone con `@sha256:` (`mesh-options-qa` RF2) |
| `EnvoyExtensionPolicy` | `gateway-envoy-gke` (kinds reservados, ampliada) | Solo la generada por el arquetipo, en `envoy-gateway-system` |
| `tetragon` y `neuvector` en §5.2 | `policy-gatekeeper` abre el hueco; cada arquetipo lo acota | Imágenes por digest; fuera de P13 |
| **G1:** exclusiones de Coraza | conftest | Cada exclusión lleva un hostname que pertenece al consumidor que la declara |
| **G1:** Keycloak sin TLS en 8080 | conftest | El puerto 8080 de Keycloak solo aparece en la `NetworkPolicy` como destino del mesh, nunca con un `ipBlock` |

---

## 6. Manifiestos y contratos

| Objeto | Cambio |
|---|---|
| Contrato `mesh` | 1.0.0 → **1.1.0**: trait nuevo `waf-critical` (el proveedor pone Coraza en el punto L7) |
| Contrato `ingress` | 3.2.0 → **3.3.0**: trait nuevo `waf-coraza` (WAF por ruta en el gateway) |
| Manifiesto de Keycloak | `requires: mesh` con `[ambient, authz-policy, waypoint, waf-critical]`; `ingress` sin `backend-tls` para su propia ruta |
| Arquetipos nuevos | `runtime-tetragon` y `runtime-neuvector`, capa 3 (`mesh-options-qa` §7) |

---

## 7. Ejecución

| Paso | Contenido | Criterio de salida |
|---|---|---|
| 1 | Tetragon (`Post`) y NeuVector (Discover) | Eventos en Loki; línea base inicial |
| 2 | `istio-qa` fases 1–3 | Su criterio de §12.1 |
| 3 | Keycloak a 8080 por el mesh y su waypoint | VJ2 y VJ4 |
| 4 | Coraza en el gateway y en el waypoint, `DetectionOnly` | Registros en Loki por regla y ruta |
| 5 | Bloqueo por ruta, NeuVector a Monitor | Dos semanas sin falsos positivos |

**Upgrades.** El waypoint sigue a istiod (revisión canaria). El módulo de Coraza en Envoy Gateway sube con un despliegue gradual de los proxies; el Wasm del waypoint, con un cambio de digest en la `TrafficExtension`. Los dos en el mismo PR, con VF3 en verde.

---

## 8. Cambios a otros documentos

| Documento | Cambio | Estado |
|---|---|---|
| `istio-qa` | Waypoint de Keycloak; contrato `mesh` 1.1.0 | Pendiente de la elección |
| `envoy-gateway-qa` | Coraza; contrato `ingress` 3.3.0; `EnvoyExtensionPolicy` reservada | Pendiente de la elección |
| `keycloak-qa` | 8080 por el mesh; sin `BackendTLSPolicy` en su ruta; el waypoint en §8 | Pendiente de la elección |
| `gatekeeper-qa` | P14 ampliada; `tetragon` y `neuvector` en §5.2 | Pendiente de la elección |
| Registro | Traits `waf-critical` y `waf-coraza`; capacidades de runtime | Pendiente de la elección |

---

## 9. Decisiones

| # | Decisión | Estado | Recomendación | Alternativa |
|---|---|---|---|---|
| DJ1 | Waypoints | Propuesta | Solo Keycloak el primer día | Uno por namespace del mesh |
| DJ2 | TLS de Keycloak en el tramo del mesh | Propuesta | HTTP a 8080 dentro del mTLS del mesh | Mantener 8443 y renunciar a la L7 y a Coraza en el waypoint |
| DJ3 | Entrega del módulo de Coraza | Propuesta | `initContainer` desde una imagen por digest | Volumen de imagen de Kubernetes |
| DJ4 | Política de Coraza en el gateway | Propuesta | Una por `Gateway`, generada con las exclusiones de todos | Una por `HTTPRoute` |
| DJ5 | Rutas de administración de Keycloak | Propuesta | Denegadas en el waypoint salvo al reconciliador | Solo la `NetworkPolicy` |

---

## 10. Riesgos candidatos

| # | Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|---|
| RJ1 | **La exclusión de un consumidor debilita a otro**: el conjunto de reglas del gateway es compartido | Media sin la regla | Alto | Exclusiones acotadas al hostname del consumidor; G1 |
| RJ2 | **El waypoint caído deja a Keycloak sin llamantes del mesh** | Baja | Alto — sin login en las aplicaciones | 2 réplicas, PDB, alerta de waypoint sin endpoints |
| RJ3 | **Keycloak en HTTP alcanzable fuera del mesh** | Baja con STRICT | Crítico — credenciales en claro dentro de la VPC | STRICT; `NetworkPolicy` solo 15008; regla G1; VJ4 |
| RJ4 | **El módulo y el Wasm de Coraza divergen** | Media en cada versión | Medio | Mismo corpus de pruebas en los dos (VF3) |

---

## 11. Verificaciones

| # | Verificación | Resultado que la cierra |
|---|---|---|
| VJ1 | Coraza como dynamic module en la versión fijada de Envoy Gateway | Una petición del CRS se registra en `DetectionOnly` y se bloquea en bloqueo |
| VJ2 | Política L7 en el waypoint | `/admin/` desde Grafana: 403; desde el reconciliador: 200 |
| VJ3 | Inventario de L7 | Cuántos servicios necesitarían waypoint en 12 meses; si son la mayoría, se reconsidera S2 (`mesh-options-qa` §6) |
| VJ4 | Keycloak 8080 sin identidad | Un pod sin mesh no conecta; un pod del mesh sin permiso recibe RBAC denegado |
| VJ5 | Coste del waypoint | Recursos medidos con la carga de `qa` |

---

## 12. Plan

Las fases de `istio-qa` §17 con los pasos de §7 intercalados: fase 0 añade VF1, VF3, VF4, VF5 y VJ1; la fase 3 incluye el paso 3 de §7; la fase 4 incluye los pasos 4 y 5. Esfuerzo añadido: 3 días.
