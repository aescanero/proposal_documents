# S1 · Istio sidecar con Envoy Gateway — Coraza, sidecar crítico, Tetragon y NeuVector

| | |
|---|---|
| **Estado** | Propuesta · revisión 1 · variante **S1** de [`mesh-options-qa`](../mesh-options-qa/README.md) |
| **Alcance** | `istio-qa` con el plano de datos en modo sidecar en lugar de ambient, y Envoy Gateway como gateway: la inyección del sidecar en la hidratación, P14 invertida, los proxies de Envoy Gateway con sidecar, Jobs y migraciones, la convivencia con el proxy de Cloud SQL, y Coraza en el sidecar de Keycloak |
| **Por qué ahora** | Es la variante que da L7 en todos los servicios sin reabrir "Envoy Gateway para ingress", y la salida si VF1 descarta ztunnel en el Dataplane V2 pero istio-cni funciona |
| **Especificación de referencia** | `istio-qa` (identidad, autorización, CA), [`mesh-ambient-envoy-gateway-qa`](../mesh-ambient-envoy-gateway-qa/README.md) (A1: Coraza en Envoy Gateway, Keycloak en 8080), `source-hydration` (`_rendered/`), `envoy-gateway-qa`, `gatekeeper-qa` |
| **Diagramas** | `diagrams/*.mmd` (fuente Mermaid) y `diagrams/*.svg` (renderizados). `diagrams/01-presentation-blocks.svg` (1920×1080, para presentaciones) se genera con `01-presentation-blocks.py`, no con Mermaid |
| **Identificadores locales** | Decisiones `DV1…`, riesgos candidatos `RV1…`, verificaciones `VV1…` |

![S1 en bloques](diagrams/01-presentation-blocks.svg)

Fuente: [`diagrams/01-presentation-blocks.py`](diagrams/01-presentation-blocks.py) — vista de presentación; el detalle está en §1–§7.

---

## 0. Qué cambia respecto a A1

| Pieza | A1 | S1 |
|---|---|---|
| Plano de datos | ztunnel por nodo; waypoint en Keycloak | **Un sidecar `istio-proxy` por pod** del mesh, como sidecar nativo (§1) |
| Redirección del tráfico | istio-cni hacia ztunnel | istio-cni dentro del pod (sin `istio-init` con `NET_ADMIN`) |
| Dónde entra el sidecar | — | **En la hidratación**: `_rendered/` lo muestra y `gator` lo evalúa (§2, DV1) |
| L7 y Coraza | Solo en el waypoint | Posibles en cualquier sidecar; Coraza el primer día solo en el de Keycloak (§4) |
| Envoy Gateway | `PERMISSIVE` en 8080 y readiness (R77) | Proxies con sidecar y entrada excluida: el GLB llega a Envoy sin pasar por el mesh (§3) |
| P14 | Ambient sí, sidecar no | **Invertida**: sidecar sí, ambient no (§5) |
| Keycloak en 8080 por el mesh, Tetragon, NeuVector | A1 §1.2, §4 | Igual, con los matices de §6 |

![El camino de una petición](diagrams/02-traffic-path.svg)

Fuente: [`diagrams/02-traffic-path.mmd`](diagrams/02-traffic-path.mmd)

---

## 1. El plano de datos

| Aspecto | Diseño |
|---|---|
| Modo | Sidecar con **istio-cni**: el pod no lleva `istio-init` ni `NET_ADMIN`, y cumple PSS `restricted`. istio-cni sigue en `istio-node`, privilegiado, como en `istio-qa` §6 |
| Sidecar nativo | `istio-proxy` como `initContainer` con `restartPolicy: Always` (Kubernetes ≥1.29): arranca antes que la aplicación, para después y deja terminar a los Jobs (§7) |
| Imagen | `proxyv2` del Artifact Registry de la landing zone **por digest**, fijada en la configuración de inyección; la cubre P2 |
| Recursos | 100m / 128 MiB de petición y 256 MiB de límite por defecto; anotaciones de recursos solo dentro de un rango (P4) **(medir, VF7)** |
| Identidad | La misma: `spiffe://<trust domain>/ns/<ns>/sa/<ksa>`, firmada por istio-csr (`istio-qa` §3) |
| Entrada | El sidecar captura los puertos de la aplicación; STRICT rechaza lo que no lleve mTLS. La `NetworkPolicy` admite el puerto de la aplicación desde los namespaces del mesh y el 15020 para las sondas reescritas **(verificar, VV1)** |
| Salida | Capturada salvo las exclusiones de la plataforma (§7): metadata server de GKE y proxy de Cloud SQL |

**El agujero del UID 1337.** El sidecar no captura el tráfico de salida de los procesos con el UID del proxy (1337). Un contenedor de la aplicación que corra con ese UID sale del mesh sin mTLS ni `AuthorizationPolicy`. Gatekeeper rechaza `runAsUser: 1337` y `runAsGroup: 1337` en todo contenedor salvo `istio-proxy` (§5, RV1).

---

## 2. Inyección en la hidratación

| Aspecto | Diseño |
|---|---|
| Herramienta | `istioctl kube-inject` como **post-renderer de Helm**, con la versión de `istioctl` fijada con `mise` |
| Configuración | `inject-config.yaml`, `mesh-config.yaml` y `values.json` de la revisión de istiod, **generados** por el generador del mesh desde la versión fijada, no leídos del cluster: la vista previa no necesita acceso al cluster |
| En la hidratación | `ci/hydrate.sh` ejecuta `helm template` con el mismo post-renderer: el sidecar aparece en `_rendered/<release>.yaml` y `gator` lo evalúa en G1 |
| En el despliegue | `helm_release` con un bloque `postrender` que llama al mismo binario con los mismos ficheros **(verificar, VV2)** |
| Comprobación | El despliegue ya compara `helm get manifest` con `_rendered/` (`source-hydration` DH7): un sidecar distinto del revisado falla el despliegue |
| Webhook de inyección | Instalado, limitado por `objectSelector` a la etiqueta `sidecar.istio.io/inject: "true"`, que P14 reserva a `envoy-gateway-system` (§3). Ningún namespace lleva `istio-injection` |

**Lo que cuesta.** La configuración de inyección pertenece a la revisión de istiod. Subir Istio cambia `_rendered/` de **todos** los consumidores del mesh: un PR los toca a todos. Es justo lo que DV1 busca, que el cambio de sidecar se vea, pero el PR es grande y se despliega por revisión canaria (§8).

**La alternativa, el webhook.** Sin post-renderer, el webhook de istiod inyecta en la admisión. Gatekeeper sigue viendo el pod mutado, porque los webhooks de mutación van antes que los de validación, pero lo revisado en `_rendered/` deja de ser lo que corre. Con `failurePolicy: Fail`, istiod caído impide crear pods del mesh; con `Ignore`, crea pods sin sidecar que STRICT deja aislados.

---

## 3. Envoy Gateway con sidecar

| Aspecto | Diseño |
|---|---|
| Por qué un sidecar | Para hablar mTLS con los backends con identidad propia (`envoy-gateway-system/sa/envoy-qa-…`), que las `AuthorizationPolicy` admiten por principal |
| Cómo entra | Los pods los crea el controlador de Envoy Gateway en tiempo de ejecución, no un chart: no pasan por la hidratación. `EnvoyProxy` les pone `sidecar.istio.io/inject: "true"` y el webhook (§2) inyecta |
| Entrada excluida | `traffic.sidecar.istio.io/includeInboundPorts: ""`: el GLB llega a Envoy en claro y el health check también. **No hace falta `PERMISSIVE`**: R77 no aplica |
| Salida al mesh | Por el sidecar, con mTLS. `BackendTLSPolicy` sobra para los backends del mesh |
| Arranque | `holdApplicationUntilProxyStarts: true`: Envoy no recibe tráfico antes de que el sidecar tenga certificado |
| Coraza | Dynamic module en Envoy Gateway, como en A1 §2 |

La excepción a DV1 es una y está acotada: solo los pods de `envoy-gateway-system` pasan por el webhook, y P14 lo impone.

---

## 4. Coraza en el sidecar de Keycloak

| Aspecto | Diseño |
|---|---|
| Objeto | `TrafficExtension` con `selector` sobre las etiquetas de los pods de Keycloak, en el namespace `keycloak` |
| Wasm | El mismo de `mesh-options-qa` §2.2, por digest |
| Formato | Dos, como en A1 §3: dynamic module en el gateway y Wasm en el sidecar, desde la misma fuente `waf/` |
| Política L7 | `AuthorizationPolicy` con `selector` sobre Keycloak: `/admin/` y `/realms/master/` denegados salvo al reconciliador (A1 DJ5) |
| Tramo del mesh | HTTP en 8080 dentro del mTLS (`mesh-options-qa` DF7): el sidecar ve la petición en claro |

**Otros servicios.** Cualquier consumidor puede pedir `waf-critical` y recibe la `TrafficExtension` en su sidecar sin desplegar nada más. Es la diferencia con A1, donde cada servicio crítico añade un waypoint.

---

## 5. Políticas

| Regla | Dueño | Qué comprueba |
|---|---|---|
| **P14 invertida** | `policy-gatekeeper` | `istio.io/dataplane-mode` en ningún objeto. En un namespace cuyo arquetipo requiere `mesh`, todo pod lleva el sidecar `istio-proxy` (anotación `sidecar.istio.io/status` y el contenedor). `sidecar.istio.io/inject: "true"` solo en `envoy-gateway-system` |
| **Anotaciones de captura** | `policy-gatekeeper` | `traffic.sidecar.istio.io/*`, `proxy.istio.io/config` y `sidecar.istio.io/interceptionMode` solo con los valores que emite el generador. Un tenant que excluye un puerto sale del mesh (RV2) |
| **UID del proxy** | `policy-gatekeeper` | `runAsUser` y `runAsGroup` 1337 solo en `istio-proxy` (RV1) |
| P2 | `policy-gatekeeper` | Sin cambio: cubre `istio-proxy` y el `initContainer` del módulo de Coraza |
| P4 | `policy-gatekeeper` | Sin cambio: el sidecar lleva peticiones y límites |
| `url` de `TrafficExtension` | `mesh-istio-gke` | Como en A1 §5 |
| `EnvoyExtensionPolicy` | `gateway-envoy-gke` | Como en A1 §5 |
| **G1:** sidecar en `_rendered/` | conftest | Todo `Deployment`, `StatefulSet` y `Job` de un consumidor del mesh lleva `istio-proxy` en `_rendered/`; la regla falla si no evaluó ningún objeto |

---

## 6. Tetragon y NeuVector con sidecar

| Aspecto | Diseño |
|---|---|
| Tetragon | Las `TracingPolicy` de procesos admiten `pilot-agent` y `envoy` de la imagen `proxyv2` por digest en los pods del mesh; cualquier otro binario nuevo sigue la política |
| NeuVector | Ve el tráfico en claro entre la aplicación y el sidecar, en el loopback del pod **(verificar, `mesh-options-qa` VF5)**. Entre pods ve mTLS |
| Línea base | Aprendida con los sidecars ya inyectados: los procesos `pilot-agent` y `envoy` forman parte de cada pod |

---

## 7. Jobs, migraciones y Cloud SQL

| Caso | Diseño |
|---|---|
| Jobs y migraciones | El sidecar nativo termina cuando acaba el contenedor principal: el Job se completa. Sin sidecar nativo, el Job no termina nunca **(verificar con las migraciones de Keycloak y SonarQube, VV4)** |
| Hooks de Helm | Pasan por el post-renderer como el resto; van en `.hooks.yaml` (`source-hydration`) y llevan sidecar |
| Proxy de Cloud SQL | Su TLS propio hacia la instancia en 3307: el generador emite `traffic.sidecar.istio.io/excludeOutboundPorts: "3307"` en los consumidores con el trait `cloudsql`. Sin dependencia de orden entre los dos sidecars |
| Metadata server de GKE | `169.254.169.254/32` y `169.254.169.252/32` excluidos de la captura, o Workload Identity falla **(verificar, VV5)** |
| Salida fuera del mesh | Sin cambio respecto a `istio-qa`: el límite real sigue siendo la `NetworkPolicy` y el firewall de la VPC, no el sidecar |

---

## 8. Ejecución y upgrades

| Paso | Contenido | Criterio de salida |
|---|---|---|
| 1 | Tetragon (`Post`) y NeuVector (Discover) | Eventos en Loki; línea base sin mesh |
| 2 | istiod, istio-cni; post-renderer en `ci/hydrate.sh`; P14 en `dryrun` | `_rendered/` con sidecar; G0 y G1 en verde |
| 3 | Consumidores uno a uno: SonarQube, monitorización, Keycloak a 8080 | Cada uno en STRICT; VV4 |
| 4 | Envoy Gateway con sidecar | VV3; el GLB sano sin `PERMISSIVE` |
| 5 | Coraza en `DetectionOnly`, bloqueo por ruta; NeuVector a Monitor | Dos semanas sin falsos positivos |

**Upgrades.** Revisión canaria de istiod (`istio.io/rev`). La configuración de inyección de la revisión nueva genera un PR que cambia `_rendered/` de todos los consumidores; se despliega por namespace y cada despliegue reinicia sus pods. El sidecar puede ir por detrás de istiod dentro de la política de versiones de Istio **(verificar, VV6)**.

---

## 9. Cambios a otros documentos

| Documento | Cambio | Estado |
|---|---|---|
| `istio-qa` | Modo sidecar; P14 invertida; sin `PERMISSIVE` en `envoy-gateway-system` | Pendiente de la elección |
| `source-hydration` | Post-renderer de inyección en `ci/hydrate.sh` y en `helm_release` | Pendiente de la elección |
| `envoy-gateway-qa` | `EnvoyProxy` con sidecar y entrada excluida; Coraza | Pendiente de la elección |
| `keycloak-qa` | 8080 por el mesh; Coraza y política L7 en su sidecar | Pendiente de la elección |
| `gatekeeper-qa` | P14 invertida; anotaciones de captura; UID 1337 | Pendiente de la elección |
| `postgres-cloudsql` | Exclusión del 3307 en los consumidores | Pendiente de la elección |

---

## 10. Decisiones

| # | Decisión | Estado | Recomendación | Alternativa |
|---|---|---|---|---|
| DV1 | Dónde se inyecta el sidecar | Propuesta | En la hidratación, con `istioctl kube-inject` como post-renderer | Webhook de istiod en la admisión |
| DV2 | Tipo de sidecar | Propuesta | Sidecar nativo | Contenedor normal, con el problema de los Jobs |
| DV3 | Exclusiones de captura | Propuesta | Solo las que emite el generador | Libres para el tenant |
| DV4 | Envoy Gateway en el mesh | Propuesta | Sidecar por webhook, entrada excluida | `PERMISSIVE` como en A1 |
| DV5 | Coraza en los sidecars | Propuesta | Solo con el trait `waf-critical`; Keycloak el primer día | En todos los sidecars |

---

## 11. Riesgos candidatos

| # | Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|---|
| RV1 | **Un contenedor con el UID 1337 sale del mesh**: sin mTLS ni autorización en la salida | Baja con la regla | Alto | Gatekeeper rechaza el UID fuera de `istio-proxy` |
| RV2 | **Una anotación de captura saca un puerto del mesh** | Media sin la regla | Alto | Anotaciones solo con los valores del generador |
| RV3 | **La configuración de inyección diverge de istiod**: el sidecar revisado no es el de la revisión activa | Media en cada upgrade | Medio | Generada desde la versión fijada; comparación del manifiesto tras el despliegue |
| RV4 | **Un upgrade del mesh reinicia todo `qa`** | Alta en cada upgrade | Medio | Revisión canaria; despliegue por namespace |
| RV5 | **istiod caído impide crear los proxies de Envoy Gateway** | Baja | Alto — el borde sin capacidad nueva | istiod con 2 réplicas y PDB; los pods ya creados siguen |

---

## 12. Verificaciones

| # | Verificación | Resultado que la cierra |
|---|---|---|
| VV1 | Sidecar nativo con istio-cni y PSS `restricted` en GKE | Un pod del mesh en un namespace `restricted` arranca; las sondas reescritas pasan la `NetworkPolicy` |
| VV2 | `kube-inject` como post-renderer de `helm_release` | `helm get manifest` igual a `_rendered/`; el resultado igual al del webhook de la misma revisión |
| VV3 | Envoy Gateway con sidecar y entrada excluida | El GLB y su health check llegan a Envoy; Envoy llega a Keycloak con mTLS |
| VV4 | Jobs con sidecar nativo | Las migraciones de Keycloak y SonarQube terminan |
| VV5 | Proxy de Cloud SQL y metadata server | Conexión a Cloud SQL y token de Workload Identity con el sidecar activo |
| VV6 | Desfase de versiones sidecar–istiod | La revisión nueva sirve sidecars de la anterior durante el despliegue por namespace |

---

## 13. Plan

| Fase | Contenido | Criterio de salida |
|---|---|---|
| 0 | VF1, VV1, VV2 y VV5 en un entorno efímero | Un consumidor con sidecar en STRICT, desplegado desde `_rendered/` |
| 1 | Pasos 1–2 de §8 | Sus criterios |
| 2 | Pasos 3–4 | VV3, VV4 |
| 3 | Paso 5 | Dos semanas sin falsos positivos |

Esfuerzo añadido sobre `istio-qa`: 5 días, sobre todo el post-renderer y la migración de los consumidores.
