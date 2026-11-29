# WSO2 API Manager en `qa` — API Gateway con portal y alta de credenciales por autoservicio

| | |
|---|---|
| **Estado** | Propuesta · revisión 1 · alternativa a [`api-gateway-apisix-qa`](../api-gateway-apisix-qa/README.md). **Ninguna elegida** |
| **Alcance** | Un API Gateway detrás de Envoy Gateway para las APIs de `qa`: dónde se coloca, componentes y alta disponibilidad, datos, identidad con Keycloak como Key Manager, APIs como código, credenciales por autoservicio, red, políticas, observabilidad, ejecución y plan |
| **Por qué ahora** | Hay consumidores de APIs, internos o externos, que necesitan un catálogo y obtener credenciales sin pedirlas a la plataforma. Envoy Gateway publica rutas y autentica usuarios; no gestiona APIs, suscripciones ni credenciales |
| **Especificación de referencia** | `envoy-gateway-qa` (borde, `ingress` 3.2.0), `keycloak-qa` (realm, clientes, reconciliador), `edge-qa` (hostnames públicos), `postgres-cloudsql-qa`, `gatekeeper-qa`, `external-secrets-qa`, `monitoring-qa` |
| **Versiones** | WSO2 API Manager 4.7 (JDK 21), conector de Keycloak de WSO2, charts `wso2/helm-apim` 4.7 **(fijar la última patch al implementar, VWS6)** |
| **Diagramas** | `diagrams/*.mmd` (fuente Mermaid) y `diagrams/*.svg` (renderizados). `diagrams/01-presentation-blocks.svg` (1920×1080, para presentaciones) se genera con `01-presentation-blocks.py`, no con Mermaid |
| **Identificadores locales** | Decisiones `DWS1…`, riesgos candidatos `RWS1…`, verificaciones `VWS1…` |

Nada de este documento reabre decisiones de `CLAUDE.md`: Envoy Gateway sigue siendo el ingress y el API Gateway es un backend suyo.

![WSO2 API Manager en bloques](diagrams/01-presentation-blocks.svg)

Fuente: [`diagrams/01-presentation-blocks.py`](diagrams/01-presentation-blocks.py) — vista de presentación; el detalle está en §1–§9.

---

## 0. Requisitos y cómo los cubre cada solución

La misma tabla está en `api-gateway-apisix-qa` §0.

| Requisito | WSO2 API Manager | Apache APISIX |
|---|---|---|
| Licencia OSS sin funciones restringidas | Apache 2.0, suite completa **(binarios frente a código, VWS1)** | Apache 2.0 (ASF), sin edición recortada |
| Alta disponibilidad en la edición libre | Despliegue distribuido en clúster | Data plane sin estado; configuración declarativa standalone desde Git, sin etcd (`api-gateway-apisix-qa` DAX2) |
| OIDC con Keycloak | Keycloak como Key Manager externo (conector nativo) | Plugin `openid-connect` (JWKS, introspección, flujo de código) y `authz-keycloak` |
| Autoservicio de credenciales | El portal crea clientes en Keycloak | No: el alta de clientes se hace fuera del gateway |
| Carga de OpenAPI | Importación nativa y linting con Spectral | Importación con ADC (`adc convert openapi`) |
| Validación contra OpenAPI | Petición y respuesta | Petición (`oas-validator`) |

**Cuándo elegir cada una.**

| Solución | Cuándo |
|---|---|
| WSO2 API Manager | Hay consumidores, internos o externos, que necesitan portal y alta de credenciales por autoservicio |
| Apache APISIX | Basta con un gateway gestionado por GitOps, y el alta de clientes se hace en Keycloak o con IaC |

**Riesgos a validar en la PoC.**

| Solución | Riesgo | Verificación |
|---|---|---|
| WSO2 | Licencia de los binarios frente al código de GitHub | VWS1 |
| WSO2 | Política de parches entre versiones | VWS2 |
| WSO2 | Compatibilidad del conector con la versión de Keycloak de `keycloak-qa` | VWS3 |
| WSO2 | Coste de rendimiento de la validación de esquema | VWS4 |
| APISIX | Madurez de `oas-validator` | `api-gateway-apisix-qa` VAX1 |
| APISIX | Madurez de la conversión de ADC y de su salida para el modo standalone | `api-gateway-apisix-qa` VAX2 |

La tabla original preveía etcd para APISIX. `api-gateway-apisix-qa` usa el modo standalone sin etcd (DAX2): la configuración vive en Git y no hay un almacén más que operar.

---

## 1. Dónde se coloca

![El camino de una petición](diagrams/02-traffic-path.svg)

Fuente: [`diagrams/02-traffic-path.mmd`](diagrams/02-traffic-path.mmd)

**Detrás de Envoy Gateway** (DWS1). GLB → Envoy Gateway → gateway de WSO2 → servicio. El borde, el certificado y la decisión "Envoy Gateway para ingress" no cambian.

| Hostname | Ruta en Envoy Gateway | Quién autentica |
|---|---|---|
| `api.<public_id>.disasterproject.com` | `HTTPRoute` al gateway de WSO2, **sin `SecurityPolicy`** | El gateway de WSO2, con tokens de Keycloak. Una `SecurityPolicy` OIDC redirigiría a cada cliente máquina al IdP (R44) |
| `developer.<public_id>.disasterproject.com` | `HTTPRoute` al portal (DevPortal), sin `SecurityPolicy` | El propio portal, por OIDC contra el realm `disasterproject` (§3) |
| Publisher y Admin | **No enrutados** en el Gateway público | Solo por `kubectl port-forward` o un `Gateway` interno, con OIDC (DWS5) |

**Un dueño por función.**

| Función | Dueño |
|---|---|
| WAF por entorno, TLS público | Cloud Armor y el GLB (`edge-qa`) |
| Enrutado por hostname, Coraza si se adopta (`mesh-options-qa`) | Envoy Gateway |
| Autenticación de las APIs, suscripciones, cuotas por aplicación, validación contra OpenAPI | El gateway de WSO2 |
| Emisión de tokens y clientes | Keycloak (§3) |
| Autorización entre servicios | El mesh, si se elige (§6) |

---

## 2. Componentes y despliegue

Arquetipo candidato `api-gateway-wso2`, capa 4, después de `keycloak`: depende de él para la identidad. La capacidad candidata `api-management` **no se añade al registro** hasta elegir.

| Componente | Réplicas | Qué hace |
|---|---|---|
| Control plane (ACP) | 2 | Publisher, DevPortal, Admin y la parte de Key Manager que habla con Keycloak. Patrón ACP + TM + GW de `wso2/helm-apim` (DWS4) |
| Traffic Manager | 2 | Cuotas distribuidas y eventos hacia los gateways |
| Gateway universal | 2, con HPA | Tráfico de las APIs |

| Aspecto | Diseño |
|---|---|
| Pool | `apps`; ninguno necesita el pool `system` ni `gvisor` |
| PSS | `restricted`: sin root, `readOnlyRootFilesystem` con `emptyDir` para `tmp` y `repository/logs` **(verificar con las imágenes, VWS6)** |
| Imágenes | Construidas en CI desde el código fuente de la versión fijada, con el driver JDBC de PostgreSQL, y publicadas en el repositorio `third-party` de Artifact Registry. Desplegadas por digest (P2). Construir desde el código es también la salida si VWS1 confirma que los binarios no son libres |
| Datos | Instancia Cloud SQL propia por `database-platform`, como Keycloak: bases `apim_db` y `shared_db`, usuario IAM por el proxy de Cloud SQL **(verificar PostgreSQL en 4.7, VWS6)** |
| Memoria | JVM con límites explícitos (DG §8.3): 2 GiB de heap en ACP y gateway, `-Xmx` por debajo del límite del contenedor (RWS4) |
| PDB | `minAvailable: 1` por componente |

---

## 3. Identidad

![Alta de credenciales por autoservicio](diagrams/03-credential-self-service.svg)

Fuente: [`diagrams/03-credential-self-service.mmd`](diagrams/03-credential-self-service.mmd)

**Keycloak como Key Manager** (DWS2). El Key Manager residente de WSO2 se desactiva para emitir tokens; los tokens los emite Keycloak y el gateway los valida por JWKS.

**Un realm aparte para los clientes de APIs** (DWS3). El conector crea clientes en Keycloak con una cuenta de servicio que tiene `manage-clients`. En el realm `disasterproject` esa cuenta podría reescribir las redirect URIs de SonarQube o de Grafana: es la escalada que `keycloak-qa` §6.2 prohíbe. Por eso:

| Realm | Qué contiene | Quién escribe |
|---|---|---|
| `disasterproject` | Usuarios (de Entra) y clientes de las aplicaciones. El DevPortal y el Publisher son un cliente OIDC más, por `keycloak-qa` §6 | El reconciliador de `keycloak-qa` |
| `disasterproject-api` | Solo clientes de APIs, con `client_credentials` o flujo de código. Sin usuarios propios | La base, el reconciliador; los clientes, el conector de WSO2 |

| Aspecto | Diseño |
|---|---|
| Nombre | Igual en todos los entornos y sin el nombre del entorno: sale en el issuer público (`edge-qa` DL10) |
| Cuenta del conector | Cliente `wso2-key-manager` en `disasterproject-api`, con `manage-clients`, `view-clients` y `query-clients` de **ese** realm; ningún rol en `master` ni en `disasterproject` |
| Su secreto | En Secret Manager, `qa-wso2-key-manager`, leído por ESO en el namespace de WSO2 |
| Clientes creados por WSO2 | keycloak-config-cli no los toca: gestiona solo lo que él creó (`keycloak-qa` §6.3) |
| Issuer | `https://sso.<public_id>.disasterproject.com/realms/disasterproject-api`. El descubrimiento y el JWKS se leen por el Service interno de Keycloak, como Envoy Gateway (R22) **(verificar con hostname v2, VWS3)** |

---

## 4. APIs como código

Una API no se crea a mano en el Publisher (DWS7). Se declara en el repositorio del consumidor y llega por un tenant resource, como los clientes de Keycloak:

| Paso | Qué |
|---|---|
| Declaración | `ConfigMap` `api-<instancia>-<nombre>` en el namespace de WSO2, con el proyecto de `apictl`: el OpenAPI, `api.yaml` y el endpoint del backend |
| CI del consumidor | Spectral sobre el OpenAPI con el conjunto de reglas de la plataforma; falla en error |
| G1 | El `context` empieza por `/<instancia>/`; el endpoint es un Service del namespace de la misma instancia; el hostname es `api.<public_id>` |
| Reconciliador | `CronJob` `wso2-api-config` cada 5 min: `apictl import api --update` por cada `ConfigMap` etiquetado, con su propia credencial de publicador. Un `ConfigMap` borrado retira la API |
| Publisher | Las personas tienen solo lectura; el rol `Internal/publisher` lo tiene solo la cuenta del reconciliador |

**Validación contra OpenAPI.** WSO2 valida petición y respuesta. La de respuesta se activa solo en las APIs que la piden (DWS6): cada respuesta se analiza entera en el gateway y su coste se mide antes (VWS4).

---

## 5. Credenciales

| Paso | Quién |
|---|---|
| Alta de una aplicación y suscripción a una API | El consumidor, en el DevPortal, con su usuario de Entra |
| Cliente en Keycloak | El conector, en `disasterproject-api` |
| Client secret | Lo muestra el DevPortal una vez; no se guarda en la plataforma |
| Rotación | Regenerar en el DevPortal; el secreto anterior deja de valer |
| Cuotas | Política de suscripción en WSO2, aplicada por el Traffic Manager entre réplicas |

Las APIs internas entre servicios de la plataforma no pasan por el DevPortal: sus clientes son tenant resources de `keycloak-qa` en `disasterproject-api`, con `serviceAccountsEnabled: true` **solo en ese realm** y sin ningún rol de administración.

---

## 6. Red y mesh

| Regla | Contenido |
|---|---|
| Entrada al gateway | Solo desde `envoy-gateway-system` en el puerto HTTP del gateway |
| Entrada a ACP | Desde `envoy-gateway-system` (DevPortal) y desde el reconciliador |
| Entre componentes | ACP ↔ Traffic Manager ↔ gateway, solo en sus puertos |
| Salida | Keycloak (Service interno), Cloud SQL por el proxy, y los Services de los backends declarados en §4 |
| Backends | Cada backend admite en su `NetworkPolicy` al namespace de WSO2, generado desde `allow-callers` |
| Mesh | Si se elige un mesh, el namespace de WSO2 se inscribe y cada backend admite la identidad del gateway en su `AuthorizationPolicy` (`istio-qa` §6) |

---

## 7. Políticas

| Regla | Dueño | Qué comprueba |
|---|---|---|
| `ConfigMap` `api-*` | `api-gateway-wso2` | Prefijo `api-<instancia>-`, etiquetas de instancia, proyecto `apictl` válido |
| `context` y endpoint | conftest (G1) | Los de §4; ningún endpoint fuera del namespace de la instancia |
| Publisher y Admin | conftest (G1) | Ninguna `HTTPRoute` del Gateway público hacia ellos |
| Clientes de Keycloak | `keycloak` | `serviceAccountsEnabled: true` solo con la etiqueta de realm `disasterproject-api` |
| Imágenes | `policy-gatekeeper` | P2 sin cambios |

---

## 8. Observabilidad

| Señal | Destino |
|---|---|
| Métricas JMX de los tres componentes | Prometheus, por el exportador de JMX |
| Logs de acceso del gateway (API, aplicación, código, latencia) | Loki |
| Analítica de APIs de WSO2 | Desactivada: Grafana sobre Loki y Prometheus cubre el mismo uso sin otro servicio |
| Alertas | Gateway sin réplicas listas; tasa de 401 o 403 por encima de su línea base; reconciliador fallido dos veces seguidas |

---

## 9. Ejecución y upgrades

| Paso | Contenido | Criterio de salida |
|---|---|---|
| 1 | Realm `disasterproject-api` y cliente `wso2-key-manager` | El cliente existe con los roles de §3 y nada en `disasterproject` |
| 2 | Cloud SQL, ACP, Traffic Manager y gateway | Login en el DevPortal por OIDC; Publisher sin ruta pública |
| 3 | Conector de Keycloak | Una aplicación de prueba obtiene un token de `disasterproject-api` desde el DevPortal |
| 4 | Una API de un consumidor por el reconciliador | La API responde por `api.<public_id>`; sin token, 401 |
| 5 | Validación de petición; de respuesta solo donde se pida | VWS4 medido |

**Upgrades.** Una versión menor de WSO2 incluye migraciones de base de datos: se aplica como Keycloak, con una copia de Cloud SQL antes y sin vuelta atrás por imagen (DG §6). Los parches entre versiones dependen de VWS2.

---

## 10. Cambios a otros documentos

| Documento | Cambio | Estado |
|---|---|---|
| `envoy-gateway-qa` | Dos `HTTPRoute` sin `SecurityPolicy`, como la de Keycloak | Pendiente de la elección |
| `keycloak-qa` | Realm `disasterproject-api`; la lista blanca de §6.2 admite `serviceAccountsEnabled` en ese realm; la ruta pública de §8.1 añade `/realms/disasterproject-api/` para que los consumidores externos obtengan tokens | Pendiente de la elección |
| `edge-qa` | Hostnames `api` y `developer` reclamados | Pendiente de la elección |
| `gatekeeper-qa` | Reglas de §7 | Pendiente de la elección |
| `registry/` | Capacidad `api-management` | Pendiente de la elección |
| `CLAUDE.md` | Punto abierto 8 cerrado con la elección | Pendiente de la elección |

---

## 11. Decisiones

| # | Decisión | Estado | Recomendación | Alternativa |
|---|---|---|---|---|
| DWS1 | Posición | Propuesta | Detrás de Envoy Gateway | Sustituir a Envoy Gateway como ingress |
| DWS2 | Emisión de tokens | Propuesta | Keycloak como Key Manager externo | Key Manager residente de WSO2 |
| DWS3 | Realm de los clientes de APIs | Propuesta | `disasterproject-api`, aparte | El realm `disasterproject` |
| DWS4 | Topología | Propuesta | ACP + Traffic Manager + gateway, 2 réplicas cada uno | Todo en uno con 2 réplicas |
| DWS5 | Consolas | Propuesta | DevPortal público con OIDC; Publisher y Admin sin ruta pública | Las tres públicas con OIDC |
| DWS6 | Validación de respuesta | Propuesta | Solo en las APIs que la pidan, tras medir | En todas |
| DWS7 | Alta de APIs | Propuesta | Solo por el reconciliador desde Git; Publisher de solo lectura | Alta manual en el Publisher |

---

## 12. Riesgos candidatos

| # | Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|---|
| RWS1 | **Licencia de los binarios**: la distribución descargable o sus actualizaciones no son libres para producción | Media | Alto — sin parches o con un contrato no previsto | VWS1 antes de nada; imágenes construidas desde el código |
| RWS2 | **La cuenta del conector sobreprivilegiada** reescribe clientes de otras aplicaciones | Media sin realm aparte | Crítico — robo de sesiones por redirect URI | Realm `disasterproject-api` (DWS3); roles solo de ese realm |
| RWS3 | **Publisher o Admin publicados**: cualquiera con una cuenta de Entra cambia una API | Media | Alto | Sin ruta pública (DWS5); regla de G1; rol de publicador solo para el reconciliador |
| RWS4 | **Huella de la JVM y coste de la validación de esquema** | Alta | Medio — más nodos y latencia | Límites explícitos; validación de respuesta selectiva; VWS4 |
| RWS5 | **Una API de un tenant apunta a otro namespace** | Media sin control | Alto — exposición de un servicio ajeno | G1 sobre `context` y endpoint (§7) |

---

## 13. Verificaciones

| # | Verificación | Resultado que la cierra |
|---|---|---|
| VWS1 | Licencia de los binarios y de las imágenes frente al código de GitHub | Texto de la licencia de la versión fijada; decisión entre binario y compilación propia |
| VWS2 | Política de parches entre versiones | Cómo llegan los parches de seguridad a la edición libre y con qué retraso |
| VWS3 | Conector con la versión de Keycloak de `keycloak-qa` | Alta y borrado de un cliente desde el DevPortal; token válido en el gateway; descubrimiento por el Service interno |
| VWS4 | Coste de la validación de esquema | Latencia p95 y CPU con y sin validación de petición y de respuesta, con la carga de `qa` |
| VWS5 | Alta disponibilidad | Caída de un pod de cada componente sin errores en las APIs ni pérdida de cuotas |
| VWS6 | Imágenes y datos | Imagen desde el código con PostgreSQL, en PSS `restricted`; esquemas creados en Cloud SQL |

---

## 14. Plan

| Fase | Contenido | Criterio de salida |
|---|---|---|
| 0 | VWS1 y VWS2 | Licencia y parches aceptables; si no, la propuesta se descarta |
| 1 | VWS3, VWS5 y VWS6 en un entorno efímero | Cerradas |
| 2 | Pasos 1–4 de §9 en `qa` | Sus criterios |
| 3 | Paso 5 y VWS4 | Validación activa donde se pidió |

Esfuerzo: 12–15 días, la mayor parte en las imágenes, el conector y el reconciliador.
