# Cilium en `qa` — CNI y service mesh en un solo componente

| | |
|---|---|
| **Estado** | Propuesta · revisión 1 · variante **C** de [`mesh-options-qa`](../mesh-options-qa/README.md). **No recomendada en GKE** (DCL1) |
| **Alcance** | Cilium autogestionado como CNI y service mesh del cluster de `qa`: lo que exige en `gke-qa`, la identidad y el mTLS, la política L3–L7, el gateway, dónde queda Coraza, Tetragon y NeuVector, y por qué no se recomienda en GKE hoy |
| **Por qué ahora** | Es la alternativa a Istio con menos piezas de red por nodo, y la que se pregunta primero porque GKE ya ejecuta Cilium por debajo. La comparación con las cuatro variantes de Istio está en `mesh-options-qa` §5 |
| **Especificación de referencia** | `gke-qa` (datapath, pools, `assert`), `network-qa` (VPC, firewall), `mesh-options-qa` (capa común), `envoy-gateway-qa`, `gatekeeper-qa`, `keycloak-qa` |
| **Versiones** | Cilium 1.20, Tetragon 1.7, Envoy Gateway la fijada en `envoy-gateway-qa` **(fijar la última patch al implementar, `mesh-options-qa` VF10)** |
| **Diagramas** | `diagrams/*.mmd` (fuente Mermaid) y `diagrams/*.svg` (renderizados). `diagrams/01-presentation-blocks.svg` (1920×1080, para presentaciones) se genera con `01-presentation-blocks.py`, no con Mermaid |
| **Identificadores locales** | Decisiones `DCL1…`, riesgos candidatos `RCL1…`, verificaciones `VCL1…` |

![Cilium en qa, en bloques](diagrams/01-presentation-blocks.svg)

Fuente: [`diagrams/01-presentation-blocks.py`](diagrams/01-presentation-blocks.py) — vista de presentación; el detalle está en §1–§9.

---

## 0. Resumen

| Pregunta | Respuesta |
|---|---|
| ¿GKE ya usa Cilium? | Sí: Dataplane V2 es Cilium, gestionado por Google, con las funciones que Google expone: `NetworkPolicy`, `FQDNNetworkPolicy`, registro de política y observabilidad. Sin política L7, sin mTLS y sin acceso a su configuración (§1) |
| ¿Se puede tener el mesh de Cilium en GKE? | Solo instalando un Cilium propio en un cluster **sin** Dataplane V2. El datapath es inmutable: es un cluster nuevo (§2) |
| ¿Qué se gana? | Un componente para CNI, política L3–L7, observabilidad (Hubble) y mTLS; Tetragon de la misma familia; ningún proxy por pod |
| ¿Qué se pierde? | El soporte de Google sobre la red del cluster; `FQDNNetworkPolicy` gestionada; un mTLS GA (el de Cilium con ztunnel es beta, y el modelo anterior se retira) |
| Veredicto | **No en GKE hoy** (DCL1). Viable donde el CNI ya es propio |

---

## 1. Lo que ya hay: Dataplane V2

| Función | En Dataplane V2 | Con Cilium propio |
|---|---|---|
| `NetworkPolicy` L3/L4 | Sí | Sí, más `CiliumNetworkPolicy` por identidad |
| Política por FQDN | `FQDNNetworkPolicy` (VN3) | `toFQDNs` en `CiliumNetworkPolicy` |
| Política L7 (HTTP, ruta, método) | No | Sí, por el Envoy del nodo (§4) |
| mTLS entre pods | No | ztunnel de Cilium, beta (§3) |
| Observabilidad de flujos | Observabilidad de Dataplane V2 (Hubble gestionado) | Hubble completo |
| Quién lo opera | Google | La plataforma |
| Upgrade | Con el nodo de GKE | Propio, con su matriz de versiones |

**El paso intermedio que no hace falta proponer.** Activar la observabilidad de Dataplane V2 en `qa` da flujos por identidad sin cambiar de CNI. Es una línea en `gke-qa` y vale con cualquier variante de `mesh-options-qa` (DCL2).

![Dataplane V2 frente a Cilium propio](diagrams/02-context.svg)

Fuente: [`diagrams/02-context.mmd`](diagrams/02-context.mmd)

---

## 2. Cilium propio en GKE

| Aspecto | Diseño |
|---|---|
| Cluster | Nuevo, `datapath_provider = LEGACY_DATAPATH`, sin la política de red de GKE (Calico): Cilium la aplica. El `assert` de `gke-qa` (RN3) cambia de "Dataplane V2" a "Cilium desplegado y aplicando política" (§8) |
| Instalación | Chart de Cilium con los valores de GKE: `gke.enabled=true`, `ipam.mode=kubernetes`, `cni.binPath=/home/kubernetes/bin`, `nodeinit.enabled=true` |
| `nodeinit` | DaemonSet privilegiado que reconfigura cada nodo antes de que Cilium arranque. Otro componente con acceso al host |
| Pools | Ambos pools creados con la taint `node.cilium.io/agent-not-ready=true:NoExecute`, que Cilium retira cuando el agente está listo. Sin ella, un pod arranca en un nodo sin política (RCL2) |
| kube-proxy | Se mantiene: en GKE es gestionado y no se puede retirar. Sin `kubeProxyReplacement`, Cilium no ofrece su Gateway API (§5) |
| Namespace | `kube-system`, como exige el chart; privilegiado y fuera de PSS `restricted`, como hoy |
| Soporte | Google no da soporte a un CNI sustituido **(confirmar con Google, VCL1)**. El soporte comercial de Cilium es un contrato aparte |

---

## 3. Identidad y mTLS

| Aspecto | Diseño |
|---|---|
| Identidad de política | Numérica, derivada de las etiquetas del pod y del namespace. Es una identidad de **plano de control**: el paquete no la lleva firmada |
| mTLS | ztunnel de Cilium (beta desde 1.19), con inscripción por namespace. Certificados SPIFFE **(verificar si acepta una CA externa, `mesh-ca` de `istio-qa` §3, VCL3)** |
| Autenticación mutua anterior (SPIRE) | Apagada por defecto en 1.19, obsoleta en 1.20, se retira en 1.21. **No se usa** |
| Consecuencia | Mientras el mTLS sea beta, la política de Cilium autoriza por etiquetas: un pod que consiga las etiquetas de otro hereda sus permisos. Gatekeeper restringe quién pone qué etiquetas (§9), pero no hay prueba criptográfica entre pods (RCL1) |

---

## 4. Política L3–L7

| Capa | Objeto | Ejemplo en `qa` |
|---|---|---|
| L3/L4 | `CiliumNetworkPolicy` por identidad | Solo `envoy-gateway-system` y `monitoring` llegan a SonarQube en 9000 |
| FQDN | `toFQDNs` | Keycloak hacia Entra ID (hoy `FQDNNetworkPolicy`, VK6) |
| L7 HTTP | `rules.http` | `/admin/` y `/realms/master/` de Keycloak solo para la identidad del reconciliador (el equivalente de A1 DJ5) |

**El Envoy del nodo.** La política L7 la aplica un Envoy compartido por nodo (`cilium-envoy`), no uno por servicio. Un fallo o una vulnerabilidad en él afecta a todos los pods del nodo con política L7, de todos los namespaces (RCL3). Como en Istio, el Envoy solo ve la petición si Keycloak habla HTTP: 8080 por el mesh (`mesh-options-qa` DF7).

**Quién escribe la política.** `CiliumNetworkPolicy` y `CiliumClusterwideNetworkPolicy` son kinds reservados: las genera el arquetipo del consumidor desde `allow-callers`, igual que las `NetworkPolicy` hoy. Un tenant que escriba la suya puede abrirse a sí mismo; uno que escriba una cluster-wide puede abrir a todos.

![El camino de una petición](diagrams/03-traffic-path.svg)

Fuente: [`diagrams/03-traffic-path.mmd`](diagrams/03-traffic-path.mmd)

---

## 5. Gateway

**Envoy Gateway se mantiene** (DCL4). La implementación de Gateway API de Cilium exige `kubeProxyReplacement`, que GKE no permite. Envoy Gateway sigue como en `envoy-gateway-qa`, con `SecurityPolicy` OIDC, límites de tasa y su contrato `ingress` 3.2.0; sin mesh de Istio no hay `PERMISSIVE` ni R77. Si el mTLS de Cilium se activa, `envoy-gateway-system` se inscribe como cualquier namespace **(verificar con el GLB delante, VCL4)**.

---

## 6. Coraza

| Punto | En Cilium |
|---|---|
| Gateway | Dynamic module en Envoy Gateway, como en A1 §2 |
| Servicio crítico | **Ninguno**: `cilium-envoy` no carga filtros de usuario ni Wasm **(verificar, VCL5)**. La política L7 de §4 cubre la autorización por ruta, no la inspección del contenido |

Para Keycloak, Coraza queda solo en el borde (Cloud Armor y el gateway). Las llamadas internas a Keycloak no pasan por ningún WAF.

---

## 7. Tetragon y NeuVector

| Aspecto | Diseño |
|---|---|
| Tetragon | La misma familia que Cilium: comparte el modelo de identidad, y sus eventos se cruzan con los flujos de Hubble por pod. Mismo despliegue que en `mesh-options-qa` §3 |
| NeuVector | Ve conexiones, no contenido, como en ambient (`mesh-options-qa` VF5). Dos agentes eBPF en el mismo nodo (Cilium y NeuVector) **(verificar coexistencia, VCL6)** |
| Hubble | Solapa con la visibilidad de red de NeuVector. Dueño por función (`mesh-options-qa` DF3): Hubble para flujos y política; NeuVector para línea base de procesos y CIS |

---

## 8. Lo que cambia en `gke-qa`

| Pieza de `gke-qa` | Cambio |
|---|---|
| `datapath_provider` | `ADVANCED_DATAPATH` → `LEGACY_DATAPATH`: cluster nuevo |
| `assert` de RN3 | Sustituido por una comprobación tras el despliegue: Cilium `Ready` en cada nodo y una `NetworkPolicy` de prueba que deniega. Un `assert` en el plan no puede verlo, porque Cilium es un `helm_release` posterior |
| `enable_fqdn_network_policy` | Retirado; las `FQDNNetworkPolicy` pasan a `toFQDNs` |
| Pools `system` y `apps` | Con la taint de Cilium además de la de `system` |
| Orden | `cilium` es la primera release de la capa 2: antes que Gatekeeper, porque sin red no arranca ningún webhook |
| Observabilidad | Hubble en lugar de la de Dataplane V2 |

El cambio de cluster es una migración, no un upgrade: un cluster nuevo, los consumidores redesplegados y el borde movido al NEG nuevo.

---

## 9. Políticas

| Regla | Dueño | Qué comprueba |
|---|---|---|
| `CiliumNetworkPolicy`, `CiliumClusterwideNetworkPolicy` | `cni-cilium` (kinds reservados) | Solo las generadas por los arquetipos; ninguna cluster-wide fuera de la plataforma |
| Etiquetas de identidad | `policy-gatekeeper` | Las etiquetas que usa la política (`app.kubernetes.io/name`, las del namespace) solo con los valores que emite el generador (RCL1) |
| `kube-system` | `policy-gatekeeper` | Sin cambio: excluido de P13, con imágenes por digest |
| **Posterior al despliegue** | `deploy` | La prueba de RN3 de §8: si Cilium no aplica, el despliegue falla |

---

## 10. Decisiones

| # | Decisión | Estado | Recomendación | Alternativa |
|---|---|---|---|---|
| DCL1 | Cilium como mesh en GKE | Propuesta | **No** hoy: cluster nuevo, sin soporte de Google, mTLS beta | Adoptarlo y asumir la operación del CNI |
| DCL2 | Observabilidad de Dataplane V2 | Propuesta | Activarla en `qa` con cualquier variante | No activarla |
| DCL3 | Dónde sí | Propuesta | Runtimes con CNI propio (EKS, AKS con BYO CNI), cuando se diseñen | — |
| DCL4 | Gateway | Propuesta | Envoy Gateway | Gateway API de Cilium, imposible sin `kubeProxyReplacement` |
| DCL5 | mTLS | Propuesta | Esperar a GA del ztunnel de Cilium | Beta en `qa` |

---

## 11. Riesgos candidatos

| # | Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|---|
| RCL1 | **Identidad por etiquetas**: un pod con las etiquetas de otro hereda su política | Media sin mTLS | Alto | Gatekeeper sobre las etiquetas; mTLS cuando sea GA |
| RCL2 | **Un pod antes que Cilium**: arranca sin política en un nodo nuevo | Media sin la taint | Alto | Taint de Cilium en los pools desde la creación |
| RCL3 | **El Envoy del nodo compartido**: un fallo afecta a todos los pods del nodo con L7 | Baja | Alto | L7 solo donde haga falta; versión fijada; alerta de reinicios |
| RCL4 | **Sin soporte de Google en la red** | Alta | Medio — un incidente de red sin escalado al proveedor | Contrato de soporte de Cilium o no adoptarlo (DCL1) |
| RCL5 | **Upgrade de GKE rompe Cilium**: el nodo cambia por debajo de un CNI ajeno | Media en cada versión de GKE | Crítico — red caída en el pool | Matriz de versiones; pool canario; canal de GKE fijo |

---

## 12. Verificaciones

| # | Verificación | Resultado que la cierra |
|---|---|---|
| VCL1 | Soporte de Google | Respuesta escrita sobre un cluster GKE con un CNI sustituido |
| VCL2 | Cilium en GKE Standard sin Dataplane V2 | Política L3/L4 y L7 aplicada; Workload Identity funciona; nodo nuevo sin pods antes del agente |
| VCL3 | ztunnel de Cilium con CA externa | Certificados emitidos desde `mesh-ca`, o la constancia de que no es posible |
| VCL4 | GLB → Envoy Gateway con mTLS de Cilium | El health check y el tráfico llegan sin excepción |
| VCL5 | Coraza en `cilium-envoy` | Constancia de que no hay mecanismo, o el mecanismo |
| VCL6 | Cilium y NeuVector en el mismo nodo | Sin pérdida de paquetes ni conflicto de programas eBPF bajo carga |

---

## 13. Plan

No hay plan de despliegue en GKE mientras DCL1 sea "no". Si cambia (VCL1 favorable y el ztunnel de Cilium en GA):

| Fase | Contenido | Criterio de salida |
|---|---|---|
| 0 | VCL2–VCL6 en un cluster efímero sin Dataplane V2 | Todas cerradas |
| 1 | Cluster nuevo de `qa` con Cilium; capas 2–3 | La prueba de política de §8 |
| 2 | Consumidores redesplegados; borde al NEG nuevo | Los criterios de cada propuesta |
| 3 | Política L7 de Keycloak, mTLS por namespace | VCL4 |

Esfuerzo: 10–15 días, la mayor parte en la migración del cluster.
