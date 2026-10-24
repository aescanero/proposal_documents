# Istio on `qa` — `mesh-istio-gke` archetype (layer 3), provider of `mesh`

| | |
|---|---|
| **Status** | Proposal · revision 1 |
| **Scope** | The layer 3 `mesh-istio-gke` archetype on `qa`: Istio in ambient mode (one ztunnel per node, waypoints only on request), workload identity and its CA, who joins the mesh and how, authorization, coexistence with `NetworkPolicy` and Dataplane V2, the Gateway inside the mesh, observability, the `mesh` contract, stacks, policies, network, execution and plan |
| **Why now** | The `mesh` capability has been in the registry (layer 3) from the start and no archetype provides it. East-west traffic currently carries no identity: each application encrypts with the internal CA, but trust is not authorization (cert-manager RT7) and whatever has no TLS of its own travels in clear inside the VPC |
| **Reference specification** | `archetype-model.md` (AM §n), `terramate-outputs-sharing-architecture.md` (§n), `risk-register.md` |
| **Diagrams** | `diagrams/*.mmd` (Mermaid source) and `diagrams/*.svg` (rendered). The SVG is regenerated from the `.mmd`; never hand-edited |
| **Local identifiers** | Decisions `DS1…`, candidate risks `RS1…`, verifications `VS1…`. Adopted risks get an `R74+` number in `risk-register.md` |
| **Versions** | Istio **1.31** (released 2026-08-27; supports Kubernetes 1.32–1.36). 1.30 is still supported. The latest 1.31 patch is pinned at implementation **(verify, VS10)** |

Nothing in this document reopens a decision of `CLAUDE.md`: Envoy Gateway remains the ingress; east-west traffic is still resolved by DNS; Gatekeeper still does no mutation; custom resources go in the chart with `helm_release`, never `kubernetes_manifest`.

---

## 0. Context

| Question | Answer | Consequence |
|---|---|---|
| What it is | Archetype `mesh-istio-gke`, `kind: catalog`, **layer 3**, provides **`mesh` 1.0.0** | The `qa` binding binds it: `mesh: { archetype: mesh-istio-gke, version: 1.0.0, stack_id: gcp-qa-mesh }` |
| Stacks | 2: `gcp-qa-mesh-control-plane` and `gcp-qa-mesh-node` in `stacks/platforms/gcp/qa/mesh/` | Different lifecycles (§10.2) |
| Components | Istio CRDs (`istio-base`), **istiod**, **istio-cni**, **ztunnel** and **cert-manager istio-csr** | All Apache-2.0 |
| Mode | **Ambient** (DS1): one ztunnel per node encrypts and authenticates at L4; a waypoint (one Envoy per namespace) only where a consumer asks for L7 policy | No sidecars: application pods do not change and an Istio upgrade does not restart them |
| Management | **Self-managed Istio OSS** (DS2) | §0.1 |
| Who joins | **Opt-in per consumer** (DS3). Day one: Envoy Gateway, monitoring (Grafana), Keycloak and SonarQube | Out until verified: Kafka, CNPG, the platform controllers and `kube-system` (§4.2) |
| Identity CA | **cert-manager istio-csr** against a `mesh-ca` intermediate signed by `internal-ca` (DS4) | A single root in the cluster; istiod holds no CA key (§3) |
| What it does **not** do | Ingress, the applications' own TLS, `NetworkPolicy`, name resolution | §1 |
| Model | `qa` dedicated | No `capacity` budgets enforced |

![Context](diagrams/01-context.svg)

Source: [`diagrams/01-context.mmd`](diagrams/01-context.mmd)

### 0.1 Why self-managed Istio OSS and not the managed one

| Option | Status (October 2026) | Verdict |
|---|---|---|
| **A. Self-managed Istio OSS, ambient** | Ambient has been GA since Istio 1.24. One version and one behaviour on GKE, EKS and AKS | **Yes** (DS2). The same criterion as Gatekeeper in `CLAUDE.md`: one version on all three clouds |
| B. Cloud Service Mesh with managed istiod or in-cluster istiod | Google **deprecated it on 2026-09-28**; support ends on **2028-03-01**. Managed moves to the `TRAFFIC_DIRECTOR` implementation | Rejected: a new deployment would be born with an end date |
| C. Cloud Service Mesh with `TRAFFIC_DIRECTOR` | GCP only, with sidecars and a subset of the Istio API. No ambient announced | Rejected: breaks the agnostic strategy and forces sidecars |
| D. AWS App Mesh | Retired | Not applicable |

"Managed first" (`CLAUDE.md`) picks the managed service when it is **equivalent**. Here it is not: Google's managed offering is being migrated, is single-cloud and has no ambient.

---

## 1. What the mesh does and what it does not

| Function | Who | Reason |
|---|---|---|
| Encryption and mutual authentication between pods (mTLS) | **This archetype**, in ztunnel | The pod's identity (its `ServiceAccount`) travels in the certificate: the destination knows who is calling, not only from which IP |
| L4 authorization by identity | **This archetype**: `AuthorizationPolicy` generated per consumer (§5) | Answers cert-manager RT7 for mesh traffic: trusting the CA is no longer enough to get in |
| L7 policy (routes, retries, headers) between services | A **waypoint**, only if a consumer asks for it (§2.2) | None on day one |
| North-south traffic | **Envoy Gateway** (`envoy-gateway-qa`) | `CLAUDE.md`. The mesh installs no ingress gateway |
| The applications' own TLS (Keycloak 8443, Kafka, CNPG) | **cert-manager** (`cert-manager-qa` §4.1) | Kept. Inside the mesh the traffic is encrypted twice; accepted in exchange for not touching the applications |
| L3/L4 isolation | Each namespace's **`NetworkPolicy`** | The mesh does not replace it: it complements it with identity. Both must allow a flow for it to pass (§6) |
| Name resolution | **The Service's DNS** | Unchanged (`CLAUDE.md`). ztunnel intercepts by IP, not by name |

---

## 2. The ambient data plane

![Traffic path](diagrams/02-traffic-path.svg)

Source: [`diagrams/02-traffic-path.mmd`](diagrams/02-traffic-path.mmd)

### 2.1 ztunnel and istio-cni

| Piece | Design | Reason |
|---|---|---|
| **ztunnel** | DaemonSet on **both pools** (`system` and `apps`, GKE DN11), with the toleration for the `system` taint | Every node with mesh pods needs its ztunnel. P11 admits the toleration because `mesh-istio-gke` is layer 3 and therefore an owner of `system` |
| **istio-cni** | DaemonSet on both pools; installs the chained CNI plugin and redirects mesh pods' traffic to ztunnel **inside the pod's network namespace** | No `initContainer` with `NET_ADMIN` in application pods: they stay on PSS `restricted` |
| Namespace | **`istio-node`**, only for ztunnel and istio-cni, with PSS `privileged` (§11.2) | istiod and istio-csr stay in `istio-system` with PSS `restricted`. The privilege is bounded to two images by digest |
| Platform | `global.platform=gke` in the charts | GKE installs the CNI binaries in a non-standard path; without the value, istio-cni does not chain and pods never join the mesh **with no visible error** (assert, §11.1) |
| `ResourceQuota` | A `PriorityClass`-scoped quota for `system-node-critical` in `istio-node` | GKE only admits `system-node-critical` pods in namespaces with that quota. The ambient profile creates it in `istio-system`, not in any other namespace |
| Dataplane V2 | Kept (GKE, `ADVANCED_DATAPATH` assert) | Istio's guide gives no specific notes for GKE's managed Cilium: VS1 closes it |
| ztunnel resources | Requests 200m / 512 MiB, memory limit 1 GiB; `ZTUNNEL_RESOURCE_CPU_REQUEST` and `ZTUNNEL_RESOURCE_CPU_LIMIT` to size the threads (Istio 1.31) **(measure, VS8)** | P4 requires a memory limit |

### 2.2 Waypoints

A waypoint is a Gateway API `Gateway` with `gatewayClassName: istio-waypoint`. **None on day one.** When a consumer needs L7 policy (for example, authorizing by HTTP route), it asks for it with the `waypoint` trait and **this archetype** creates it in the consumer's namespace from its generator.

**Why the consumer does not create it.** Envoy Gateway already forbids tenants from creating a `Gateway` (Envoy Gateway §4.2). An exception for `istio-waypoint` in the tenant's hands would open a second ingress plane. Envoy Gateway's rule is extended to admit only the waypoint that `mesh-istio-gke` generates, with its fixed name `waypoint` (§11.2).

---

## 3. Identity and CA

### 3.1 Trust domain

| Setting | Value | Reason |
|---|---|---|
| `meshConfig.trustDomain` | **`qa.mesh.disasterproject.internal`**, derived from `global.env` | Never `cluster.local`, the default: two environments with the same domain would accept each other's identities if they were ever connected. It is an internal name, so it carries the environment name (`CLAUDE.md`, public names) |
| A pod's identity | `spiffe://qa.mesh.disasterproject.internal/ns/<namespace>/sa/<ksa>` | The KSA already carries the environment prefix when it has IAM (`qa-keycloak-config`); the rest keep their name |
| Multicluster | No | Ambient multicluster has been beta since March 2026; no environment needs it |

### 3.2 istio-csr and the `mesh-ca` intermediate

| Piece | Design |
|---|---|
| **Intermediate** | `Certificate` `mesh-ca` in the `cert-manager` namespace, `isCA: true`, signed by the `internal-ca` `ClusterIssuer`; ECDSA P-256; **1 year**, renewal at 8 months |
| **Name constraints** | Critical `nameConstraints` on the intermediate, with **permitted** subtrees only: URI host `qa.mesh.disasterproject.internal` and DNS `istiod.istio-system.svc`. X.509 cannot say "exclude everything but one": once a DNS subtree is permitted, any other `dnsName` falls outside it, and the same holds for URIs. A mesh leaf can never serve as a `.svc` server certificate even though the root is `internal-ca` **(verify that cert-manager and ztunnel enforce them, VS4)** |
| **Issuer** | `ClusterIssuer` `mesh-ca`, of CA type, over the intermediate's `Secret`. It is the only `ClusterIssuer` outside cert-manager's own: cert-manager's §9.2 rule admits it **by name** |
| **istio-csr** | In `istio-system`. Serves the CSRs from ztunnel and istiod on the CA gRPC port, and creates one `CertificateRequest` against `mesh-ca` for each. **1-hour** leaves; the `CertificateRequest`s are deleted once issued |
| **ztunnel as a trusted node** | istio-csr must accept ztunnel requesting certificates **on behalf of** the pods on its node (`CA_TRUSTED_NODE_ACCOUNTS` = `istio-node/ztunnel`) **(verify on the pinned version, VS5)**. Plan B if it does not support it: cert-manager issues the intermediate into the `cacerts` `Secret` of `istio-system` and istiod signs as a plugged-in CA. A single root is kept, but istiod holds a CA key |
| **The mesh's trust root** | The `internal-ca-bundle` `ConfigMap` (trust-manager), mounted in istio-csr as `rootCAFile`. Both roots of a rotation (cert-manager §5.2) are accepted at once |
| **istiod** | Signs nothing: `ENABLE_CA_SERVER=false`. Its server certificate (xDS 15012, webhook) is also issued by istio-csr |

**An `internal-ca` leaf does not get into the mesh.** cert-manager's `namespace-services` policy forbids URIs, and ztunnel requires a SPIFFE identity in the URI SAN: a legitimate `.svc` certificate has no mesh identity and is rejected.

### 3.3 Who may ask for what

A new approver-policy policy, **`mesh-workloads`**, with `selector.issuerRef` = `mesh-ca`:

| Field | Admits |
|---|---|
| Requester | Only istio-csr's `ServiceAccount` in `istio-system` |
| `uris` | `spiffe://qa.mesh.disasterproject.internal/ns/*/sa/*` |
| `dnsNames` | None, except `istiod.istio-system.svc` for istiod's certificate |
| `isCA`, IP SANs | No |
| Duration | ≤ 24 h |

And the other way round: `namespace-services`, `private-names` and `platform-webhooks` do **not** admit `mesh-ca` as issuer. A tenant that asks `mesh-ca` directly is **Denied**.

**The intermediate needs its own policy too.** Without one, the `mesh-ca` request (`isCA: true`, signed by `internal-ca`) matches none and is **Denied**. `mesh-ca-intermediate` admits only the `cert-manager` namespace, `issuerRef` = `internal-ca`, `isCA: true`, the name `mesh-ca`, no `dnsName` or URI on the certificate itself and a duration ≤ 1 year. That it carries the `nameConstraints` of §3.2 is checked by G1 on the chart's render, because approver-policy may not evaluate that extension **(verify, VS4)**.

---

## 4. Joining the mesh

### 4.1 How a consumer joins

| Step | Who | What |
|---|---|---|
| 1 | The consumer, in its manifest | `requires: - capability: mesh, version: "^1.0.0", traits: [ambient]` |
| 2 | The `gen_tenant_namespace` generator | The `istio.io/dataplane-mode: ambient` label on the namespace, and the objects of §5 and §6 |
| 3 | The consumer's stack | `after` `gcp-qa-mesh-node`: a namespace labelled before ztunnel exists has nothing to redirect to |

A pod is excluded with the label `istio.io/dataplane-mode: none`, only through an `admission_exceptions` entry by name (Gatekeeper §5.1). `hostNetwork` pods never join.

### 4.2 Who joins on day one

| Namespace | Consumer | Joins | Reason |
|---|---|---|---|
| `envoy-gateway-system` | `gateway-envoy-gke` | **Yes** | The Envoy → backend leg gains identity (§7) |
| `monitoring` | `monitoring-oss` | **Yes** | Grafana → Keycloak and Prometheus → mesh targets, with identity |
| `keycloak` | `keycloak` | **Yes** | Its `AuthorizationPolicy` admits only the Gateway, Grafana and the reconciler |
| `sonarqube` | `sonarqube` | **Yes** | It only receives from the Gateway and from Prometheus |
| `kafka`, CNPG namespaces | — | **No** | Traffic between brokers and replicas by pod IP and their own ports: verified first (VS9) |
| `cert-manager`, `external-secrets`, `gatekeeper-system`, `istio-system`, `istio-node` | — | **No** | The platform's control plane: a mesh failure must not be able to block its own recovery |
| `kube-system`, `monitoring-agents` | — | **No** | Managed by GKE or `hostNetwork` |

---

## 5. Authorization

| Object | Where | Content |
|---|---|---|
| `PeerAuthentication` `default` | Every mesh namespace | `mtls.mode: STRICT`: a client without mesh identity does not get in. Exception in §7 for the GLB's GFEs |
| `AuthorizationPolicy` `default-deny` | Every mesh namespace | No rules: denies everything no other policy admits |
| `AuthorizationPolicy` `allow-callers` | Every mesh namespace | One rule per declared caller: `principals` (SPIFFE identity) and `ports` |
| Where the callers come from | The **same source** as the ingress rules of its `NetworkPolicy`: the Gateway (`route_namespace_label`), Prometheus, and the consumers of the provider's contract | A single list generates both policies: they cannot contradict each other |

**Kubelet probes do not go through the `AuthorizationPolicy`.** They arrive SNATed from `169.254.7.127` and ztunnel lets them through in clear. What must admit them is the `NetworkPolicy` (§6).

**A tenant does not write mesh policies in another namespace.** `AuthorizationPolicy`, `PeerAuthentication`, `RequestAuthentication` and `Telemetry` exist only in the namespace of the consumer that generates them, and never in `istio-system` (which would apply them to the whole mesh). Checked by a provider rule (§11.2).

---

## 6. `NetworkPolicy` and Dataplane V2

**The change that breaks the most.** In ambient, traffic between two mesh pods reaches the destination through the **HBONE tunnel on port 15008**, not on the application's port. A `NetworkPolicy` that only admits Keycloak's 8443 cuts mesh traffic **with no error**: the connection times out (RS1).

| Rule | Design |
|---|---|
| Ingress into a mesh namespace | The generator adds **15008** next to the application's port, with the same sources. Emitted by `gen_tenant_namespace` from the contract (`hbone_port`), never by hand |
| Egress from a mesh namespace | 15008 towards the mesh namespaces it calls |
| Kubelet probes | They arrive from `169.254.7.127`. With an ingress default-deny, the `NetworkPolicy` must admit them. Istio's guide solves it with a `CiliumClusterwideNetworkPolicy`, which GKE's managed Dataplane V2 **does not expose**. Plan: an `ipBlock` rule `169.254.7.127/32` in every mesh namespace **(verify that Dataplane V2 enforces it and that probes pass, VS1, the main verification)** |
| VPC firewall | 15008 between nodes stays inside the `/17`: egress through the internal allow (`network-qa` DW6), ingress through the intra-cluster rules GKE creates for its pod range. No new rule |

If VS1 fails (probes do not pass with any `NetworkPolicy` expressible on GKE), the deployment stops: the mesh is not activated in `qa` until there is a supported way. The default-deny is not removed to make it work.

---

## 7. Envoy Gateway inside the mesh

| Leg | Before | With the mesh |
|---|---|---|
| GLB → Envoy | HTTP 8080, no certificate (DG14) | **Unchanged.** The GFEs (`35.191.0.0/16`, `130.211.0.0/22`) have no mesh identity |
| Envoy → backend | The application's TLS if it has one (Keycloak 8443); in clear if not | Through ztunnel with mTLS and the Gateway's identity; the backend's `AuthorizationPolicy` admits it by principal |

**The problem.** With `PeerAuthentication` STRICT in `envoy-gateway-system`, ztunnel would reject the GFEs and the GLB's health checks, and the whole edge would be left without backends (RS5).

**The design.** `envoy-gateway-system` carries `PeerAuthentication` **`PERMISSIVE`** on ports 8080 and readiness, and STRICT on the rest **(verify that ztunnel enforces `portLevelMtls` in ambient, VS2)**. Clear-text ingress remains limited to the GFEs by the `NetworkPolicy` (Envoy Gateway §9.3). Plan B if ztunnel does not enforce it: Envoy's proxies do not join the mesh and the backends admit the route's port in `PERMISSIVE`. The Envoy → backend leg then loses identity and is protected only by the `NetworkPolicy`.

---

## 8. Observability

The rules are declared by the monitoring archetype (monitoring §5.1): monitoring joins the mesh and requires `mesh`, so `mesh` cannot require `monitoring`. It is the same cycle as for cert-manager and Envoy Gateway.

| Alert | Signal | Threshold |
|---|---|---|
| Node without ztunnel | kube-state-metrics: `Ready` DaemonSet pods versus nodes | Any node without ztunnel for 5 min: its mesh pods talk to nobody |
| istiod configuration errors | `pilot_xds_push_errors`, `pilot_total_xds_rejects` | Any, sustained for 10 min |
| Connections denied by policy | ztunnel metrics (`istio_tcp_connections_opened_total` with `response_flags`) **(names to be confirmed, VS8)** | An increase outside a deployment: almost always an undeclared caller |
| Identity certificates | istio-csr metrics and `certmanager_certificate_expiration_timestamp_seconds` for `mesh-ca` | Intermediate < 60 days; istio-csr requests in error > 0 for 10 min |
| istiod webhook | `apiserver_admission_webhook_rejection_count` for `istio-validator` | Rejections for "not reachable" |

Kiali is not installed on day one. The Istio Grafana dashboards (ztunnel, control plane) go in the monitoring chart with their sidecar label.

---

## 9. The `mesh` 1.0.0 contract

### 9.1 Outputs and traits

| Output | Value on `qa` | Used by |
|---|---|---|
| `trust_domain` | `qa.mesh.disasterproject.internal` | `AuthorizationPolicy` generators |
| `namespace_label` | `{ "istio.io/dataplane-mode" = "ambient" }` | `gen_tenant_namespace` |
| `hbone_port` | `15008` | `NetworkPolicy` generator (§6) |
| `control_plane_namespace` | `istio-system` | Rules of §11.2 |
| `waypoint_class` | `istio-waypoint` | The waypoint generator (§2.2) |
| `node_stack_id` | `gcp-qa-mesh-node` | Consumers' `after` (§4.1) |

| Trait | Meaning |
|---|---|
| `ambient` | Sidecar-free data plane: one ztunnel per node |
| `authz-policy` | `AuthorizationPolicy` by SPIFFE identity |
| `waypoint` | Per-namespace L7 policy, on request |

### 9.2 What a consumer writes

```yaml
# archetypes/keycloak/manifest.yaml (excerpt)
requires:
  - capability: mesh
    version: "^1.0.0"
    traits: [ambient, authz-policy]
```

Nothing else. The label, the policies and the `after` are generated by the platform from the contract and from the list of callers the consumer already declares for its `NetworkPolicy`.

---

## 10. The archetype

### 10.1 Manifest

```yaml
# archetypes/mesh-istio-gke/manifest.yaml
apiVersion: archetype/v1
kind: Archetype

metadata:
  name: mesh-istio-gke
  version: 1.0.0
  layer: 3
  kind: catalog
  description: Istio in ambient mode, identity through istio-csr against an internal-ca intermediate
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
  pods: 4                 # istiod ×2, istio-csr ×2; DaemonSets are counted per node separately
  workload_identities: 0
```

`runtimes: [gke]`: `global.platform=gke`, the `system-node-critical` quota and the webhook port are GKE's. On EKS and AKS they would be `mesh-istio-eks` and `mesh-istio-aks`, with the same Istio and other platform values. **It does not require `monitoring`** (§8) **or `ingress`**: the Gateway requires `mesh`.

### 10.2 The stacks

| Stack | Content | Inputs via sharing |
|---|---|---|
| `control-plane` | Namespace `istio-system` (PSS `restricted`); `helm_release` of `istio-base` (CRDs, `keep`), of **istiod** (`profile=ambient`, `global.platform=gke`, `ENABLE_CA_SERVER=false`, `trustDomain`) and of **istio-csr**; own chart with the `mesh-ca` `Certificate` and `ClusterIssuer`, the `mesh-workloads` `CertificateRequestPolicy`, the `NetworkPolicy` of §11.3 and the `Constraint`s of §11.2 | `cluster_endpoint`, `cluster_ca`; `issuer_name` from `certs` |
| `node` | Namespace `istio-node` (PSS `privileged`, §11.2); `system-node-critical` `ResourceQuota`; `helm_release` of **istio-cni** and **ztunnel**, both with `global.platform=gke`; ztunnel PDB | `cluster_*` |

**Why two stacks.** An istiod upgrade is routine and cuts no traffic. A change to ztunnel or istio-cni cuts the connections of every node it touches (§12.2). With separate stacks, an istiod PR never plans a change to the data plane, and the data-plane upgrade follows its own procedure.

### 10.3 Order

| Edge | Type | Reason |
|---|---|---|
| `control-plane` → `gcp-qa-certs-ca` | `after` + `input` of `issuer_name` | The intermediate needs `internal-ca` |
| `control-plane` → `gcp-qa-policy-exemptions` | `after` | `istio-node` and the `mesh-ca` `ClusterIssuer` depend on gaps that Gatekeeper opens (§11.2) |
| `node` → `control-plane` | `after` | ztunnel needs istiod (xDS) and istio-csr (certificates) to start |
| Consumers → `gcp-qa-mesh-node` | `after` | §4.1. Includes `gcp-qa-gateway-proxy`, `gcp-qa-monitoring`, Keycloak and SonarQube |

Destruction in reverse order: first the label is removed from the consumer namespaces, then `node` and finally `control-plane`. A labelled namespace without ztunnel has no network towards the mesh.

---

## 11. Policies and network

### 11.1 `assert` at generation

```hcl
assert {
  assertion = global.mesh_values.global.platform == "gke"
  message   = "mesh: global.platform=gke — without it istio-cni does not chain and no pod joins the mesh, with no error (RS6)"
}
assert {
  assertion = global.mesh_values.meshConfig.trustDomain == "${global.env}.mesh.disasterproject.internal"
  message   = "mesh: trustDomain per environment, never cluster.local (§3.1)"
}
assert {
  assertion = global.mesh_values.pilot.env.ENABLE_CA_SERVER == "false"
  message   = "mesh: istiod signs nothing; identity is issued by istio-csr against mesh-ca (DS4)"
}
```

### 11.2 Gatekeeper and conftest

| Rule | Owner | What it checks |
|---|---|---|
| **P14 (new, core):** mesh labels | `policy-gatekeeper` | `istio.io/dataplane-mode: ambient` only in namespaces whose archetype requires `mesh` (list from `resolution.json`, like P11). `istio-injection` and `sidecar.istio.io/inject` on no object: this mesh uses no sidecars |
| `istio-node` in Gatekeeper's §5.2 list | `policy-gatekeeper` opens the gap; `mesh-istio-gke` bounds it | PSS `privileged`. Only the istio-cni and ztunnel images by digest; capabilities from a closed list (`NET_ADMIN`, `SYS_ADMIN`, `NET_RAW` in ztunnel; `privileged` only in istio-cni); `hostPath` only to the CNI directories. **P13 excludes `istio-node`**, with this bounding in its place |
| Istio kinds | `mesh-istio-gke` | `AuthorizationPolicy`, `PeerAuthentication`, `RequestAuthentication` and `Telemetry` only in mesh namespaces and never in `istio-system`; `EnvoyFilter`, `ServiceEntry`, `Sidecar`, `VirtualService` and `DestinationRule` reserved to the platform; `PeerAuthentication` `DISABLE` forbidden |
| `Gateway` with `istio-waypoint` | `gateway-envoy-gke` (its reserved-kinds rule), extended | Only the generated waypoint, named `waypoint`, in a namespace with the `waypoint` trait |
| `ClusterIssuer` `mesh-ca` | `cert-manager` (its §9.2 rule), extended | Admitted by name; any other `ClusterIssuer` stays forbidden |
| **G1:** consistent label | conftest | A consumer with the label of §4.1 has `after` `node_stack_id`, its `NetworkPolicy` includes `hbone_port` and its `AuthorizationPolicy` is not empty |
| **G1:** the intermediate's name constraints | conftest, on `_rendered/` | The `mesh-ca` `Certificate` carries critical `nameConstraints` with exactly the subtrees of §3.2; without them the chart does not merge |

### 11.3 Network

| Source | Destination | Port | Note |
|---|---|---|---|
| GKE control plane | istiod webhook (`istio-validator` and the injector, which is not used) | **15017** by default | Private GKE only reaches the nodes on 443 and 10250 (`gke-qa` §2.3). **First:** have istiod listen for the webhook on 10250, if the chart allows it (VS3). **Plan B:** a firewall rule from the control plane range to 15017 on the `system` nodes, written by this archetype (whoever claims, writes; `CLAUDE.md`). The `gke-qa` `assert` then admits that single exception by name |
| ztunnel | istiod | 15012 (xDS) | |
| ztunnel, istiod | istio-csr | 443 (CA gRPC) | |
| ztunnel ↔ ztunnel | — | 15008 | Inside the `/17` (§6) |
| Prometheus | istiod, ztunnel, istio-csr | 15014, 15020, 9402 | |
| istiod, istio-csr | Kubernetes API | 443 | |
| All | kube-dns | 53 | |
| All | Internet | **Denied** | Images come from the landing zone's Artifact Registry (P2). Since Istio 1.31 they are no longer published to `gcr.io/istio-release`: they are copied from Docker Hub by digest |

**The validating webhook.** istiod registers it with `failurePolicy: Fail` once ready. If istiod goes down, changes to Istio kinds are rejected, and to nothing else: a consumer's `apply` that generates an `AuthorizationPolicy` fails until istiod is back. Accepted: it is failing closed on the security policy.

---

## 12. Execution

### 12.1 First deployment

After cert-manager and before the Gateway, monitoring, Keycloak and SonarQube. The order is: `gcp-qa-mesh-control-plane`, `gcp-qa-mesh-node` and then the consumers one by one, starting with SonarQube (the one that depends least on others).

**Exit criterion:**
- SonarQube responds through the Gateway.
- `istioctl ztunnel-config workloads` shows it with protocol `HBONE`.
- A test pod without identity in the `default` namespace does not reach SonarQube.
- Kubelet probes pass (VS1).

### 12.2 Upgrades

| Piece | How | Cut |
|---|---|---|
| CRDs | `istio-base` first, in its own PR | None |
| istiod | Canary revision with `istio.io/rev` and a `default` revision tag that moves last | None: ztunnel reconnects |
| istio-csr | Normal `helm_release`, 2 replicas, PDB | None: leaves last 1 h |
| **ztunnel** | DaemonSet with `maxUnavailable: 1`; each node loses its mesh connections during the restart | **Yes, per node** (RS4). Done in a window; in `prod`, with a new pool and drain, like a node upgrade |
| istio-cni | Same as ztunnel, after it | New pods on that node wait for the plugin to come back |

Istio supports skipping at most one minor version of the control plane relative to the data plane. One minor is raised at a time.

### 12.3 Rollback

| What | How |
|---|---|
| A consumer | Remove `mesh` from its manifest: the generator withdraws the label and the policies. Its traffic goes back to running without the mesh when connections restart |
| The whole mesh | Remove all consumers (one PR), then `node` and `control-plane`. The `mesh-ca` `ClusterIssuer` and the intermediate are deleted; the `internal-ca` root is not touched |

---

## 13. Changes to other documents

| Document | Change | Status |
|---|---|---|
| `registry/traits.yaml` and `schemas/archetype-manifest.schema.json` | Traits `ambient`, `authz-policy` and `waypoint`, with the enum equal to the registry | **Applied** |
| AM, traits-by-domain table | "Mesh" row | **Applied** |
| `qa` binding (SonarQube E1 §… and the Cloud SQL variant) | `mesh: { archetype: mesh-istio-gke, version: 1.0.0, stack_id: gcp-qa-mesh }` | **Applied** |
| Gatekeeper §4.1 and §5.2 | P14; `istio-node` in the list of namespaces with PSS other than `restricted`; P13 excludes `istio-node` | **Applied** |
| Envoy Gateway §1 | East-west traffic: Istio ambient in the namespaces that join the mesh; the proxies join (§7) | **Applied** |
| cert-manager §3 and §9.2 | `mesh-workloads` and `mesh-ca-intermediate` policies; `mesh-ca` `ClusterIssuer` admitted by name; note in RT7 | **Applied** |
| `network-qa` and `gke-qa` §2.3 | 15008 in the `NetworkPolicy` convention; istiod's webhook port | **Applied** |
| Consumer manifests (Envoy Gateway, monitoring, Keycloak, SonarQube) | `requires: mesh` with `[ambient, authz-policy]` (§9.2) | Pending: lands with each consumer in phase 3 (§17) |
| Monitoring §5.1 | The alerts of §8 | Pending its review: added when the proposal is approved |
| `risk-register.md` | R74–R77 (from RS1, RS2, RS3 and RS5) | **Applied** |
| `glossary.md` | ambient, ztunnel, waypoint, HBONE, istio-csr, SPIFFE trust domain | **Applied** |
| `CLAUDE.md` | Decision row on the mesh; traps for 15008 and the webhook port | **Applied** |

---

## 14. Decisions

| # | Decision | Status | Recommendation | Alternative |
|---|---|---|---|---|
| DS1 | Data plane | **Decided** | Ambient: one ztunnel per node, waypoints on request | Sidecars: restart of every application on each upgrade and a second sidecar next to Cloud SQL's |
| DS2 | Management | **Decided** | Self-managed Istio OSS | Cloud Service Mesh (deprecated on GKE; `TRAFFIC_DIRECTOR` without ambient) |
| DS3 | Scope | **Decided** | Opt-in per consumer with `requires: mesh` | All application namespaces by default |
| DS4 | Identity CA | **Decided** | istio-csr against the `internal-ca` `mesh-ca` intermediate, with name constraints | istiod's self-signed CA: two roots and manual rotation |
| DS5 | Trust domain | Proposed | `<env>.mesh.disasterproject.internal` | `cluster.local` |
| DS6 | Namespaces | Proposed | `istio-system` (`restricted`) for the control plane; `istio-node` (`privileged`) for ztunnel and istio-cni | Everything in `istio-system` with PSS `privileged` |
| DS7 | Authorization | Proposed | STRICT + default-deny + callers by principal, generated from the same list as the `NetworkPolicy` | mTLS only, no authorization |
| DS8 | Waypoints | Proposed | None; created by the archetype on request with the `waypoint` trait | A waypoint per namespace from day one |
| DS9 | The Gateway in the mesh | Proposed, pending VS2 | Inside, with `PERMISSIVE` only on the GLB ports | Outside, with the backends in `PERMISSIVE` on the route's port |
| DS10 | istiod webhook port | Proposed, pending VS3 | 10250 | 15017 with a named firewall rule |

---

## 15. Candidate risks

| # | Risk | Likelihood | Impact | Mitigation | In the register |
|---|---|---|---|---|---|
| RS1 | **`NetworkPolicy` without 15008**: mesh traffic is cut with no error and connections time out | High without generation | High — the consumer stops receiving traffic on joining the mesh | 15008 is emitted by the generator from `hbone_port`; G1 rule of §11.2 | R74 |
| RS2 | **Node privilege in istio-cni and ztunnel**: whoever compromises one sees all the node's mesh traffic and controls its network | Low | Critical | Own namespace; two images by digest; closed capabilities; only that namespace outside P13; upgrades kept current | R75 |
| RS3 | **A mesh leaf accepted as a `.svc` certificate**, or a tenant that asks `mesh-ca`: impersonation towards anyone who trusts `internal-ca-bundle` | Medium without name constraints | High | `nameConstraints` on `mesh-ca`; `mesh-workloads` only for istio-csr; VS4 | R76 |
| RS4 | **ztunnel upgrade**: each node loses its mesh connections while it restarts | High on every upgrade | Medium on `qa`, high on `prod` | Own stack; window; `maxUnavailable: 1`; on `prod`, new pool and drain | — |
| RS5 | **STRICT where clients without mesh arrive**: the GLB's GFEs rejected, the edge without backends | Medium | Critical — environment out of service | `PERMISSIVE` per port in `envoy-gateway-system` (§7); VS2; GLB backends alert (Envoy Gateway §6) | R77 |
| RS6 | **istio-cni without `global.platform=gke`**: labelled pods do not join the mesh, with no error | Medium | Medium — mTLS believed active and not | `assert` of §11.1; exit criterion of §12.1 | — |
| RS7 | **A namespace in the mesh without an `AuthorizationPolicy`**: there is encryption, but no authorization | Medium | Medium | Always generated together with the label; G1 rule | — |

---

## 16. Verifications

| # | Verification | Result that closes it |
|---|---|---|
| VS1 | **Kubelet probes with default-deny on managed Dataplane V2** | With the `NetworkPolicy` of §6 (`ipBlock` `169.254.7.127/32` and 15008), mesh pods pass liveness and readiness; without the rule, they fail. If there is no way for them to pass, the mesh is not activated (§6) |
| VS2 | `portLevelMtls` `PERMISSIVE` enforced by ztunnel in ambient | The GFEs and GLB health checks reach Envoy on 8080; a pod without identity reaches no other Envoy port |
| VS3 | istiod webhook on 10250 | `istioctl` creates an invalid `AuthorizationPolicy` and the webhook rejects it; with the default port and no rule, it times out |
| VS4 | `nameConstraints` on `mesh-ca` | cert-manager issues the intermediate with the extension; a leaf with a `dnsName` outside what is permitted fails validation in a TLS client; ztunnel accepts the chain |
| VS5 | istio-csr with ztunnel as a trusted node | ztunnel obtains certificates for the pods on its node; if not, plan B of §3.2 applies |
| VS6 | Envoy → Keycloak through the mesh | Keycloak's route responds through the Gateway; `istioctl ztunnel-config` shows the connection with the Gateway's principal |
| VS7 | ztunnel upgrade on `qa` | Cut time per node measured; no errors outside the window |
| VS8 | ztunnel resources and metric names | Limits set with margin over what was measured; the alerts of §8 with real series |
| VS9 | Kafka and CNPG in the mesh (before admitting them) | Replication between brokers and between replicas with no errors under STRICT; decision to admit them or not |
| VS10 | Pinned version | Latest 1.31 patch with its Kubernetes matrix covering `qa`'s GKE version |

---

## 17. Implementation plan

| Phase | Content | Exit criterion | Effort |
|---|---|---|---|
| **0 · Verifications** | VS1, VS2, VS3, VS4 and VS5 in an ephemeral environment with a minimal cluster, Gatekeeper and cert-manager | Probes, GLB, webhook and certificate chain confirmed, or plan B chosen for each | 2 days |
| **1 · Control plane** | `control-plane`: istiod, istio-csr, `mesh-ca`, policies | istiod `Ready`; istio-csr issues its own certificate | 1 day |
| **2 · Data plane** | `node`: istio-cni, ztunnel; P14 in `dryrun` | ztunnel `Ready` on all nodes; no namespace labelled yet | 1 day |
| **3 · Consumers** | SonarQube, Keycloak, monitoring and the Gateway, one by one, with their generated `NetworkPolicy` and `AuthorizationPolicy` | Criterion of §12.1 for each; P14 in `deny` | 2 days |
| **4 · Operation** | Alerts of §8 in monitoring; VS7 and VS8; upgrade procedure of §12.2 rehearsed | A full patch upgrade on `qa` | 1 day |
