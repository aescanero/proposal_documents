# Istio en `qa` — arquetipo `mesh-istio-gke` (capa 3), proveedor de `mesh`

| | |
|---|---|
| **Estado** | Propuesta · revisión 1 · base de la variante **A1** de [`mesh-options-qa`](../mesh-options-qa/README.md), que la compara con sidecar, con el gateway de Istio y con Cilium |
| **Alcance** | El arquetipo de capa 3 `mesh-istio-gke` en `qa`: Istio en modo ambient (ztunnel por nodo, waypoints solo a petición), identidad de carga de trabajo y su CA, quién entra en el mesh y cómo, autorización, convivencia con `NetworkPolicy` y Dataplane V2, el Gateway dentro del mesh, observabilidad, contrato `mesh`, stacks, políticas, red, ejecución y plan |
| **Por qué ahora** | La capability `mesh` existe en el registro (capa 3) desde el principio y ningún arquetipo la provee. El tráfico este-oeste va hoy sin identidad: cada aplicación cifra con la CA interna, pero la confianza no es autorización (cert-manager RT7) y lo que no lleva TLS propio viaja en claro dentro de la VPC |
| **Especificación de referencia** | `archetype-model.md` (AM §n), `terramate-outputs-sharing-architecture.md` (§n), `risk-register.md` |
| **Diagramas** | `diagrams/*.mmd` (fuente Mermaid) y `diagrams/*.svg` (renderizados). El SVG se regenera desde el `.mmd`; no se edita a mano. `diagrams/04-presentation-blocks.svg` (1920×1080, para presentaciones) se genera con `04-presentation-blocks.py`, no con Mermaid |
| **Identificadores propios** | Decisiones `DS1…`, riesgos candidatos `RS1…`, verificaciones `VS1…`. Los riesgos adoptados reciben número `R74+` en `risk-register.md` |
| **Versiones** | Istio **1.31** (publicada el 2026-08-27; soporta Kubernetes 1.32–1.36). La 1.30 sigue soportada. Se fija la última patch de la 1.31 al implementar **(verificar, VS10)** |

Nada de este documento reabre decisiones de `CLAUDE.md`: Envoy Gateway sigue siendo el ingress; el tráfico este-oeste sigue resolviéndose por DNS; Gatekeeper sigue sin mutación; los recursos personalizados van en el chart con `helm_release`, nunca con `kubernetes_manifest`.

![Istio ambient en qa, en bloques](diagrams/04-presentation-blocks.svg)

Fuente: [`diagrams/04-presentation-blocks.py`](diagrams/04-presentation-blocks.py) — vista de presentación; el detalle está en §1–§12.

---

## 0. Contexto

| Pregunta | Respuesta | Consecuencia |
|---|---|---|
| Qué es | Arquetipo `mesh-istio-gke`, `kind: catalog`, **capa 3**, provee **`mesh` 1.0.0** | El binding de `qa` lo enlaza: `mesh: { archetype: mesh-istio-gke, version: 1.0.0, stack_id: gcp-qa-mesh }` |
| Stacks | 2: `gcp-qa-mesh-control-plane` y `gcp-qa-mesh-node` en `stacks/platforms/gcp/qa/mesh/` | Ciclos de vida distintos (§10.2) |
| Componentes | CRDs de Istio (`istio-base`), **istiod**, **istio-cni**, **ztunnel** y **cert-manager istio-csr** | Todo Apache-2.0 |
| Modo | **Ambient** (DS1): un ztunnel por nodo cifra y autentica en L4; un waypoint (un Envoy por namespace) solo donde un consumidor pide política L7 | Sin sidecars: los pods de las aplicaciones no cambian y un upgrade de Istio no los reinicia |
| Gestión | **Istio OSS autogestionado** (DS2) | §0.1 |
| Quién entra | **Opt-in por consumidor** (DS3). El primer día: Envoy Gateway, monitorización (Grafana), Keycloak y SonarQube | Fuera hasta verificarlos: Kafka, CNPG, los controladores de plataforma y `kube-system` (§4.2) |
| CA de identidad | **cert-manager istio-csr** contra una intermedia `mesh-ca` firmada por `internal-ca` (DS4) | Una sola raíz en el cluster; istiod no guarda ninguna clave de CA (§3) |
| Qué **no** hace | Ingress, TLS propio de las aplicaciones, `NetworkPolicy`, resolución de nombres | §1 |
| Modelo | `qa` dedicado | Sin budgets de `capacity` aplicados |

![Contexto](diagrams/01-context.svg)

Fuente: [`diagrams/01-context.mmd`](diagrams/01-context.mmd)

### 0.1 Por qué Istio OSS y no el gestionado

| Opción | Estado (octubre de 2026) | Veredicto |
|---|---|---|
| **A. Istio OSS autogestionado, ambient** | Ambient es GA desde Istio 1.24. Una versión y un comportamiento en GKE, EKS y AKS | **Sí** (DS2). El mismo criterio que Gatekeeper en `CLAUDE.md`: una versión en las tres nubes |
| B. Cloud Service Mesh con istiod gestionado o dentro del cluster | Google lo **deprecó el 2026-09-28**; el soporte termina el **2028-03-01**. Lo gestionado pasa a la implementación `TRAFFIC_DIRECTOR` | Descartada: un despliegue nuevo nacería con fecha de fin |
| C. Cloud Service Mesh con `TRAFFIC_DIRECTOR` | Solo GCP, con sidecars y un subconjunto de la API de Istio. No hay ambient anunciado | Descartada: rompe la estrategia agnóstica y obliga a sidecars |
| D. AWS App Mesh | Retirado | No aplica |

"Gestionado primero" (`CLAUDE.md`) elige el servicio gestionado cuando es **equivalente**. Aquí no lo es: el gestionado de Google está en migración, es de una sola nube y no tiene ambient.

---

## 1. Qué hace el mesh y qué no

| Función | Quién | Motivo |
|---|---|---|
| Cifrado y autenticación mutua entre pods (mTLS) | **Este arquetipo**, en ztunnel | La identidad del pod (su `ServiceAccount`) viaja en el certificado: el destino sabe quién llama, no solo desde qué IP |
| Autorización L4 por identidad | **Este arquetipo**: `AuthorizationPolicy` generada por consumidor (§5) | Responde a cert-manager RT7 para el tráfico del mesh: la confianza en la CA ya no basta para entrar |
| Política L7 (rutas, reintentos, cabeceras) entre servicios | Un **waypoint**, solo si un consumidor lo pide (§2.2) | Ninguno el primer día |
| Tráfico norte-sur | **Envoy Gateway** (`envoy-gateway-qa`) | `CLAUDE.md`. El mesh no instala ningún gateway de entrada |
| TLS propio de las aplicaciones (Keycloak 8443, Kafka, CNPG) | **cert-manager** (`cert-manager-qa` §4.1) | Se mantiene. Dentro del mesh el tráfico va cifrado dos veces; se acepta a cambio de no tocar las aplicaciones |
| Aislamiento L3/L4 | **`NetworkPolicy`** de cada namespace | El mesh no la sustituye: la complementa con identidad. Las dos deben permitir un flujo para que pase (§6) |
| Resolución de nombres | **DNS del Service** | Sin cambio (`CLAUDE.md`). ztunnel intercepta por IP, no por nombre |

---

## 2. El plano de datos ambient

![Camino del tráfico](diagrams/02-traffic-path.svg)

Fuente: [`diagrams/02-traffic-path.mmd`](diagrams/02-traffic-path.mmd)

### 2.1 ztunnel e istio-cni

| Pieza | Diseño | Motivo |
|---|---|---|
| **ztunnel** | DaemonSet en **los dos pools** (`system` y `apps`, GKE DN11), con la tolerancia al taint de `system` | Cada nodo con pods del mesh necesita su ztunnel. P11 admite la tolerancia porque `mesh-istio-gke` es de capa 3 y por tanto dueño de `system` |
| **istio-cni** | DaemonSet en los dos pools; instala el plugin CNI encadenado y redirige el tráfico de los pods del mesh hacia ztunnel **dentro del namespace de red del pod** | Sin `initContainer` con `NET_ADMIN` en los pods de las aplicaciones: siguen en PSS `restricted` |
| Namespace | **`istio-node`**, solo para ztunnel e istio-cni, con PSS `privileged` (§11.2) | istiod e istio-csr quedan en `istio-system` con PSS `restricted`. El privilegio se acota a dos imágenes por digest |
| Plataforma | `global.platform=gke` en los charts | GKE instala los binarios CNI en una ruta no estándar; sin el valor, istio-cni no encadena y los pods nunca entran en el mesh **sin error visible** (assert, §11.1) |
| `ResourceQuota` | Una cuota con alcance `PriorityClass` `system-node-critical` en `istio-node` | GKE solo admite pods `system-node-critical` en namespaces con esa cuota. El perfil ambient la crea en `istio-system`, no en otro namespace |
| Dataplane V2 | Se mantiene (GKE, assert de `ADVANCED_DATAPATH`) | La guía de Istio no da notas específicas para el Cilium gestionado de GKE: VS1 lo cierra |
| Recursos de ztunnel | Peticiones 200m / 512 MiB, límite de memoria 1 GiB; `ZTUNNEL_RESOURCE_CPU_REQUEST` y `ZTUNNEL_RESOURCE_CPU_LIMIT` para dimensionar los hilos (Istio 1.31) **(medir, VS8)** | P4 exige límite de memoria |

### 2.2 Waypoints

Un waypoint es un `Gateway` de Gateway API con `gatewayClassName: istio-waypoint`. **Ninguno el primer día.** Cuando un consumidor necesita política L7 (por ejemplo, autorizar por ruta HTTP), lo pide con el trait `waypoint` y **este arquetipo** lo crea en el namespace del consumidor desde su generador.

**Por qué no lo crea el consumidor.** Envoy Gateway ya prohíbe a los tenants crear `Gateway` (Envoy Gateway §4.2). Una excepción para `istio-waypoint` en manos del tenant abriría un segundo plano de entrada. La regla de Envoy Gateway se amplía para admitir solo el waypoint que genera `mesh-istio-gke`, con su nombre fijo `waypoint` (§11.2).

---

## 3. Identidad y CA

### 3.1 Dominio de confianza

| Ajuste | Valor | Motivo |
|---|---|---|
| `meshConfig.trustDomain` | **`qa.mesh.disasterproject.internal`**, derivado de `global.env` | Nunca `cluster.local`, el valor por defecto: dos entornos con el mismo dominio aceptarían identidades del otro si un día se conectan. Es un nombre interno, así que lleva el nombre del entorno (`CLAUDE.md`, nombres públicos) |
| Identidad de un pod | `spiffe://qa.mesh.disasterproject.internal/ns/<namespace>/sa/<ksa>` | El KSA ya lleva el prefijo de entorno cuando tiene IAM (`qa-keycloak-config`); el resto conserva su nombre |
| Multicluster | No | Ambient multicluster es beta desde marzo de 2026; ningún entorno lo necesita |

### 3.2 istio-csr y la intermedia `mesh-ca`

| Pieza | Diseño |
|---|---|
| **Intermedia** | `Certificate` `mesh-ca` en el namespace `cert-manager`, `isCA: true`, firmado por el `ClusterIssuer` `internal-ca`; ECDSA P-256; **1 año**, renovación a los 8 meses |
| **Restricciones de nombre** | `nameConstraints` críticas en la intermedia, solo con subárboles **permitidos**: URI de host `qa.mesh.disasterproject.internal` y DNS `istiod.istio-system.svc`. X.509 no expresa "excluir todo salvo uno": al haber un subárbol DNS permitido, cualquier otro `dnsName` queda fuera, y lo mismo con las URI. Una hoja del mesh nunca puede servir como certificado de servidor `.svc` aunque la raíz sea `internal-ca` **(verificar que cert-manager y ztunnel las aplican, VS4)** |
| **Emisor** | `ClusterIssuer` `mesh-ca`, de tipo CA, sobre el `Secret` de la intermedia. Es el único `ClusterIssuer` fuera de los de cert-manager: la regla de cert-manager §9.2 lo admite **por nombre** |
| **istio-csr** | En `istio-system`. Atiende los CSR de ztunnel e istiod en el puerto gRPC de CA, y crea un `CertificateRequest` contra `mesh-ca` por cada uno. Hojas de **1 hora**; los `CertificateRequest` se borran al emitirse |
| **ztunnel como nodo de confianza** | istio-csr debe aceptar que ztunnel pida certificados **en nombre de** los pods de su nodo (`CA_TRUSTED_NODE_ACCOUNTS` = `istio-node/ztunnel`) **(verificar en la versión fijada, VS5)**. Plan B si no lo admite: cert-manager emite la intermedia en el `Secret` `cacerts` de `istio-system` e istiod firma como CA enchufada. Se mantiene una sola raíz, pero istiod guarda una clave de CA |
| **Raíz de confianza del mesh** | El `ConfigMap` `internal-ca-bundle` (trust-manager), montado en istio-csr como `rootCAFile`. Las dos raíces de una rotación (cert-manager §5.2) se aceptan a la vez |
| **istiod** | No firma nada: `ENABLE_CA_SERVER=false`. Su certificado de servidor (xDS 15012, webhook) también lo emite istio-csr |

**Una hoja de `internal-ca` no entra en el mesh.** La política `namespace-services` de cert-manager prohíbe URIs, y ztunnel exige una identidad SPIFFE en el SAN URI: un certificado `.svc` legítimo no tiene identidad de mesh y se rechaza.

### 3.3 Quién puede pedir qué

Una política nueva de approver-policy, **`mesh-workloads`**, con `selector.issuerRef` = `mesh-ca`:

| Campo | Admite |
|---|---|
| Solicitante | Solo el `ServiceAccount` de istio-csr en `istio-system` |
| `uris` | `spiffe://qa.mesh.disasterproject.internal/ns/*/sa/*` |
| `dnsNames` | Ninguno, salvo `istiod.istio-system.svc` para el certificado de istiod |
| `isCA`, IP SANs | No |
| Duración | ≤ 24 h |

Y al revés: `namespace-services`, `private-names` y `platform-webhooks` **no** admiten `mesh-ca` como emisor. Un tenant que pida a `mesh-ca` directamente queda **Denied**.

**La intermedia también necesita su política.** Sin ella, la solicitud de `mesh-ca` (`isCA: true`, firmada por `internal-ca`) no encaja en ninguna y queda **Denied**. `mesh-ca-intermediate` admite solo el namespace `cert-manager`, `issuerRef` = `internal-ca`, `isCA: true`, el nombre `mesh-ca`, ningún `dnsName` ni URI en el propio certificado y duración ≤ 1 año. Que lleve las `nameConstraints` de §3.2 lo comprueba G1 sobre el render del chart, porque approver-policy puede no evaluar esa extensión **(verificar, VS4)**.

---

## 4. Entrar en el mesh

### 4.1 Cómo entra un consumidor

| Paso | Quién | Qué |
|---|---|---|
| 1 | El consumidor, en su manifiesto | `requires: - capability: mesh, version: "^1.0.0", traits: [ambient]` |
| 2 | El generador `gen_tenant_namespace` | La etiqueta `istio.io/dataplane-mode: ambient` en el namespace, y los objetos de §5 y §6 |
| 3 | El stack del consumidor | `after` a `gcp-qa-mesh-node`: un namespace etiquetado antes de que exista ztunnel no tiene a quién redirigir |

Un pod se excluye con la etiqueta `istio.io/dataplane-mode: none`, solo mediante una `admission_exceptions` por nombre (Gatekeeper §5.1). Los pods `hostNetwork` nunca entran.

### 4.2 Quién entra el primer día

| Namespace | Consumidor | Entra | Motivo |
|---|---|---|---|
| `envoy-gateway-system` | `gateway-envoy-gke` | **Sí** | El tramo Envoy → backend gana identidad (§7) |
| `monitoring` | `monitoring-oss` | **Sí** | Grafana → Keycloak y Prometheus → targets del mesh, con identidad |
| `keycloak` | `keycloak` | **Sí** | Su `AuthorizationPolicy` admite solo al Gateway, a Grafana y al reconciliador |
| `sonarqube` | `sonarqube` | **Sí** | Solo recibe del Gateway y de Prometheus |
| `kafka`, namespaces de CNPG | — | **No** | Tráfico entre brokers y réplicas por IP de pod y puertos propios: se verifican antes (VS9) |
| `cert-manager`, `external-secrets`, `gatekeeper-system`, `istio-system`, `istio-node` | — | **No** | Plano de control de la plataforma: un fallo del mesh no debe poder bloquear su propia recuperación |
| `kube-system`, `monitoring-agents` | — | **No** | Gestionados por GKE o `hostNetwork` |

---

## 5. Autorización

| Objeto | Dónde | Contenido |
|---|---|---|
| `PeerAuthentication` `default` | Cada namespace del mesh | `mtls.mode: STRICT`: un cliente sin identidad de mesh no entra. Excepción en §7 para los GFE del GLB |
| `AuthorizationPolicy` `default-deny` | Cada namespace del mesh | Sin reglas: deniega todo lo que no admita otra política |
| `AuthorizationPolicy` `allow-callers` | Cada namespace del mesh | Una regla por llamante declarado: `principals` (identidad SPIFFE) y `ports` |
| De dónde salen los llamantes | La **misma fuente** que las reglas de entrada de su `NetworkPolicy`: el Gateway (`route_namespace_label`), Prometheus, y los consumidores del contrato del proveedor | Una sola lista genera las dos políticas: no pueden contradecirse |

**Las sondas del kubelet no pasan por la `AuthorizationPolicy`.** Llegan con SNAT desde `169.254.7.127` y ztunnel las deja pasar en claro. Lo que sí deben admitir es la `NetworkPolicy` (§6).

**Un tenant no escribe políticas del mesh en otro namespace.** `AuthorizationPolicy`, `PeerAuthentication`, `RequestAuthentication` y `Telemetry` solo existen en el namespace del consumidor que las genera, y nunca en `istio-system` (que las aplicaría a todo el mesh). Lo comprueba una regla del proveedor (§11.2).

---

## 6. `NetworkPolicy` y Dataplane V2

**El cambio que más rompe.** En ambient, el tráfico entre dos pods del mesh llega al destino por el túnel **HBONE en el puerto 15008**, no por el puerto de la aplicación. Una `NetworkPolicy` que solo admite el 8443 de Keycloak corta el tráfico del mesh **sin error**: la conexión expira (RS1).

| Regla | Diseño |
|---|---|
| Entrada en un namespace del mesh | El generador añade el **15008** junto al puerto de la aplicación, con los mismos orígenes. Lo emite `gen_tenant_namespace` a partir del contrato (`hbone_port`), nunca a mano |
| Salida desde un namespace del mesh | El 15008 hacia los namespaces del mesh a los que llama |
| Sondas del kubelet | Llegan desde `169.254.7.127`. Con un default-deny de entrada, la `NetworkPolicy` debe admitirlas. La guía de Istio lo resuelve con una `CiliumClusterwideNetworkPolicy`, que el Dataplane V2 gestionado de GKE **no expone**. Plan: una regla `ipBlock` `169.254.7.127/32` en cada namespace del mesh **(verificar que Dataplane V2 la aplica y que las sondas pasan, VS1, la verificación principal)** |
| Firewall de la VPC | El 15008 entre nodos va dentro del `/17`: la salida, por el permiso interno (`network-qa` DW6); la entrada, por las reglas intra-cluster que GKE crea para su rango de pods. Ninguna regla nueva |

Si VS1 falla (las sondas no pasan con ninguna `NetworkPolicy` expresable en GKE), el despliegue se detiene: el mesh no se activa en `qa` hasta que haya una forma soportada. No se quita el default-deny para hacerlo funcionar.

---

## 7. Envoy Gateway dentro del mesh

| Tramo | Antes | Con el mesh |
|---|---|---|
| GLB → Envoy | HTTP 8080, sin certificado (DG14) | **Igual.** Los GFE (`35.191.0.0/16`, `130.211.0.0/22`) no tienen identidad de mesh |
| Envoy → backend | TLS de la aplicación si lo tiene (Keycloak 8443); en claro si no | Por ztunnel con mTLS y la identidad del Gateway; el `AuthorizationPolicy` del backend lo admite por principal |

**El problema.** Con `PeerAuthentication` STRICT en `envoy-gateway-system`, ztunnel rechazaría los GFE y las comprobaciones de salud del GLB, y el borde entero se quedaría sin backends (RS5).

**El diseño.** `envoy-gateway-system` lleva `PeerAuthentication` **`PERMISSIVE`** en los puertos 8080 y de readiness, y STRICT en el resto **(verificar que ztunnel aplica `portLevelMtls` en ambient, VS2)**. La entrada en claro sigue limitada a los GFE por la `NetworkPolicy` (Envoy Gateway §9.3). Plan B si ztunnel no lo aplica: los proxies de Envoy no entran en el mesh y los backends admiten el puerto de la ruta en `PERMISSIVE`. El tramo Envoy → backend pierde entonces la identidad y queda protegido solo por la `NetworkPolicy`.

---

## 8. Observabilidad

Las reglas las declara el arquetipo de monitorización (monitorización §5.1): monitorización entra en el mesh y requiere `mesh`, así que `mesh` no puede requerir `monitoring`. Es el mismo ciclo que el de cert-manager y Envoy Gateway.

| Alerta | Señal | Umbral |
|---|---|---|
| Nodo sin ztunnel | kube-state-metrics: pods `Ready` del DaemonSet frente a nodos | Cualquier nodo sin ztunnel durante 5 min: sus pods del mesh no hablan con nadie |
| Errores de configuración de istiod | `pilot_xds_push_errors`, `pilot_total_xds_rejects` | Cualquiera sostenido durante 10 min |
| Conexiones denegadas por política | Métricas de ztunnel (`istio_tcp_connections_opened_total` con `response_flags`) **(nombres a confirmar, VS8)** | Un aumento fuera de un despliegue: casi siempre un llamante sin declarar |
| Certificados de identidad | Métricas de istio-csr y `certmanager_certificate_expiration_timestamp_seconds` de `mesh-ca` | Intermedia < 60 días; solicitudes de istio-csr con error > 0 durante 10 min |
| Webhook de istiod | `apiserver_admission_webhook_rejection_count` para `istio-validator` | Rechazos por "no alcanzable" |

No se instala Kiali el primer día. Los dashboards de Grafana de Istio (ztunnel, control plane) van en el chart de monitorización con la etiqueta de su sidecar.

---

## 9. El contrato `mesh` 1.0.0

### 9.1 Salidas y traits

| Salida | Valor en `qa` | Quién la usa |
|---|---|---|
| `trust_domain` | `qa.mesh.disasterproject.internal` | Generadores de `AuthorizationPolicy` |
| `namespace_label` | `{ "istio.io/dataplane-mode" = "ambient" }` | `gen_tenant_namespace` |
| `hbone_port` | `15008` | Generador de `NetworkPolicy` (§6) |
| `control_plane_namespace` | `istio-system` | Reglas de §11.2 |
| `waypoint_class` | `istio-waypoint` | El generador del waypoint (§2.2) |
| `node_stack_id` | `gcp-qa-mesh-node` | `after` de los consumidores (§4.1) |

| Trait | Significado |
|---|---|
| `ambient` | Plano de datos sin sidecars: ztunnel por nodo |
| `authz-policy` | `AuthorizationPolicy` por identidad SPIFFE |
| `waypoint` | Política L7 por namespace, bajo petición |

### 9.2 Lo que escribe un consumidor

```yaml
# archetypes/keycloak/manifest.yaml (fragmento)
requires:
  - capability: mesh
    version: "^1.0.0"
    traits: [ambient, authz-policy]
```

Nada más. La etiqueta, las políticas y el `after` los genera la plataforma a partir del contrato y de la lista de llamantes que el consumidor ya declara para su `NetworkPolicy`.

---

## 10. El arquetipo

### 10.1 Manifiesto

```yaml
# archetypes/mesh-istio-gke/manifest.yaml
apiVersion: archetype/v1
kind: Archetype

metadata:
  name: mesh-istio-gke
  version: 1.0.0
  layer: 3
  kind: catalog
  description: Istio en modo ambient, identidad por istio-csr contra una intermedia de internal-ca
  owners: [team-platform]

runtimes: [gke]

requires:
  - capability: cluster
    version: "^2.0.0"
  - capability: policy
    version: "^1.0.0"
    traits: [gatekeeper]
  - capability: certs
    version: "^1.1.0"
    traits: [cert-manager]

provides:
  - capability: mesh
    version: 1.0.0
    traits: [ambient, authz-policy, waypoint]
    outputs:
      - { name: trust_domain,            from: control-plane }
      - { name: namespace_label,         from: control-plane }
      - { name: hbone_port,              from: node }
      - { name: control_plane_namespace, from: control-plane }
      - { name: waypoint_class,          from: control-plane }
      - { name: node_stack_id,           from: node }

stacks:
  - name: control-plane
  - name: node
    after: [control-plane]

capacity:
  cpu_millicores: 2600
  memory_mib: 6656
  pods: 4                 # istiod ×2, istio-csr ×2; los DaemonSets se cuentan por nodo aparte
  workload_identities: 0
```

`runtimes: [gke]`: `global.platform=gke`, la cuota `system-node-critical` y el puerto del webhook son de GKE. En EKS y AKS serían `mesh-istio-eks` y `mesh-istio-aks`, con el mismo Istio y otros valores de plataforma. **No requiere `monitoring`** (§8) **ni `ingress`**: el Gateway requiere `mesh`.

### 10.2 Los stacks

| Stack | Contenido | Entradas por sharing |
|---|---|---|
| `control-plane` | Namespace `istio-system` (PSS `restricted`); `helm_release` de `istio-base` (CRDs, `keep`), de **istiod** (`profile=ambient`, `global.platform=gke`, `ENABLE_CA_SERVER=false`, `trustDomain`) y de **istio-csr**; chart propio con el `Certificate` y el `ClusterIssuer` `mesh-ca`, la `CertificateRequestPolicy` `mesh-workloads`, la `NetworkPolicy` de §11.3 y los `Constraint` de §11.2 | `cluster_endpoint`, `cluster_ca`; `issuer_name` de `certs` |
| `node` | Namespace `istio-node` (PSS `privileged`, §11.2); `ResourceQuota` `system-node-critical`; `helm_release` de **istio-cni** y **ztunnel**, ambos con `global.platform=gke`; PDB de ztunnel | `cluster_*` |

**Por qué dos stacks.** Un upgrade de istiod es rutinario y no corta tráfico. Un cambio en ztunnel o istio-cni corta las conexiones de cada nodo que toca (§12.2). Con stacks separados, un PR de istiod nunca planifica un cambio sobre el plano de datos, y el upgrade del plano de datos se hace con su propio procedimiento.

### 10.3 Orden

| Arista | Tipo | Motivo |
|---|---|---|
| `control-plane` → `gcp-qa-certs-ca` | `after` + `input` de `issuer_name` | La intermedia necesita `internal-ca` |
| `control-plane` → `gcp-qa-policy-exemptions` | `after` | `istio-node` y el `ClusterIssuer` `mesh-ca` dependen de huecos que abre Gatekeeper (§11.2) |
| `node` → `control-plane` | `after` | ztunnel necesita istiod (xDS) e istio-csr (certificados) para arrancar |
| Consumidores → `gcp-qa-mesh-node` | `after` | §4.1. Incluye `gcp-qa-gateway-proxy`, `gcp-qa-monitoring`, Keycloak y SonarQube |

Destrucción en orden inverso: primero se retira la etiqueta de los namespaces consumidores, después `node` y por último `control-plane`. Un namespace etiquetado sin ztunnel no tiene red hacia el mesh.

---

## 11. Políticas y red

### 11.1 `assert` en generación

```hcl
assert {
  assertion = global.mesh_values.global.platform == "gke"
  message   = "mesh: global.platform=gke — sin él istio-cni no encadena y ningún pod entra en el mesh, sin error (RS6)"
}
assert {
  assertion = global.mesh_values.meshConfig.trustDomain == "${global.env}.mesh.disasterproject.internal"
  message   = "mesh: trustDomain por entorno, nunca cluster.local (§3.1)"
}
assert {
  assertion = global.mesh_values.pilot.env.ENABLE_CA_SERVER == "false"
  message   = "mesh: istiod no firma; la identidad la emite istio-csr contra mesh-ca (DS4)"
}
```

### 11.2 Gatekeeper y conftest

| Regla | Dueño | Qué comprueba |
|---|---|---|
| **P14 (nueva, núcleo):** etiquetas de mesh | `policy-gatekeeper` | `istio.io/dataplane-mode: ambient` solo en namespaces cuyo arquetipo requiere `mesh` (lista desde `resolution.json`, como P11). `istio-injection` y `sidecar.istio.io/inject` en ningún objeto: este mesh no usa sidecars |
| `istio-node` en la lista de §5.2 de Gatekeeper | `policy-gatekeeper` abre el hueco; `mesh-istio-gke` lo acota | PSS `privileged`. Solo las imágenes de istio-cni y ztunnel por digest; capacidades de una lista cerrada (`NET_ADMIN`, `SYS_ADMIN`, `NET_RAW` en ztunnel; `privileged` solo en istio-cni); `hostPath` solo a los directorios CNI. **P13 excluye `istio-node`**, con este acotamiento en su lugar |
| Kinds de Istio | `mesh-istio-gke` | `AuthorizationPolicy`, `PeerAuthentication`, `RequestAuthentication` y `Telemetry` solo en namespaces del mesh y nunca en `istio-system`; `EnvoyFilter`, `ServiceEntry`, `Sidecar`, `VirtualService` y `DestinationRule` reservados a la plataforma; `PeerAuthentication` `DISABLE` prohibido |
| `Gateway` con `istio-waypoint` | `gateway-envoy-gke` (su regla de kinds reservados), ampliada | Solo el waypoint generado, de nombre `waypoint`, en un namespace con el trait `waypoint` |
| `ClusterIssuer` `mesh-ca` | `cert-manager` (su regla de §9.2), ampliada | Admitido por nombre; cualquier otro `ClusterIssuer` sigue prohibido |
| **G1:** etiqueta coherente | conftest | Un consumidor con la etiqueta de §4.1 tiene `after` a `node_stack_id`, su `NetworkPolicy` incluye `hbone_port` y su `AuthorizationPolicy` no está vacía |
| **G1:** restricciones de nombre de la intermedia | conftest, sobre `_rendered/` | El `Certificate` `mesh-ca` lleva `nameConstraints` críticas con exactamente los subárboles de §3.2; sin ellas el chart no se fusiona |

### 11.3 Red

| Origen | Destino | Puerto | Nota |
|---|---|---|---|
| Plano de control de GKE | Webhook de istiod (`istio-validator` y el inyector, que no se usa) | **15017** por defecto | GKE privado solo llega a los nodos por 443 y 10250 (`gke-qa` §2.3). **Primero:** que istiod escuche el webhook en 10250, si el chart lo permite (VS3). **Plan B:** una regla de firewall desde el rango del plano de control al 15017 sobre los nodos de `system`, escrita por este arquetipo (quien reclama, escribe; `CLAUDE.md`). El `assert` de `gke-qa` admite entonces esa única excepción por nombre |
| ztunnel | istiod | 15012 (xDS) | |
| ztunnel, istiod | istio-csr | 443 (gRPC de CA) | |
| ztunnel ↔ ztunnel | — | 15008 | Dentro del `/17` (§6) |
| Prometheus | istiod, ztunnel, istio-csr | 15014, 15020, 9402 | |
| istiod, istio-csr | API de Kubernetes | 443 | |
| Todos | kube-dns | 53 | |
| Todos | Internet | **Denegado** | Las imágenes salen del Artifact Registry de la landing zone (P2). Desde Istio 1.31 ya no se publican en `gcr.io/istio-release`: se copian desde Docker Hub por digest |

**El webhook de validación.** istiod lo registra con `failurePolicy: Fail` una vez listo. Si istiod cae, se rechazan los cambios en los kinds de Istio, no en nada más: el `apply` de un consumidor que genera `AuthorizationPolicy` falla hasta que istiod vuelve. Se acepta: es fallar cerrado sobre la política de seguridad.

---

## 12. Ejecución

### 12.1 Primer despliegue

Después de cert-manager y antes que el Gateway, monitorización, Keycloak y SonarQube. El orden es: `gcp-qa-mesh-control-plane`, `gcp-qa-mesh-node` y, después, los consumidores uno a uno, empezando por SonarQube (el que menos depende de otros).

**Criterio de salida:**
- SonarQube responde por el Gateway.
- `istioctl ztunnel-config workloads` lo muestra con protocolo `HBONE`.
- Un pod de prueba sin identidad en el namespace `default` no llega a SonarQube.
- Las sondas del kubelet pasan (VS1).

### 12.2 Upgrades

| Pieza | Cómo | Corte |
|---|---|---|
| CRDs | `istio-base` primero, en un PR propio | Ninguno |
| istiod | Revisión canaria con `istio.io/rev` y etiqueta de revisión `default` que se mueve al final | Ninguno: ztunnel se reconecta |
| istio-csr | `helm_release` normal, 2 réplicas, PDB | Ninguno: las hojas duran 1 h |
| **ztunnel** | DaemonSet con `maxUnavailable: 1`; cada nodo pierde sus conexiones del mesh durante el reinicio | **Sí, por nodo** (RS4). Se hace en una ventana; en `prod`, con pool nuevo y drenado, como un upgrade de nodos |
| istio-cni | Igual que ztunnel, después de él | Los pods nuevos de ese nodo esperan a que el plugin vuelva |

Istio admite saltar como mucho una versión menor del plano de control respecto al de datos. Se sube una menor cada vez.

### 12.3 Marcha atrás

| Qué | Cómo |
|---|---|
| Un consumidor | Quitar `mesh` de su manifiesto: el generador retira la etiqueta y las políticas. Su tráfico vuelve a ir sin mesh al reiniciar las conexiones |
| Todo el mesh | Retirar a todos los consumidores (un PR), después `node` y `control-plane`. El `ClusterIssuer` `mesh-ca` y la intermedia se borran; la raíz `internal-ca` no se toca |

---

## 13. Cambios a otros documentos

| Documento | Cambio | Estado |
|---|---|---|
| `registry/traits.yaml` y `schemas/archetype-manifest.schema.json` | Traits `ambient`, `authz-policy` y `waypoint`, con el enum igual al registro | **Aplicado** |
| AM, tabla de traits por dominio | Fila "Mesh" | **Aplicado** |
| Binding de `qa` (SonarQube E1 §… y la variante Cloud SQL) | `mesh: { archetype: mesh-istio-gke, version: 1.0.0, stack_id: gcp-qa-mesh }` | **Aplicado** |
| Gatekeeper §4.1 y §5.2 | P14; `istio-node` en la lista de namespaces con PSS distinto de `restricted`; P13 excluye `istio-node` | **Aplicado** |
| Envoy Gateway §1 | Tráfico este-oeste: Istio ambient en los namespaces que entran en el mesh; los proxies entran (§7) | **Aplicado** |
| cert-manager §3 y §9.2 | Políticas `mesh-workloads` y `mesh-ca-intermediate`; `ClusterIssuer` `mesh-ca` admitido por nombre; nota en RT7 | **Aplicado** |
| `network-qa` y `gke-qa` §2.3 | El 15008 en la convención de `NetworkPolicy`; el puerto del webhook de istiod | **Aplicado** |
| Manifiestos de los consumidores (Envoy Gateway, monitorización, Keycloak, SonarQube) | `requires: mesh` con `[ambient, authz-policy]` (§9.2) | Pendiente: entra con cada consumidor en la fase 3 (§17) |
| Monitorización §5.1 | Las alertas de §8 | Pendiente de su revisión: se añaden cuando la propuesta se apruebe |
| `risk-register.md` | R74–R77 (de RS1, RS2, RS3 y RS5) | **Aplicado** |
| `glossary.md` | ambient, ztunnel, waypoint, HBONE, istio-csr, dominio de confianza SPIFFE | **Aplicado** |
| `CLAUDE.md` | Fila de decisión sobre el mesh; trampas del 15008 y del puerto del webhook | **Aplicado** |

---

## 14. Decisiones

| # | Decisión | Estado | Recomendación | Alternativa |
|---|---|---|---|---|
| DS1 | Plano de datos | **Decidida** | Ambient: ztunnel por nodo, waypoints a petición | Sidecars: reinicio de todas las aplicaciones en cada upgrade y un segundo sidecar junto al de Cloud SQL |
| DS2 | Gestión | **Decidida** | Istio OSS autogestionado | Cloud Service Mesh (deprecado en GKE; `TRAFFIC_DIRECTOR` sin ambient) |
| DS3 | Alcance | **Decidida** | Opt-in por consumidor con `requires: mesh` | Todos los namespaces de aplicación por defecto |
| DS4 | CA de identidad | **Decidida** | istio-csr contra la intermedia `mesh-ca` de `internal-ca`, con restricciones de nombre | CA autofirmada de istiod: dos raíces y rotación manual |
| DS5 | Dominio de confianza | Propuesta | `<env>.mesh.disasterproject.internal` | `cluster.local` |
| DS6 | Namespaces | Propuesta | `istio-system` (`restricted`) para el plano de control; `istio-node` (`privileged`) para ztunnel e istio-cni | Todo en `istio-system` con PSS `privileged` |
| DS7 | Autorización | Propuesta | STRICT + default-deny + llamantes por principal, generados de la misma lista que la `NetworkPolicy` | Solo mTLS, sin autorización |
| DS8 | Waypoints | Propuesta | Ninguno; los crea el arquetipo a petición con el trait `waypoint` | Waypoint por namespace desde el primer día |
| DS9 | El Gateway en el mesh | Propuesta, pendiente de VS2 | Dentro, con `PERMISSIVE` solo en los puertos del GLB | Fuera, con los backends en `PERMISSIVE` en el puerto de la ruta |
| DS10 | Puerto del webhook de istiod | Propuesta, pendiente de VS3 | 10250 | 15017 con una regla de firewall nombrada |

---

## 15. Riesgos candidatos

| # | Riesgo | Probabilidad | Impacto | Mitigación | En el registro |
|---|---|---|---|---|---|
| RS1 | **`NetworkPolicy` sin el 15008**: el tráfico del mesh se corta sin error y las conexiones expiran | Alta sin generación | Alta — el consumidor deja de recibir tráfico al entrar en el mesh | El 15008 lo emite el generador desde `hbone_port`; regla G1 de §11.2 | R74 |
| RS2 | **Privilegio de nodo en istio-cni y ztunnel**: quien compromete uno ve todo el tráfico del mesh del nodo y controla su red | Baja | Crítica | Namespace propio; dos imágenes por digest; capacidades cerradas; fuera de P13 solo ese namespace; upgrades al día | R75 |
| RS3 | **Una hoja del mesh aceptada como certificado `.svc`**, o un tenant que pide a `mesh-ca`: suplantación ante quien confía en `internal-ca-bundle` | Media sin restricciones de nombre | Alta | `nameConstraints` en `mesh-ca`; `mesh-workloads` solo para istio-csr; VS4 | R76 |
| RS4 | **Upgrade de ztunnel**: cada nodo pierde sus conexiones del mesh mientras se reinicia | Alta en cada upgrade | Media en `qa`, alta en `prod` | Stack propio; ventana; `maxUnavailable: 1`; en `prod`, pool nuevo y drenado | — |
| RS5 | **STRICT donde llegan clientes sin mesh**: los GFE del GLB rechazados, el borde sin backends | Media | Crítica — entorno fuera de servicio | `PERMISSIVE` por puerto en `envoy-gateway-system` (§7); VS2; alerta de backends del GLB (Envoy Gateway §6) | R77 |
| RS6 | **istio-cni sin `global.platform=gke`**: los pods etiquetados no entran en el mesh, sin error | Media | Media — mTLS que se cree activo y no lo está | `assert` de §11.1; criterio de salida de §12.1 | — |
| RS7 | **Un namespace en el mesh sin `AuthorizationPolicy`**: hay cifrado, pero no hay autorización | Media | Media | Generadas siempre junto a la etiqueta; regla G1 | — |

---

## 16. Verificaciones

| # | Verificación | Resultado que la cierra |
|---|---|---|
| VS1 | **Sondas del kubelet con default-deny en Dataplane V2 gestionado** | Con la `NetworkPolicy` de §6 (`ipBlock` `169.254.7.127/32` y 15008), los pods del mesh pasan liveness y readiness; sin la regla, fallan. Si no hay forma de que pasen, el mesh no se activa (§6) |
| VS2 | `portLevelMtls` `PERMISSIVE` aplicado por ztunnel en ambient | Los GFE y las comprobaciones de salud del GLB llegan a Envoy en 8080; un pod sin identidad no llega a ningún otro puerto de Envoy |
| VS3 | Webhook de istiod en 10250 | `istioctl` crea una `AuthorizationPolicy` inválida y el webhook la rechaza; con el puerto por defecto y sin regla, expira |
| VS4 | `nameConstraints` en `mesh-ca` | cert-manager emite la intermedia con la extensión; una hoja con un `dnsName` fuera de lo permitido falla la validación en un cliente TLS; ztunnel acepta la cadena |
| VS5 | istio-csr con ztunnel como nodo de confianza | ztunnel obtiene certificados para los pods de su nodo; si no, se aplica el plan B de §3.2 |
| VS6 | Envoy → Keycloak por el mesh | La ruta de Keycloak responde por el Gateway; `istioctl ztunnel-config` muestra la conexión con el principal del Gateway |
| VS7 | Upgrade de ztunnel en `qa` | Tiempo de corte por nodo medido; ningún error fuera de la ventana |
| VS8 | Recursos y nombres de métricas de ztunnel | Límites fijados con margen sobre lo medido; las alertas de §8 con series reales |
| VS9 | Kafka y CNPG en el mesh (antes de admitirlos) | Replicación entre brokers y entre réplicas sin errores con STRICT; decisión de admitirlos o no |
| VS10 | Versión fijada | Última patch de 1.31 con su matriz de Kubernetes cubriendo la versión de GKE de `qa` |
| VS11 | **istio-cni y ztunnel con el Dataplane V2 gestionado** (`mesh-options-qa` VF1) | Pods del mesh en el mismo nodo y en nodos distintos se comunican por HBONE; un nodo reiniciado no queda bloqueado entre anetd e istio-cni. Hay dos incidencias abiertas de Istio en GKE con Dataplane V2 (HBONE entre pods del mismo nodo en GKE 1.34; istio-cni invocado por anetd antes de que arranque su agente), y `cni.exclusive=false` no se puede fijar en el Dataplane V2 gestionado. Si falla, no hay mesh con istio-cni en `qa` |

---

## 17. Plan de implementación

| Fase | Contenido | Criterio de salida | Esfuerzo |
|---|---|---|---|
| **0 · Verificaciones** | VS11 primero, después VS1, VS2, VS3, VS4 y VS5 en un entorno efímero con un cluster mínimo, Gatekeeper y cert-manager | Sondas, GLB, webhook y cadena de certificados confirmados, o el plan B elegido para cada uno | 2 días |
| **1 · Plano de control** | `control-plane`: istiod, istio-csr, `mesh-ca`, políticas | istiod `Ready`; istio-csr emite su propio certificado | 1 día |
| **2 · Plano de datos** | `node`: istio-cni, ztunnel; P14 en `dryrun` | ztunnel `Ready` en todos los nodos; ningún namespace etiquetado todavía | 1 día |
| **3 · Consumidores** | SonarQube, Keycloak, monitorización y el Gateway, uno a uno, con sus `NetworkPolicy` y `AuthorizationPolicy` generadas | Criterio de §12.1 para cada uno; P14 en `deny` | 2 días |
| **4 · Operación** | Alertas de §8 en monitorización; VS7 y VS8; procedimiento de upgrade de §12.2 ensayado | Un upgrade de patch completo en `qa` | 1 día |
