# Service mesh en `qa` — cuatro variantes de Istio, una capa de seguridad común y la comparación

| | |
|---|---|
| **Estado** | Propuesta · revisión 1 · **ninguna variante elegida** |
| **Alcance** | La comparación de cuatro diseños de service mesh para `qa` — Istio **ambient** o **sidecar**, con **Envoy Gateway** o con el **gateway de Istio** — y la capa de seguridad que llevan todos: Coraza en el gateway y en el punto L7 de los servicios críticos, Tetragon y NeuVector. Cilium se compara aquí y se desarrolla en `cilium-qa` |
| **Por qué ahora** | `istio-qa` fijó ambient con Envoy Gateway. Antes de construirlo se quiere ver el coste de las alternativas con la misma capa de seguridad encima, para que la tabla compare solo el plano de datos y el gateway |
| **Especificación de referencia** | `istio-qa` (la base común de identidad, autorización y red de las cuatro variantes), `envoy-gateway-qa`, `gatekeeper-qa`, `appsec-qa`, `monitoring-qa`, `risk-register.md` |
| **Diagramas** | `diagrams/*.mmd` (fuente Mermaid) y `diagrams/*.svg` (renderizados). `diagrams/01-presentation-blocks.svg` y `diagrams/02-common-layer-blocks.svg` (1920×1080, para presentaciones) se generan con su `.py`, no con Mermaid |
| **Identificadores locales** | Decisiones `DF1…`, riesgos candidatos `RF1…`, verificaciones `VF1…`. Los riesgos se adoptan en `risk-register.md` cuando se elija una variante |
| **Versiones** | Istio 1.31, Envoy Gateway la fijada en `envoy-gateway-qa`, Coraza con el CRS 4, Tetragon 1.7, NeuVector 5.5, Cilium 1.20 **(fijar la última patch al implementar, VF10)** |

Esta propuesta no decide nada. Ordena cuatro propuestas cortas y fija lo que tienen en común:

| Variante | Plano de datos | Gateway | Propuesta |
|---|---|---|---|
| **A1** | Istio ambient | Envoy Gateway | [`mesh-ambient-envoy-gateway-qa`](../mesh-ambient-envoy-gateway-qa/README.md) |
| **A2** | Istio ambient | Gateway de Istio | [`mesh-ambient-istio-gateway-qa`](../mesh-ambient-istio-gateway-qa/README.md) |
| **S1** | Istio sidecar | Envoy Gateway | [`mesh-sidecar-envoy-gateway-qa`](../mesh-sidecar-envoy-gateway-qa/README.md) |
| **S2** | Istio sidecar | Gateway de Istio | [`mesh-sidecar-istio-gateway-qa`](../mesh-sidecar-istio-gateway-qa/README.md) |
| **C** | Cilium (CNI y mesh) | Envoy Gateway | [`cilium-qa`](../cilium-qa/README.md) |

![Las cuatro variantes y Cilium, en bloques](diagrams/01-presentation-blocks.svg)

Fuente: [`diagrams/01-presentation-blocks.py`](diagrams/01-presentation-blocks.py) — vista de presentación; el detalle está en §1–§5.

---

## 0. Qué es común y qué varía

| Pieza | Común a las cuatro | Varía |
|---|---|---|
| Identidad | Dominio de confianza `<env>.mesh.disasterproject.internal`, istio-csr contra la intermedia `mesh-ca` con restricciones de nombre (`istio-qa` §3) | — |
| Autorización | `PeerAuthentication` STRICT, `default-deny` y `allow-callers` por principal, generados de la misma lista que la `NetworkPolicy` (`istio-qa` §5) | Dónde se aplica: ztunnel (L4) y waypoint (L7) en ambient; el sidecar (L4 y L7) en sidecar |
| Entrada al mesh | Opt-in por consumidor con `requires: mesh` (`istio-qa` §4) | El trait: `ambient` o `sidecar`; la etiqueta del namespace; P14 |
| `NetworkPolicy` | Default-deny, sondas desde `169.254.7.127/32` en ambient | El 15008 (HBONE) en ambient; los puertos de la aplicación y el 15008 en sidecar |
| Gateway | Público detrás del GLB por un NEG, HTTP en el tramo GLB → gateway (DG14) | Envoy Gateway o el gateway de Istio |
| Seguridad común | Coraza, Tetragon, NeuVector (§1–§4) | El mecanismo de Coraza (§2.2) |
| CNI | istio-cni encadenado al Dataplane V2 gestionado de GKE, en las cuatro: en sidecar también, para que ningún pod de aplicación lleve `istio-init` con `NET_ADMIN` | — **(verificar en DPv2, VF1)** |

**VF1 es la verificación que decide si hay mesh.** Hay dos incidencias abiertas de Istio en GKE con Dataplane V2: un agujero negro del HBONE entre pods del mismo nodo en GKE 1.34, y un bloqueo de istio-cni y ztunnel cuando anetd invoca el plugin de istio-cni antes de que arranque su agente. La guía de Istio pide `cni.exclusive=false` a Cilium para encadenar, y el Dataplane V2 gestionado no deja tocarlo. Afecta a ambient (que redirige con istio-cni) y a sidecar con istio-cni. Si VF1 falla, sidecar con `istio-init` sigue siendo posible, pero exige `NET_ADMIN` en cada pod de aplicación: no cabe en PSS `restricted` y no se acepta.

---

## 1. La capa de seguridad común

![La capa de seguridad común, en bloques](diagrams/02-common-layer-blocks.svg)

Fuente: [`diagrams/02-common-layer-blocks.py`](diagrams/02-common-layer-blocks.py)

Cada función tiene **un solo dueño**. Tres de las herramientas se solapan con lo que ya hay; sin esta tabla, dos de ellas aplicarían reglas distintas sobre lo mismo y ninguna sería la fuente de verdad.

| Función | Dueño | Lo que **no** hace la otra herramienta |
|---|---|---|
| WAF en el borde, por entorno | **Cloud Armor** en el GLB (`edge-qa` §3) | — |
| WAF por ruta y por servicio crítico | **Coraza** (§2) | NeuVector no activa sus sensores WAF ni DLP |
| Admisión | **Gatekeeper** (`gatekeeper-qa`) | NeuVector no registra su webhook de admisión: un segundo webhook con reglas propias divergiría de Gatekeeper y podría bloquear el cluster como en `CLAUDE.md` |
| Escaneo de imágenes | **Trivy** en CI, consolidado en DefectDojo (`appsec-qa`) | NeuVector no escanea el registro: dos escáneres dan dos listas de CVE que nadie concilia |
| Segmentación L3/L4 | **`NetworkPolicy`** y **`AuthorizationPolicy`** del mesh | NeuVector deja sus reglas de red en **Monitor**: no bloquea |
| Bloqueo de procesos, ficheros y syscalls | **Tetragon** (§3), en el kernel | NeuVector deja sus perfiles de proceso y fichero en **Monitor** |
| Línea base aprendida, cumplimiento y visibilidad L7 | **NeuVector** (§4) | — |

![Las capas sobre el camino de una petición](diagrams/03-security-layers.svg)

Fuente: [`diagrams/03-security-layers.mmd`](diagrams/03-security-layers.mmd)

---

## 2. Coraza

### 2.1 Dónde y por qué, además de Cloud Armor

| Capa | Ve | No ve |
|---|---|---|
| Cloud Armor (GLB) | Cada petición pública, con reglas preconfiguradas del CRS | Las rutas de cada aplicación: hay **un** backend service por entorno, el del NEG de Envoy, así que una exclusión para SonarQube vale para todas (`edge-qa` §3) |
| **Coraza en el gateway** | Cada petición pública **por ruta**: reglas y exclusiones por `HTTPRoute` | El tráfico este-oeste |
| **Coraza en el punto L7 de un servicio crítico** | También las llamadas internas a ese servicio | Lo que no es HTTP |

**Servicio crítico** es el que guarda identidades o credenciales o expone una API de administración. El primer día, solo **Keycloak**. Se declara en el manifiesto del consumidor con el trait `waf-critical` (nuevo, pendiente de la elección, §7). Su punto L7 es un waypoint en ambient y su propio sidecar en sidecar.

**El punto L7 no ve dentro del TLS de la aplicación.** Keycloak sirve TLS propio en 8443 (`cert-manager-qa`). Un waypoint o un sidecar delante solo recibe bytes cifrados: ni Coraza ni una `AuthorizationPolicy` L7 ven la ruta. Un servicio crítico habla **HTTP dentro del mTLS del mesh** en el tramo del mesh, y su `NetworkPolicy` no admite ese puerto fuera del mesh (DF7). Afecta a las cuatro variantes, no a C, que no pone Coraza en el servicio.

### 2.2 Cómo se carga

| Gateway o punto L7 | Mecanismo | Variantes |
|---|---|---|
| Envoy Gateway | `EnvoyExtensionPolicy` con un **dynamic module** de Envoy, cargado desde un volumen de imagen por digest | A1, S1, C |
| Gateway de Istio, waypoint, sidecar | `TrafficExtension` de Istio 1.30 (Wasm), con `url: oci://<AR>@sha256:…` | A1, A2, S1, S2 (punto L7 crítico); A2, S2 (gateway) |

`coraza-proxy-wasm` no publica una versión desde la 0.6.0 (julio de 2025). El camino que avanza en Envoy son los dynamic modules **(verificar que el módulo y el Wasm de Coraza aplican el mismo CRS 4 con el mismo resultado, VF3)**. Con Envoy Gateway hay **dos** formatos para las mismas reglas (A1 y S1); con el gateway de Istio, uno (A2 y S2).

**Un Wasm traído de un registro no es una imagen.** Gatekeeper P2 admite imágenes de `Pod` por digest; el `url` de una `TrafficExtension` o `WasmPlugin` lo descarga el agente de Istio sin pasar por P2. Regla nueva del proveedor del mesh: `url` solo `oci://` del Artifact Registry de la landing zone y con `@sha256:` (RF2).

### 2.3 Reglas

| Aspecto | Diseño |
|---|---|
| Conjunto | OWASP CRS 4, paranoia 1. Una sola fuente en el repositorio; el generador emite el formato de cada mecanismo |
| Modo | `DetectionOnly` en todas las rutas el primer día. Se pasa a bloqueo **por ruta** tras revisar dos semanas de registros sin falsos positivos |
| Exclusiones | Por ruta, en el manifiesto del consumidor, revisadas por la plataforma. Las de SonarQube (`/api/ce/submit`) ya existen en Cloud Armor (`edge-qa` §3.2) y se trasladan |
| Cuerpo | Inspección hasta 128 KiB; por encima, se registra y no se inspecciona. Las subidas grandes (análisis de SonarQube) se excluyen por ruta |
| Registro | Al log del proxy, recogido por Fluent Bit hacia Loki; alerta por regla bloqueante disparada |

---

## 3. Tetragon

| Aspecto | Diseño |
|---|---|
| Qué es | Agente eBPF por nodo: observa procesos, ficheros, syscalls y conexiones con el contexto del pod, y **bloquea en el kernel** (`Sigkill`, `Override`) según una `TracingPolicy` |
| Namespace | **`tetragon`**, PSS `privileged`, en la lista de Gatekeeper §5.2 y fuera de P13, acotado por su arquetipo a su imagen por digest. Un namespace privilegiado más (RF1) |
| Pools | DaemonSet en `system` y `apps`, con la tolerancia de `system` (capa 3, dueño por P11) |
| Eventos | JSON al log del contenedor, recogido por Fluent Bit (`monitoring-agents`) hacia Loki, con filtros para no enviar cada `exec` |
| Políticas | Primero solo `Post` (observar). Bloqueo con `Sigkill` en una lista corta y revisada: un shell en un contenedor de aplicación sin shell, escritura en `/etc` o en binarios, `ptrace`, carga de módulos del kernel, `mount` desde un contenedor |
| Con el mesh | Independiente del plano de datos. Ve a ztunnel, istio-cni y los sidecars como procesos: sus políticas los excluyen por imagen |
| Kernel de GKE | Container-Optimized OS con BTF **(verificar, VF4)** |

---

## 4. NeuVector

| Aspecto | Diseño |
|---|---|
| Para qué, después de §1 | La **línea base aprendida** de procesos y conexiones de cada workload (modo Discover), los informes de cumplimiento (CIS) y la visibilidad L7 de lo que pasa por la red. Si nada de eso se va a usar, NeuVector es la pieza que sobra (DF4) |
| Modo | Discover durante el despliegue de cada consumidor, después **Monitor**. **Nunca Protect** el primer día: dos bloqueadores (Tetragon y NeuVector) sobre los mismos procesos dan dos explicaciones de un mismo fallo |
| Componentes | `controller` (3 réplicas), `enforcer` (DaemonSet), `manager` (consola), `scanner` **desactivado** (§1) |
| Namespace | **`neuvector`**, PSS `privileged` por el enforcer, en Gatekeeper §5.2 y fuera de P13. El enforcer monta el socket de containerd: puede inspeccionar y parar cualquier contenedor del nodo (RF1) |
| Consola | **Nunca expuesta sin OIDC.** Ruta en el Gateway con la `SecurityPolicy` OIDC contra Keycloak (en A1, S1 y C), u `oauth2-proxy` con `ext_authz` (en A2 y S2). La contraseña inicial de `admin` se sustituye en el arranque desde Secret Manager con ESO y se desactiva el usuario local cuando OIDC funciona |
| Webhook de admisión | **Desactivado** (§1) |
| Visibilidad L7 con el mesh | En **sidecar**, NeuVector inspecciona el tráfico entre la aplicación y su sidecar, en claro. En **ambient**, el tráfico sale del pod ya redirigido a ztunnel y viaja cifrado en HBONE: NeuVector ve conexiones, no contenido **(verificar las dos cosas, VF5)** |
| Imágenes | Del Artifact Registry de la landing zone por digest (P2) |

---

## 5. Comparación

### 5.1 La tabla

Una celda con `(VF…)` depende de una verificación aún no hecha.

| Criterio | A1 · ambient + Envoy GW | A2 · ambient + gateway Istio | S1 · sidecar + Envoy GW | S2 · sidecar + gateway Istio | C · Cilium + Envoy GW |
|---|---|---|---|---|---|
| Compatible con el Dataplane V2 de GKE | Pendiente de VF1 | Pendiente de VF1 | Pendiente de VF1 (istio-cni) | Pendiente de VF1 (istio-cni) | **No**: exige un cluster sin DPv2 (reconstruir) |
| Cambia los pods de las aplicaciones | No | No | Sí: un sidecar por pod | Sí: un sidecar por pod | No |
| Reinicia las aplicaciones en un upgrade del mesh | No | No | Sí, todas | Sí, todas | No |
| Coste del plano de datos | Un ztunnel por nodo; un waypoint por servicio crítico | Igual que A1 | Un sidecar por pod (~0,1 vCPU y 128 MiB de petición) | Igual que S1 | Agente y Envoy por nodo |
| L7 entre servicios | Solo donde hay waypoint | Solo donde hay waypoint | En todos | En todos | `CiliumNetworkPolicy` L7 por el Envoy del nodo |
| mTLS | ztunnel, GA en Istio | Igual que A1 | Sidecar, GA | Sidecar, GA | ztunnel de Cilium, **beta** (1.19+) |
| Lo revisado en `_rendered/` es lo que corre | Sí | Sí | Sí con la inyección en la hidratación (S1 DV1); no con el webhook | Igual que S1 | Sí |
| Namespaces privilegiados nuevos | `istio-node`, `tetragon`, `neuvector` | Igual que A1 | `istio-node` (istio-cni), `tetragon`, `neuvector` | Igual que S1 | `kube-system` (Cilium), `tetragon`, `neuvector` |
| Planos de control | istiod y Envoy Gateway | istiod | istiod y Envoy Gateway | istiod | Operador de Cilium y Envoy Gateway |
| Mecanismos de Coraza | Dos: dynamic module y Wasm | Uno: Wasm | Dos | Uno | Uno: dynamic module en el gateway y en un proxy WAF interno para los críticos (`cilium-qa` DCL6) |
| Cifrado entre pods sin mTLS GA | No aplica: mTLS GA | No aplica | No aplica | No aplica | WireGuard de Cilium entre nodos (`cilium-qa` DCL7) |
| OIDC en el gateway | `SecurityPolicy` nativa | `oauth2-proxy` y `ext_authz` | Nativa | `oauth2-proxy` y `ext_authz` | Nativa |
| Límites de tasa, timeouts por ruta, `BackendTLSPolicy` | Sí (`envoy-gateway-qa`) | Timeouts sí; tasa solo con `EnvoyFilter` de la plataforma; `BackendTLSPolicy` (VF6) | Sí | Igual que A2 | Sí |
| GLB contra STRICT delante del gateway (R77) | Sí: `PERMISSIVE` por puerto (`istio-qa` VS2) | **No**: el gateway es del mesh, no lo captura ztunnel | No: el sidecar del gateway no captura la entrada | No | No aplica |
| Jobs y migraciones | Sin cambio | Sin cambio | Sidecar nativo que termina con el Job (K8s ≥1.29) | Igual que S1 | Sin cambio |
| Visibilidad L7 de NeuVector | Conexiones, no contenido (VF5) | Igual que A1 | Contenido entre la app y el sidecar (VF5) | Igual que S1 | Conexiones (VF5) |
| Upgrade del plano de datos | Corta las conexiones de cada nodo (`istio-qa` RS4) | Igual que A1 | Reinicio por despliegue, gradual | Igual que S1 | Reinicio del agente por nodo |
| Decisiones de `CLAUDE.md` que reabre | Ninguna | "Envoy Gateway para ingress" | Ninguna | "Envoy Gateway para ingress" | El Dataplane V2 de `gke-qa` |
| Madurez de la combinación | Ambient GA desde 1.24; Envoy Gateway con ambient, documentado por Istio | La más simple de ambient | Envoy Gateway con sidecar e inbound excluido, documentado por terceros | **La más probada** | ztunnel en beta; sin soporte de Google para un CNI propio |
| Cambios fuera del mesh | `istio-qa` ya aplicado | Sustituye `gateway-envoy-gke` | P14 invertida; `ci/hydrate.sh` | Las dos cosas | `gke-qa`: cluster nuevo; `FQDNNetworkPolicy` → `CiliumNetworkPolicy` |

### 5.2 Lectura

| Si lo que más pesa es… | Gana |
|---|---|
| No tocar las aplicaciones ni las decisiones cerradas | **A1** |
| Una sola familia de Envoy y un solo plano de control | **A2** |
| L7 y Coraza posibles en cualquier servicio sin desplegar nada más | **S2** |
| Lo más documentado y probado | **S2** |
| Menos piezas de red en el nodo | **C**, pero no en GKE |

---

## 6. Recomendación

**A1** (DF1). Es la única variante que no reabre una decisión de `CLAUDE.md`, no cambia ningún pod de aplicación y deja la operación de Envoy Gateway como está. Paga dos mecanismos de Coraza y la excepción `PERMISSIVE` delante de Envoy, las dos acotadas y verificables.

**S2 si** la verificación de los waypoints críticos (A1 VJ3) muestra que hace falta L7 en más servicios de los que justifican un waypoint cada uno, o si VF1 descarta ambient en el Dataplane V2.

**A2 y S1** quedan como pasos intermedios: A2 si se decide abandonar Envoy Gateway y S1 si se migra de ambient a sidecar sin tocar el gateway.

**C no en GKE** (`cilium-qa` DCL1): exige reconstruir el cluster sin Dataplane V2, con un CNI que Google no soporta, y su mTLS está en beta. Es una opción para runtimes con CNI propio (EKS, AKS con BYO CNI).

---

## 7. Cambios a otros documentos, según la elección

| Elección | Cambio | Estado |
|---|---|---|
| Cualquiera | Gatekeeper §5.2: `tetragon` y `neuvector`, fuera de P13; regla del `url` de Wasm (§2.2) | Pendiente de la elección |
| Cualquiera | Registro: traits `waf-critical` (consumidor) y `waf-coraza` (gateway); capacidades `runtime-enforcement` (`runtime-tetragon`) y `runtime-visibility` (`runtime-neuvector`), capa 3, porque deben preceder a lo que protegen | Pendiente de la elección |
| A1, A2, S1, S2 | `keycloak-qa`: HTTP dentro del mesh en el tramo del mesh; sin `BackendTLSPolicy` en su ruta (DF7) | Pendiente de la elección |
| Cualquiera | `appsec-qa`: NeuVector como fuente más en DefectDojo (informes de cumplimiento), sin escaneo de imágenes | Pendiente de la elección |
| Cualquiera | `monitoring-qa` §5.1: alertas de Coraza, Tetragon y NeuVector | Pendiente de la elección |
| A2, S2 | `envoy-gateway-qa` sustituido por `gateway-istio-gke`; `CLAUDE.md` "Envoy Gateway para ingress" reabierta | Pendiente de la elección |
| S1, S2 | `istio-qa` §4 y P14: trait `sidecar`; inyección en `ci/hydrate.sh` | Pendiente de la elección |
| C | `gke-qa`: cluster sin Dataplane V2 | Pendiente de la elección |
| — | `CLAUDE.md` "Todavía abierto": la elección del mesh y su gateway | **Aplicado** |

---

## 8. Decisiones, riesgos y verificaciones comunes

### 8.1 Decisiones

| # | Decisión | Estado | Recomendación | Alternativa |
|---|---|---|---|---|
| DF1 | Variante | Propuesta | A1 | S2 (§6) |
| DF2 | Capa de seguridad | **Decidida** | Coraza, Tetragon y NeuVector en todas las variantes | Solo en algunas |
| DF3 | Dueño por función | Propuesta | La tabla de §1 | Dejar a NeuVector en Protect como único enforcer |
| DF4 | NeuVector | Propuesta | Discover → Monitor, sin admisión ni escáner | Prescindir de NeuVector si no se usan la línea base ni el cumplimiento |
| DF5 | Coraza | Propuesta | `DetectionOnly`, bloqueo por ruta tras revisión | Bloqueo desde el primer día |
| DF6 | Servicios críticos | Propuesta | Keycloak; el trait `waf-critical` lo declara | Todos los servicios expuestos |
| DF7 | TLS de un servicio crítico en el tramo del mesh | Propuesta | HTTP dentro del mTLS del mesh, puerto solo alcanzable por el mesh | TLS propio y sin L7 ni Coraza en el servicio |

### 8.2 Riesgos candidatos

| # | Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|---|
| RF1 | **Tres agentes privilegiados por nodo** (istio-cni/ztunnel o sidecars aparte, Tetragon, el enforcer de NeuVector con el socket de containerd) | Baja | Crítico — comprometer uno es comprometer el nodo y cada contenedor | Namespaces propios fuera de P13 y en §5.2; imágenes por digest; capacidades cerradas; upgrades al día; Tetragon vigila a los otros dos |
| RF2 | **Wasm sin digest o de fuera de la landing zone**: código en el camino de cada petición que ninguna regla de imagen ve | Media sin la regla | Alto | Regla del `url` (§2.2); el módulo de Envoy Gateway como volumen de imagen, cubierto por P2 |
| RF3 | **Dos enforcers sobre lo mismo**: NeuVector en Protect y Tetragon con `Sigkill`, o el webhook de NeuVector junto a Gatekeeper | Media | Medio — fallos con dos causas posibles; con el webhook, bloqueo de la admisión | Tabla de §1; NeuVector en Monitor; su webhook desactivado y comprobado por un `assert` |
| RF4 | **Coraza en bloqueo con falsos positivos**: una ruta legítima rechazada con un 403 | Alta sin periodo de detección | Medio | `DetectionOnly` primero, bloqueo por ruta, exclusiones en el manifiesto |
| RF5 | **La consola de NeuVector expuesta**, o su `admin` inicial vivo | Media | Crítico — control de la política de runtime de todo el cluster | Solo detrás de OIDC; `admin` sustituido en el arranque y desactivado |

### 8.3 Verificaciones

| # | Verificación | Resultado que la cierra |
|---|---|---|
| VF1 | **istio-cni y ztunnel con el Dataplane V2 gestionado** (GKE de `qa`) | Pods del mesh en el mismo nodo y en nodos distintos se comunican; reinicio de un nodo sin el bloqueo de istio-cni; reproducido en la versión de GKE de `qa` |
| VF2 | `TrafficExtension` en waypoint, sidecar y gateway de Istio | Coraza bloquea una petición del CRS en los tres |
| VF3 | Coraza como dynamic module de Envoy Gateway frente a Wasm | El mismo conjunto de pruebas del CRS da el mismo resultado en los dos |
| VF4 | Tetragon en Container-Optimized OS | Carga con BTF; una `TracingPolicy` con `Sigkill` mata un `sh` en un contenedor de prueba |
| VF5 | Visibilidad de NeuVector | En sidecar ve HTTP entre la app y el sidecar; en ambient y Cilium, solo conexiones |
| VF6 | `BackendTLSPolicy` en el gateway de Istio | El gateway habla TLS con Keycloak en 8443 verificando `internal-ca-bundle` |
| VF7 | Coste medido | ztunnel, sidecar y Envoy por nodo con la carga de `qa`; la fila de coste de §5.1 con números medidos |
| VF8 | NeuVector sin webhook de admisión | Ninguna `ValidatingWebhookConfiguration` de NeuVector tras el despliegue |
| VF9 | Consola de NeuVector con OIDC de Keycloak | Login por OIDC; el `admin` local rechazado |
| VF10 | Versiones fijadas | Matriz de Kubernetes de cada componente cubriendo la versión de GKE de `qa` |
| VF11 | GKE Threat Detection como señal independiente de los agentes del cluster | Pregunta abierta, no decisión: coste, solape con Tetragon y NeuVector, y si sus hallazgos llegan a `monitoring-qa`; vale para las cinco variantes |

### 8.4 Plan

| Fase | Contenido | Criterio de salida |
|---|---|---|
| **0 · Verificar** | VF1, VF3, VF4 y VF5 en un entorno efímero | VF1 decide si hay mesh con istio-cni; las demás, los detalles |
| **1 · Elegir** | La variante, con la tabla de §5.1 rellenada con lo medido | DF1 decidida; `CLAUDE.md` actualizado |
| **2 · Capa común** | Tetragon en `Post`, NeuVector en Discover | Eventos en Loki; ningún bloqueo |
| **3 · Mesh** | La propuesta de la variante elegida | Su criterio de salida |
| **4 · Coraza** | Gateway en `DetectionOnly`, después Keycloak | Dos semanas sin falsos positivos; bloqueo en las rutas revisadas |
