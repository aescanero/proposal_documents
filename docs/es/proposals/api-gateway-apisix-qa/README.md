# Apache APISIX en `qa` — API Gateway gestionado por GitOps, en modo standalone

| | |
|---|---|
| **Estado** | Propuesta · revisión 1 · alternativa a [`api-gateway-wso2-qa`](../api-gateway-wso2-qa/README.md). **Ninguna elegida** |
| **Alcance** | Un API Gateway detrás de Envoy Gateway para las APIs de `qa`: dónde se coloca, despliegue sin etcd, configuración declarativa generada en CI, identidad con Keycloak, APIs como código, credenciales por IaC, red, políticas, observabilidad, ejecución y plan |
| **Por qué ahora** | Las APIs de `qa` necesitan autenticación por token, cuotas y validación contra su OpenAPI en un punto común. Envoy Gateway publica rutas y autentica usuarios; no valida contra OpenAPI ni aplica políticas por API |
| **Especificación de referencia** | `envoy-gateway-qa` (borde, `ingress` 3.2.0), `keycloak-qa` (realm, clientes como tenant resources), `edge-qa` (hostnames públicos), `source-hydration` (`_rendered/`, G0), `gatekeeper-qa`, `external-secrets-qa`, `monitoring-qa` |
| **Versiones** | Apache APISIX 3.17, ADC fijado con `mise`, chart `apisix/apisix` **(fijar la última patch al implementar, VAX5)** |
| **Diagramas** | `diagrams/*.mmd` (fuente Mermaid) y `diagrams/*.svg` (renderizados). `diagrams/01-presentation-blocks.svg` (1920×1080, para presentaciones) se genera con `01-presentation-blocks.py`, no con Mermaid |
| **Identificadores locales** | Decisiones `DAX1…`, riesgos candidatos `RAX1…`, verificaciones `VAX1…` |

Nada de este documento reabre decisiones de `CLAUDE.md`: Envoy Gateway sigue siendo el ingress y el API Gateway es un backend suyo.

![Apache APISIX en bloques](diagrams/01-presentation-blocks.svg)

Fuente: [`diagrams/01-presentation-blocks.py`](diagrams/01-presentation-blocks.py) — vista de presentación; el detalle está en §1–§9.

---

## 0. Requisitos y cómo los cubre cada solución

La misma tabla está en `api-gateway-wso2-qa` §0.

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
| WSO2 | Licencia de los binarios frente al código de GitHub | `api-gateway-wso2-qa` VWS1 |
| WSO2 | Política de parches entre versiones | `api-gateway-wso2-qa` VWS2 |
| WSO2 | Compatibilidad del conector con la versión de Keycloak de `keycloak-qa` | `api-gateway-wso2-qa` VWS3 |
| WSO2 | Coste de rendimiento de la validación de esquema | `api-gateway-wso2-qa` VWS4 |
| APISIX | Madurez de `oas-validator` | VAX1 |
| APISIX | Madurez de la conversión de ADC y de su salida para el modo standalone | VAX2 |

La tabla original preveía etcd para APISIX. Esta propuesta usa el modo standalone sin etcd (DAX2): la configuración vive en Git y no hay un almacén más que operar.

---

## 1. Dónde se coloca

![El camino de una petición](diagrams/02-traffic-path.svg)

Fuente: [`diagrams/02-traffic-path.mmd`](diagrams/02-traffic-path.mmd)

**Detrás de Envoy Gateway** (DAX1). GLB → Envoy Gateway → APISIX → servicio. El borde, el certificado y la decisión "Envoy Gateway para ingress" no cambian.

| Hostname | Ruta en Envoy Gateway | Quién autentica |
|---|---|---|
| `api.<public_id>.disasterproject.com` | `HTTPRoute` a APISIX, **sin `SecurityPolicy`** | APISIX, con tokens de Keycloak. Una `SecurityPolicy` OIDC redirigiría a cada cliente máquina al IdP (R44) |

No hay consolas: APISIX Dashboard no funciona sin etcd y no hace falta, porque la configuración es Git.

**Un dueño por función.**

| Función | Dueño |
|---|---|
| WAF por entorno, TLS público | Cloud Armor y el GLB (`edge-qa`) |
| Enrutado por hostname, Coraza si se adopta (`mesh-options-qa`) | Envoy Gateway |
| Autenticación de las APIs, cuotas por API, validación de peticiones contra OpenAPI | APISIX |
| Emisión de tokens y clientes | Keycloak (§3) |
| Autorización entre servicios | El mesh, si se elige (§6) |

---

## 2. Componentes y despliegue

Arquetipo candidato `api-gateway-apisix`, capa 4, después de `keycloak`: depende de él para la identidad. La capacidad candidata `api-management` **no se añade al registro** hasta elegir.

| Aspecto | Diseño |
|---|---|
| Modo | **Standalone por fichero** (DAX2): `deployment.role: data_plane` y `config_provider: yaml`. APISIX lee `apisix.yaml` de un `ConfigMap` montado y lo recarga al cambiar, sin reinicio |
| Por qué no etcd | Un almacén con estado, 3 réplicas, copias y su propia superficie (la Admin API escribe en él). Sin etcd, lo que corre es lo que se revisó en Git |
| Por qué no el standalone por API | Guarda la configuración solo en memoria: un pod nuevo arranca vacío hasta que algo se la empuja. Está pensado para el Ingress Controller y ADC, y su documentación desaconseja usarlo directamente |
| Admin API | **Inexistente**: el rol `data_plane` no la expone (DAX7). Nadie puede cambiar una ruta en caliente |
| Réplicas | 2, con HPA por CPU y PDB `minAvailable: 1`. Sin estado: cualquier réplica sirve cualquier petición |
| Pool y PSS | `apps`; PSS `restricted` con `emptyDir` para `logs` y la caché **(verificar con la imagen oficial, VAX5)** |
| Imagen | `apache/apisix` de la versión fijada, copiada al repositorio `third-party` de Artifact Registry y desplegada por digest (P2) |
| Datos | Ninguno |

---

## 3. Identidad

**`openid-connect` en modo bearer** (DAX3). Cada ruta valida el token por JWKS (`bearer_only: true`, `use_jwks: true`): no hace falta client secret en el gateway. La introspección queda para las APIs que necesiten revocación inmediata, con el secreto por `$env://` desde un `Secret` de ESO, nunca en `apisix.yaml` (RAX3).

**`authz-keycloak`** solo donde la autorización por recurso se gestione en Keycloak; si no, basta con los scopes del token.

**Los clientes se dan de alta fuera del gateway** (DAX4), como tenant resources de `keycloak-qa` §6, en un realm aparte:

| Realm | Qué contiene | Por qué aparte |
|---|---|---|
| `disasterproject` | Usuarios y clientes de las aplicaciones | `serviceAccountsEnabled` sigue prohibido (`keycloak-qa` §6.2) |
| `disasterproject-api` | Solo clientes de APIs, con `client_credentials` o flujo de código | Un cliente máquina necesita cuenta de servicio; aquí se admite **sin ningún rol de administración**, y no puede tocar el realm de los usuarios |

| Aspecto | Diseño |
|---|---|
| Nombre del realm | Igual en todos los entornos y sin el nombre del entorno: sale en el issuer público (`edge-qa` DL10) |
| Audiencia | Cada ruta exige su `aud` o su scope: un token válido de otro cliente no abre otra API **(verificar el validador de claims, VAX4)** |
| Descubrimiento y JWKS | Por el Service interno de Keycloak, como Envoy Gateway (R22); el issuer sigue siendo el público con hostname v2 **(VAX4)** |
| Rotación de credenciales | La del consumidor: nueva versión del secreto en Secret Manager y el reconciliador de Keycloak la aplica (`keycloak-qa` §6.5) |

---

## 4. APIs como código

![De la OpenAPI a los pods](diagrams/03-config-flow.svg)

Fuente: [`diagrams/03-config-flow.mmd`](diagrams/03-config-flow.mmd)

`apisix.yaml` es un solo fichero para todas las APIs: un fan-in N→1. No lo escribe cada consumidor ni un controlador en el cluster: **lo genera CI** a partir de lo que declara cada consumidor (DAX8).

| Paso | Qué |
|---|---|
| Declaración | En la instancia del consumidor: `openapi.yaml` y `api.yaml` (plugins permitidos, cuotas, si se valida) |
| Conversión | `adc convert openapi` con la versión fijada; `api.yaml` añade los plugins de §3 y §5 |
| Fusión | `ci/hydrate.sh` junta las conversiones de todas las instancias del entorno y escribe `apisix.yaml` en `_rendered/` del stack de APISIX. G0 falla si está desactualizado |
| Revisión | El cambio de un consumidor aparece en el PR como diff del `apisix.yaml` completo, con `CODEOWNERS` de la plataforma |
| Despliegue | El stack de APISIX aplica el `ConfigMap`; los pods recargan el fichero (VAX3) |
| G1 | Cada ruta de una instancia lleva el prefijo `/<instancia>/` y el host `api.<public_id>`; su upstream es un Service del namespace de esa instancia; ningún valor parece un secreto |

**Validación contra OpenAPI.** `oas-validator` valida la petición (método, ruta, parámetros, cabeceras y cuerpo) antes del upstream; no valida respuestas. OpenAPI 3.1 y la especificación remota llegan en 3.17 (VAX1). Se activa primero solo registrando (`reject_if_not_match: false`) y después en rechazo, API por API (DAX5).

---

## 5. Cuotas

| Aspecto | Diseño |
|---|---|
| Plugin | `limit-count` con política `local` (DAX6) |
| Consecuencia | El límite es **por réplica**: con 2 réplicas, el efectivo es el doble, y con HPA varía. Se declara así en `api.yaml` |
| Límite global | Solo si una API lo necesita: política `redis` con Memorystore, una dependencia más |
| Por consumidor | Por `client_id` del token (`key_type: var`, `key: jwt_client_id` o equivalente) **(verificar, VAX4)** |

---

## 6. Red y mesh

| Regla | Contenido |
|---|---|
| Entrada | Solo desde `envoy-gateway-system` en el puerto HTTP de APISIX; las métricas desde `monitoring` |
| Salida | Keycloak (Service interno) y los Services de los upstreams declarados en §4 |
| Backends | Cada backend admite en su `NetworkPolicy` al namespace de APISIX, generado desde `allow-callers` |
| Mesh | Si se elige un mesh, el namespace de APISIX se inscribe y cada backend admite la identidad de APISIX en su `AuthorizationPolicy` (`istio-qa` §6) |

---

## 7. Políticas

| Regla | Dueño | Qué comprueba |
|---|---|---|
| Rutas por instancia | conftest (G1) | Las de §4: prefijo, host, upstream en el namespace propio |
| Sin secretos en la configuración | conftest (G1) | Ningún `client_secret`, `password` ni `key` literal en `apisix.yaml`: solo `$env://` o `$secret://` (RAX3) |
| Plugins permitidos | conftest (G1) | Lista cerrada: `openid-connect`, `authz-keycloak`, `oas-validator`, `limit-count`, `prometheus`, `proxy-rewrite`, `cors`. Nada que ejecute código (`serverless-*`, `ext-plugin-*`) |
| Sin Admin API | conftest (G1) | `deployment.role: data_plane` en los valores renderizados |
| Clientes de Keycloak | `keycloak` | `serviceAccountsEnabled: true` solo con la etiqueta de realm `disasterproject-api` |
| Imágenes | `policy-gatekeeper` | P2 sin cambios |

---

## 8. Observabilidad

| Señal | Destino |
|---|---|
| Métricas (plugin `prometheus`) | Prometheus, puerto interno |
| Logs de acceso con ruta, `client_id`, código y latencia | Loki |
| Versión de la configuración cargada | Métrica con el hash de `apisix.yaml`, comparada con el del último despliegue |
| Alertas | Sin réplicas listas; hash distinto del desplegado más de 5 min; tasa de 401, 403 o 400 de `oas-validator` por encima de su línea base |

---

## 9. Ejecución y upgrades

| Paso | Contenido | Criterio de salida |
|---|---|---|
| 1 | Realm `disasterproject-api` y un cliente de prueba | Token con `client_credentials` desde dentro y desde fuera |
| 2 | APISIX en standalone con un `apisix.yaml` vacío | Pods listos; ninguna Admin API escuchando |
| 3 | La generación de §4 en `ci/hydrate.sh` y G1 | G0 y G1 en verde; el diff del `apisix.yaml` en el PR |
| 4 | Una API de un consumidor | Responde por `api.<public_id>`; sin token, 401; token de otra audiencia, 403 |
| 5 | `oas-validator` en registro, después en rechazo | Dos semanas sin rechazos de peticiones legítimas |

**Upgrades.** Sin base de datos ni migraciones: una versión nueva es una imagen nueva con despliegue gradual, y la vuelta atrás es la imagen anterior. Los cambios de valores por defecto entre versiones (la 3.17 endureció `jwt-auth`, `key-auth` y `hmac-auth`) se revisan en el `apisix.yaml` renderizado.

---

## 10. Cambios a otros documentos

| Documento | Cambio | Estado |
|---|---|---|
| `envoy-gateway-qa` | Una `HTTPRoute` sin `SecurityPolicy`, como la de Keycloak | Pendiente de la elección |
| `keycloak-qa` | Realm `disasterproject-api`; la lista blanca de §6.2 admite `serviceAccountsEnabled` en ese realm; la ruta pública de §8.1 añade `/realms/disasterproject-api/` | Pendiente de la elección |
| `edge-qa` | Hostname `api` reclamado | Pendiente de la elección |
| `source-hydration` | La fusión de §4 en `ci/hydrate.sh` | Pendiente de la elección |
| `registry/` | Capacidad `api-management` | Pendiente de la elección |
| `CLAUDE.md` | Punto abierto 8 cerrado con la elección | Pendiente de la elección |

---

## 11. Decisiones

| # | Decisión | Estado | Recomendación | Alternativa |
|---|---|---|---|---|
| DAX1 | Posición | Propuesta | Detrás de Envoy Gateway | Sustituir a Envoy Gateway con el Ingress Controller de APISIX |
| DAX2 | Almacén de configuración | Propuesta | Standalone por fichero, sin etcd | etcd con 3 réplicas y ADC sincronizando; standalone por API |
| DAX3 | Validación del token | Propuesta | `openid-connect` bearer por JWKS | Introspección en todas las rutas |
| DAX4 | Alta de clientes | Propuesta | Tenant resources de `keycloak-qa` en `disasterproject-api` | Clientes creados a mano en Keycloak |
| DAX5 | `oas-validator` | Propuesta | Registro primero, rechazo por API | Rechazo desde el primer día |
| DAX6 | Cuotas | Propuesta | `limit-count` local, por réplica | Redis para todas |
| DAX7 | Admin API | Propuesta | Ninguna: rol `data_plane` | Admin API solo en la red interna |
| DAX8 | Quién escribe `apisix.yaml` | Propuesta | CI, fusionando las declaraciones de los consumidores | Un controlador en el cluster que fusiona `ConfigMap` |

---

## 12. Riesgos candidatos

| # | Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|---|
| RAX1 | **`oas-validator` inmaduro**: rechaza peticiones válidas o deja pasar inválidas | Media | Medio | Registro antes de rechazo; VAX1 con el conjunto de pruebas de cada API |
| RAX2 | **La conversión de ADC** no produce lo que el modo standalone carga | Media | Alto — sin forma de generar la configuración | VAX2 antes de nada; si falla, el generador escribe `apisix.yaml` directamente desde el OpenAPI |
| RAX3 | **Un secreto en `apisix.yaml`**, que es un `ConfigMap` y está en Git | Media sin control | Alto | Bearer por JWKS sin secreto; `$env://`; regla de G1 |
| RAX4 | **Una recarga corta tráfico** o carga un fichero a medias | Baja | Alto | Montaje del `ConfigMap` sin `subPath` (cambio atómico); VAX3; alerta de hash |
| RAX5 | **Una ruta de un tenant apunta a otro namespace** | Media sin control | Alto | G1 sobre prefijo y upstream (§7) |
| RAX6 | **El cambio de un consumidor redepliega el gateway de todos** | Alta | Bajo — recarga sin reinicio | Recarga en caliente; despliegue del stack sin reinicio de pods |

---

## 13. Verificaciones

| # | Verificación | Resultado que la cierra |
|---|---|---|
| VAX1 | `oas-validator` en 3.17 | Las pruebas de cada API pasan; una petición fuera de la especificación se registra o se rechaza según la configuración |
| VAX2 | ADC → `apisix.yaml` | Un OpenAPI convertido carga en standalone y enruta como se espera |
| VAX3 | Recarga del fichero | Cambio del `ConfigMap` bajo carga sin errores ni conexiones cortadas |
| VAX4 | OIDC contra Keycloak | Validación por JWKS con el issuer de hostname v2 y descubrimiento interno; audiencia exigida; cuota por `client_id` |
| VAX5 | Imagen, chart y PSS | Imagen oficial en `restricted`; valores del chart para standalone con `data_plane` |

---

## 14. Plan

| Fase | Contenido | Criterio de salida |
|---|---|---|
| 0 | VAX1, VAX2 y VAX5 en un entorno efímero | Cerradas |
| 1 | Pasos 1–3 de §9 en `qa` | Sus criterios |
| 2 | Paso 4 y VAX3, VAX4 | Sus criterios |
| 3 | Paso 5 | Dos semanas sin rechazos de peticiones legítimas |

Esfuerzo: 6–8 días, la mayor parte en la generación de `apisix.yaml` y sus reglas de G1.
