# OpenBao dentro de Kubernetes — despliegue, desellado, inicialización y conexión de servicios

| | |
|---|---|
| **Estado** | Propuesta · revisión 2. **Fijado:** un OpenBao independiente por entorno, lo más agnóstico posible, sin pasos manuales, solo para los secretos de las aplicaciones, y con todo dentro de la cuenta del cliente. **Por confirmar:** el modelo de desellado (§3) |
| **Alcance** | Diseño, sin desarrollo, de OpenBao como almacén de los secretos de las aplicaciones dentro de un cluster de Kubernetes en cualquier cloud: qué guarda, cómo se despliega, cómo se desella, se inicializa y se recupera solo, y cómo se conectan los servicios |
| **Especificación de referencia** | `archetype-model.md` (AM §n), `external-secrets-qa` (el contrato `secrets` y ESO), `keycloak-qa`, `cert-manager-qa`, `gatekeeper-qa`, `infra-repo-qa`, `source-hydration` |
| **Diagramas** | `diagrams/*.mmd` (fuente Mermaid) y `diagrams/*.svg` (renderizados). `diagrams/01-presentation-blocks.svg` (1920×1080, para presentaciones) se genera con su `.py`, no con Mermaid |
| **Identificadores locales** | Decisiones `DOB1…`, riesgos candidatos `ROB1…`, verificaciones `VOB1…`. Los riesgos se adoptan en `risk-register.md` cuando un entorno enlace OpenBao |
| **Versiones** | OpenBao 2.7.4 (17 de diciembre de 2026), chart oficial `openbao/openbao` 0.30.x **(fijar la patch al implementar)** |

![OpenBao en Kubernetes, en bloques](diagrams/01-presentation-blocks.svg)

Fuente: [`diagrams/01-presentation-blocks.py`](diagrams/01-presentation-blocks.py) — vista de presentación; el detalle está en §1–§6.

---

## 0. Resumen

| Pregunta | Respuesta | Detalle |
|---|---|---|
| **Qué guarda** | Los secretos **de las aplicaciones** (el admin de Keycloak, sus claves de firma, los client secrets). Los **de infraestructura** siguen en el gestor de secretos de la cloud | §1 |
| **Dónde corre** | Un OpenBao **por entorno**, independiente de los demás: 3 réplicas con Raft en el cluster del entorno, chart oficial, imagen oficial sin modificar | §2 |
| **Cómo se desella** | Con una **clave estática por entorno**, que es un secreto de infraestructura: la genera la pipeline en el primer despliegue y la guarda en el gestor de secretos **de la misma cuenta del cliente**. El KMS con clave importada queda como variante | §3 |
| **Cómo se inicializa** | Solo: autoinicialización declarativa en el primer arranque. Nadie ve el token root | §4 |
| **Cómo se recupera** | Solo: se redespliega, encuentra el último snapshot y lo restaura con la misma clave | §4.3 |
| **Cómo se conectan los servicios** | **External Secrets Operator** por defecto, **OpenBao Agent** para credenciales dinámicas, **API directa** para cifrado | §5 |

**Lo que hay que conservar es la clave, no el KMS.** Un snapshot de OpenBao sin su clave de desellado no se puede leer nunca más. Una clave generada dentro de un KMS no se puede exportar, así que no hay copia posible; una clave propia guardada en un gestor de secretos sí se puede leer y llevar a otro sitio. Probado (§9): el snapshot restaurado en un cluster nuevo con la misma clave devuelve los secretos; con otra clave, el cluster queda sellado para siempre.

---

## 1. Qué secreto va a cada sitio

### 1.1 La regla

> **Infraestructura** — lo crea la pipeline o un recurso de la cloud, o hace falta **antes** de que OpenBao esté en marcha. Va al gestor de secretos de la cloud.
> **Aplicación** — nace y muere con la aplicación, y se iría con ella a otra cloud. Va a OpenBao.

En caso de duda decide el arranque: **nada de lo que OpenBao necesita puede estar en OpenBao.**

| Secreto | Dónde | Por qué |
|---|---|---|
| Clave de desellado de OpenBao | Gestor de la cloud | OpenBao la necesita para arrancar |
| Contraseña de la base de datos gestionada | Gestor de la cloud | La crea la pipeline junto con la instancia |
| Credenciales de los receptores de alertas | Gestor de la cloud | Avisan, entre otras cosas, de que OpenBao ha caído |
| Credenciales de registros, DNS y otros servicios de la cloud | Gestor de la cloud | Son de infraestructura; donde se pueda, identidad de workload y ningún secreto |
| **Admin de arranque de Keycloak** | **OpenBao** | Es de Keycloak |
| Credencial del reconciliador y claves de firma del realm | **OpenBao** | Son de Keycloak |
| Client secrets OIDC de los consumidores | **OpenBao** | Los comparten dos aplicaciones |
| Admin y clave de cifrado de SonarQube, admin de Grafana, contraseñas SCRAM de Kafka | **OpenBao** | Son de cada aplicación |
| Certificados TLS internos | Ninguno: `cert-manager` | Ya tienen dueño |

### 1.2 Ejemplo completo: el admin de Keycloak

| Paso | Quién | Qué pasa |
|---|---|---|
| 1 | Manifiesto de Keycloak | Declara que necesita `kv/keycloak/admin`, **generado** |
| 2 | `Job` de configuración de OpenBao | Si no existe, OpenBao genera la contraseña y el `Job` la guarda. Si existe, no la toca |
| 3 | ESO, con el `ServiceAccount` de Keycloak | La lee y crea el `Secret` `keycloak-admin` en el namespace `keycloak` |
| 4 | Keycloak | Crea su admin de arranque con ese `Secret`, la primera vez que arranca con la base de datos vacía |

Ninguna persona ni la pipeline ven el valor. **Cambiarlo en OpenBao no lo cambia en Keycloak:** Keycloak solo lo lee en el primer arranque. La rotación la hace un `Job` que cambia la contraseña por la API de Keycloak y después guarda la nueva en OpenBao.

### 1.3 Qué se gana

El gestor de la cloud por sí solo sirve para guardar secretos estáticos. OpenBao añade que las rutas, las políticas y la auditoría de los secretos de aplicación son **iguales en todas las clouds**, y abre las credenciales dinámicas y el cifrado como servicio. El precio es operarlo: upgrades casi mensuales, snapshots y restauraciones, que aquí se automatizan (§6).

---

## 2. Despliegue

### 2.1 Dónde corre

| Opción | A favor | En contra | Veredicto |
|---|---|---|---|
| **T1 · Uno por entorno, en el cluster del entorno** | El fallo y el compromiso se quedan en un entorno; `prod` no comparte nada; autenticación local contra la API del cluster | Una instancia por entorno que operar | **Elegida** (DOB1) |
| T2 · Uno por entorno, en un cluster dedicado | Un administrador del cluster de aplicaciones no llega a OpenBao | Un cluster más por entorno; la autenticación cruza clusters | Si varios clusters de un entorno lo comparten, o si se exige separar administradores |
| T3 · Uno central para todos los entornos | Una sola instancia | Un fallo afecta a todos; `prod` comparte almacén con lo demás, contra `CLAUDE.md` | No |
| T4 · Fuera de Kubernetes, en máquinas virtuales | Independiente del cluster | Otro sistema operativo, otro despliegue y otro parcheado | No: fuera del modelo de arquetipos |

**Independientes de verdad.** Los entornos son de cliente: todo lo que OpenBao necesita está en la cuenta, proyecto o suscripción de ese entorno («la cuenta», en adelante), y nada sale de ella salvo en una mudanza decidida por el cliente. Cada entorno tiene su clave de desellado, sus snapshots y su bucket. Ningún OpenBao desella a otro, así que el seal `transit` queda fuera: ataría todos los entornos al que hiciera de raíz.

**Límite de T1.** Quien administra el cluster puede leer la memoria de los pods de OpenBao y suplantar cualquier `ServiceAccount`. OpenBao no protege frente al administrador del cluster; si ese es el requisito, la opción es T2.

### 2.2 Con qué se instala

| Opción | A favor | En contra | Veredicto |
|---|---|---|---|
| **Chart oficial de Helm** | Mantenido por el proyecto; se renderiza en `_rendered/` y se revisa en el PR (`source-hydration`) | No opera: backups, upgrades y claves son del equipo | **Recomendada** (DOB2) |
| Operador de la comunidad (`openbao-operator`, KubeBao) | Autoinicialización, backups a S3, GCS y Azure, upgrades azul-verde | No es del proyecto OpenBao; API `v1alpha1` con cambios incompatibles entre versiones menores; sin GA | Reevaluar cuando llegue a GA |
| Manifiestos propios | Control total | Reescribe el chart | No |

El `StatefulSet` del chart usa la estrategia `OnDelete`: **`helm upgrade` no reinicia nada**. El upgrade es un procedimiento (§6.3), no un efecto del `apply`.

### 2.3 Dónde guarda los datos

OpenBao cifra todo antes de escribirlo; el almacenamiento solo ve datos cifrados. Los dos backends admiten producción y alta disponibilidad:

| Opción | A favor | En contra | Veredicto |
|---|---|---|---|
| **Raft integrado, sobre volúmenes persistentes** | No depende de nada más; igual en toda cloud; snapshot atómico propio | El equipo opera el quórum; escrituras más lentas, porque vota la mayoría | **Recomendada** (DOB3) |
| PostgreSQL gestionado (Cloud SQL, RDS, Flexible Server) | Backups y failover del proveedor. La documentación de OpenBao lo sugiere a quien empieza, por ser más fácil de operar que Raft | OpenBao depende de otra pieza y de su credencial, que no puede salir de OpenBao; en la plataforma, `secrets` es capa 3 y `database-platform` capa 4: sería una dependencia hacia arriba | Alternativa, con una instancia propia creada en la capa del arquetipo |
| PostgreSQL en el cluster (CloudNativePG) | Sin servicio de la cloud | Dos sistemas con quórum en vez de uno, y la misma dependencia hacia arriba | No |
| `file` | — | Eliminado en la 2.7 | No existe |

### 2.4 Forma del despliegue

![Topología](diagrams/02-topology.svg)

Fuente: [`diagrams/02-topology.mmd`](diagrams/02-topology.mmd)

| Aspecto | Diseño |
|---|---|
| Réplicas | 3, con `topologySpreadConstraints` por zona y anti-afinidad por nodo. Toleran la pérdida de una; 5 toleran dos, a cambio de más escrituras |
| Interrupciones | `PodDisruptionBudget` con `maxUnavailable: 1`: el drenaje de un nodo nunca rompe el quórum |
| Nodos | Pool `system`, namespace `openbao` solo de la plataforma, PSS `restricted` |
| Volúmenes | Datos en disco SSD, 10 GiB por réplica (supuesto, medir), y uno aparte para auditoría: llenarlo no llena el de datos |
| Imagen | La oficial, por digest, copiada al registro de la plataforma. El seal estático va dentro del binario: ningún plugin que añadir |
| TLS | De extremo a extremo hasta el pod, con certificado de la CA interna (`cert-manager`) y `tls_auto_reload`, que recarga el certificado renovado sin reiniciar |
| Unión de réplicas | `retry_join` con las tres direcciones escritas. El descubrimiento con `auto_join` queda obsoleto en la 2.8 |
| Memoria | OpenBao 2.7 ya no admite `disable_mlock`; los nodos van sin swap **(verificar, VOB7)** |
| Exposición | Solo dentro del cluster. Ni la API ni la consola se publican; una persona entra por `port-forward` |
| Red | `NetworkPolicy` default-deny. Entrada: 8200 desde ESO y los namespaces con acceso declarado; 8201 solo entre réplicas. Salida: 8201 entre réplicas, la API de Kubernetes, DNS y los sistemas para los que genere credenciales |

---

## 3. Desellado automático

**Desellar** ocurre en cada arranque de cada pod: OpenBao descifra su clave raíz. Kubernetes reinicia pods por rutina, así que tiene que ser automático.

### 3.1 Las opciones

| Opción | Igual en toda cloud | Se puede copiar la clave | Sin pasos manuales | Veredicto |
|---|---|---|---|---|
| Shamir | Sí | Sí | **No**: tres personas en cada reinicio | No |
| KMS, clave generada por el KMS | No | **No**: no sale del KMS | Sí | No: sin copia no hay recuperación fuera de esa clave |
| **Clave estática propia**, en el gestor de la cloud | **Sí** | **Sí** | **Sí** | **Recomendada** (DOB4) |
| KMS, clave importada | No: un procedimiento por cloud | Sí, pero solo sirve en el mismo sitio (§3.3) | Sí | Variante (DOB5) |
| `transit` | Sí | Sí | Sí | No: acopla los entornos (§2.1) |

### 3.2 La clave estática

![La clave de desellado, de la pipeline al pod](diagrams/05-unseal-key.svg)

Fuente: [`diagrams/05-unseal-key.mmd`](diagrams/05-unseal-key.mmd)

| Aspecto | Diseño |
|---|---|
| Qué es | 32 bytes aleatorios, una por entorno, con un identificador (`k1`, `k2`…) |
| Quién la genera | La pipeline de despliegue, en la **primera ejecución** del entorno y con una identidad de la cuenta del cliente. Solo la crea si no existe |
| Cómo | Un valor `ephemeral` de OpenTofu, escrito en el gestor con un atributo write-only: no queda en el estado, ni en el log, ni en un artefacto. Existe unos segundos en la memoria del runner **(VOB3)** |
| Dónde se guarda | En el gestor de secretos de la misma cuenta. No hay copia en otra: la clave es del cliente y no sale de su cuenta |
| Cómo llega al pod | ESO la lee del gestor de la cloud y crea un `Secret` en el namespace `openbao`, montado como fichero. Es la interfaz que ya existe, igual en las tres clouds |
| Al reiniciar | El `Secret` ya está en el cluster: **un reinicio no depende de ningún servicio de la cloud**. El `ExternalSecret` fija la versión de la clave y usa `deletionPolicy: Retain`: un borrado en el gestor no se lleva el `Secret` |
| Quién puede leerla | El `ServiceAccount` de ESO de OpenBao, solo ese secreto, y la identidad del ensayo de recuperación (§4.6) |
| Protección contra el borrado | `prevent_destroy`; ninguna identidad de despliegue puede borrar el secreto; borrado diferido del propio gestor (ventana de recuperación en AWS, destrucción diferida de versiones en GCP, soft-delete con purge protection en Azure); y alerta en cualquier lectura no prevista. Una versión no se retira mientras haya snapshots cifrados con ella |

**El fallo que hay que impedir es regenerarla.** Si un `apply` escribiera una clave nueva sobre la anterior, los pods en marcha seguirían y el primero que reiniciara no se desellaría. Por eso cada clave es un secreto con su propio nombre (`…-k1`, `…-k2`): rotar crea uno nuevo y nunca sobrescribe. La versión del atributo write-only es fija, y un plan que la cambie falla en G3 (ROB1).

**Si se pierde la cuenta, se pierde la clave**, y con ella los secretos de OpenBao. Los snapshots están en la misma cuenta, así que tampoco quedaría nada que descifrar, y con la cuenta se pierden también el cluster y las bases de datos: habría que crear el entorno desde cero, con secretos nuevos. Si un cliente necesita sobrevivir a eso, la copia de la clave **y** la de los snapshots van a otra cuenta **suya**; copiar solo una no sirve (DOB15).

**Lo que se acepta.** La clave está en un `Secret` del cluster: quien pueda leer los `Secret` del namespace `openbao` **y** además un snapshot o un volumen, lo descifra todo. Se reduce con el namespace cerrado a la plataforma, el cifrado de etcd con KMS y los snapshots accesibles solo con otra identidad. Un administrador del cluster ya podía leerlo todo de la memoria de OpenBao, con cualquier seal. La documentación de OpenBao prefiere un KMS cuando lo hay y reserva la clave estática para cuando ya existe un gestor de secretos en el que confiar: aquí existe, y el requisito de portabilidad pesa más.

**Rotación.** La clave en uso es un dato del binding (`unseal_key: k2`). Un workflow programado abre el cambio y lo fusiona cuando pasan los gates; si las normas del cliente exigen una revisión, esa aprobación es el único paso humano. El despliegue hace el resto:

1. Crea `k2` en el gestor si no existe.
2. Reinicia los pods, uno a uno, con `k2` como actual y `k1` como anterior.
3. El `Job` de configuración, dentro del cluster, llama a **`sys/rotate/root`** y toma un snapshot.
4. `k1` sigue como anterior hasta que caduca el último snapshot que la necesita; después se retira.

El paso 3 no es opcional: sin él, retirar `k1` deja los pods sellados. Con `k1` como anterior, un snapshot antiguo se restaura en un cluster que ya usa `k2`. Las dos cosas están probadas (§9).

### 3.3 La variante: KMS con clave importada

La pipeline genera la clave, guarda el original en el gestor de secretos de la cuenta y lo importa en el KMS. Se puede automatizar en las tres clouds, pero con tres procedimientos distintos:

| | AWS | GCP | Azure |
|---|---|---|---|
| Crear la clave vacía | `aws kms create-key --origin EXTERNAL` | `gcloud kms keys create --import-only --skip-initial-version-creation` | No hace falta |
| Preparar la importación | `get-parameters-for-import`: clave pública y token, válidos 24 h | `import-jobs create`: válido 3 días | Clave de intercambio, solo para HSM |
| Importar | Cifrar el original con la clave pública e `import-key-material` | `keys versions import`: el comando cifra por su cuenta | `az keyvault key import`, fichero PEM o BYOK |
| Tipo de clave | Simétrica, 256 bits | Simétrica, 256 bits | **RSA** |
| Seal de OpenBao | Plugin `awskms` | Plugin `gcpckms` | Plugin `azurekeyvault` |

**Qué se recupera mientras el gestor conserve el original:**

| Se pierde… | Clave estática | AWS | GCP | Azure |
|---|---|---|---|---|
| El cluster | Sí | Sí | Sí | Sí |
| El material de la clave | Sí | Sí: se reimporta el mismo en la misma clave | Sí: en la misma versión, si es apta para reimportar | Con la protección contra borrado o el backup del vault |
| La clave KMS entera | **No usa KMS** | **No**: el texto cifrado queda ligado a esa clave, aunque otra tenga el mismo material | Sin garantía documentada **(VOB8)** | **No con una importación nueva**: el plugin pide la versión exacta con la que cifró, y la nueva tiene otra. El backup del vault solo se restaura en la misma suscripción y geografía |
| Nada: el entorno se **muda** a otra cuenta o cloud | **Sí**: se llevan la clave y el snapshot | No sin migrar el seal | No sin migrar el seal | No sin migrar el seal |
| La cuenta | No | No | No | No |

**Lectura.** Sin pasos manuales, el original de la clave importada también está en un gestor de secretos y también pasa por el runner. Desaparece así su principal ventaja, que nadie tenga la clave fuera del HSM, y quedan sus costes: tres procedimientos, un plugin por cloud desde la 2.7 y una recuperación limitada al mismo sitio. Lo que conserva: la clave no está en el cluster, cada uso queda en la auditoría del KMS y se puede cortar el acceso desde fuera.

**Cuándo elegirla:** si una norma exige que la clave se **use** solo dentro de un KMS o un HSM. Cambia el bloque `seal` y la imagen, que pasa a llevar el plugin; el resto del diseño es igual. Pasar de una a otra es una migración de seal, con parada y con los dos disponibles.

---

## 4. Arranque y recuperación sin pasos manuales

**Inicializar** ocurre una vez en la vida del cluster: crea la clave raíz. El disparador de todo es un merge en `main` o un workflow programado; a partir de ahí no interviene nadie.

### 4.1 Quién inicializa

| Opción | Qué pasa con el token root | Veredicto |
|---|---|---|
| A mano, `bao operator init` | Aparece en el terminal de una persona | No: manual |
| Un `Job` que inicializa y guarda el resultado en un `Secret` | **Queda en etcd**, legible por quien lea ese `Secret`. Es el patrón más copiado y el peor | No |
| **Autoinicialización declarativa** (bloque `initialize`) | Se usa dentro del servidor y se revoca; nadie lo ve | **Recomendada** (DOB6) |

El bloque se ejecuta **una sola vez** y hace lo mínimo: dejar entrar al `Job` que configura el resto.

```hcl
# Ilustrativo — solo llega al pod 0, y solo si el entorno no está inicializado
initialize "bootstrap" {
  request "enable-kubernetes" {
    operation = "update"
    path      = "sys/auth/kubernetes"
    data      = { type = "kubernetes" }
  }
  # … configuración del método, política config-admin y rol openbao-config
}
```

### 4.2 El primer arranque

![Primer arranque](diagrams/03-initialization.svg)

Fuente: [`diagrams/03-initialization.mmd`](diagrams/03-initialization.mmd)

| Paso | Quién | Resultado |
|---|---|---|
| 1 | Pipeline | Si el entorno no tiene clave de desellado, la genera y la guarda en el gestor de la cuenta (§3.2) |
| 2 | Pipeline | Despliega el chart. Los pods esperan a que ESO cree el `Secret` de la clave |
| 3 | Pod 0 | Su init container no encuentra la marca de inicializado y añade el bloque `initialize`: OpenBao crea la clave raíz, se configura lo mínimo y revoca el token root |
| 4 | Pods 1 y 2 | Arrancan **sin** el bloque, se unen por `retry_join` y se desellan con la misma clave |
| 5 | `Job` de configuración | Entra con su `ServiceAccount`. Si hay un snapshot del entorno, lo restaura (§4.3) |
| 6 | `Job` de configuración | Aplica motores, políticas y roles desde Git, y genera los secretos declarados que falten |
| 7 | `Job` de configuración | Espera a que las tres réplicas voten y escribe la **marca**, un `ConfigMap` |

**Por qué solo en el pod 0.** Con el bloque en las tres réplicas, cada una crea su propio cluster: **5 de 5 veces** en la prueba. Solo en el pod 0, un único cluster **10 de 10** (§9). Las réplicas de un `StatefulSet` comparten plantilla y el chart no lo resuelve hoy, así que decide un init container por el nombre del pod.

**Por qué la marca.** Si el pod 0 perdiera su volumen más adelante y volviera a ver el bloque, inicializaría un segundo cluster en vez de unirse al que existe (probado). Con la marca no lo ve, y se une solo.

**Por qué esperar a los votos.** Las réplicas nuevas entran sin voto y tardan unos 14 s en obtenerlo. Hasta entonces, perder el pod 0 deja el cluster sin quórum.

### 4.3 La recuperación es el mismo camino

![Recuperación](diagrams/06-recovery.svg)

Fuente: [`diagrams/06-recovery.mmd`](diagrams/06-recovery.mmd)

Un cluster nuevo no tiene marca, así que arranca como la primera vez. La única diferencia es que el `Job` encuentra un snapshot y lo restaura.

| Se pierde… | Qué ocurre | Pérdida |
|---|---|---|
| Un pod o un nodo | Reinicia y se desella solo | Ninguna |
| Un volumen | El pod se une vacío y Raft le copia los datos | Ninguna |
| El cluster entero | Redespliegue: autoinicialización y restauración | Hasta 1 h de cambios |
| La clave, por un borrado | Se restaura dentro de la ventana de borrado diferido del gestor. OpenBao sigue en marcha mientras no reinicie sin su `Secret`. **Pasada la ventana no hay vuelta atrás** | Ninguna dentro de la ventana |
| La cuenta | **No se recupera**: clave y snapshots estaban en ella (§3.2) | Todo |
| La autenticación, por una configuración errónea | `openbao-restore` recrea OpenBao desde un snapshot anterior al error. Decidir volver atrás y a qué momento es de una persona; la ejecución, no | Lo cambiado desde entonces |

Tres protecciones, porque restaurar solo también puede salir mal:

- El `CronJob` de snapshots **no se ejecuta sin la marca**: un cluster vacío nunca publica un snapshot que tape al bueno.
- El `Job` restaura sin `-force`. OpenBao rechaza entonces un snapshot cifrado con otra clave, y el despliegue falla en vez de quedar sellado.
- Si hay snapshots pero ninguno se puede restaurar, el `Job` falla y avisa. Nunca sigue con un OpenBao vacío, que generaría contraseñas nuevas para aplicaciones que ya tienen otras.

### 4.4 Sin recovery keys

La autoinicialización no genera recovery keys y aquí no se crean. Su custodia es manual por definición, no desellan, y desde la 2.7 generar un token root con ellas exige además un token válido, así que tampoco sirven si la autenticación está rota. Ese caso lo cubre la restauración (§4.3). Si una auditoría las exige, se pueden generar más tarde sin parar nada (DOB8).

### 4.5 La configuración posterior

| Opción | En contra | Veredicto |
|---|---|---|
| **`Job` en el cluster** que aplica desde Git, con su `ServiceAccount` | Un reconciliador que mantener | **Recomendada** (DOB7): mismo patrón que `keycloak-config`, sin exponer OpenBao al pipeline |
| Proveedor de OpenTofu | Necesita llegar a OpenBao **en el plan**, y OpenBao no existe todavía en el primero: rompe la preview, como `kubernetes_manifest` (`CLAUDE.md`) | No |

**La identidad de ese `Job` equivale a root.** Quien escribe políticas puede concederse cualquiera. Se acota con token de minutos, un namespace donde solo despliega la plataforma y una alerta por cada uso fuera de un despliegue.

### 4.6 Qué hace cada workflow

| Workflow | Disparador | Identidad | Toca la clave |
|---|---|---|---|
| `deploy` | Merge en `main` | `tf-apply-<env>` | La crea la primera vez; después no puede leerla |
| `openbao-restore-drill` | Programado, semanal | Identidad de recuperación, solo lectura de la clave y del bucket | La lee del gestor |
| `openbao-rotate-unseal` | Programado, anual | Solo abre y fusiona el cambio en Git; lo aplica `deploy` | No |
| `openbao-restore` | A petición, con el snapshot elegido | `tf-apply-<env>` | No |
| `openbao-upgrade` | Merge de una versión nueva | `tf-apply-<env>` | No |

El ensayo semanal levanta un OpenBao efímero, en la misma cuenta, restaura el último snapshot con la clave **leída del gestor**, no con la que ya está en el cluster, y comprueba que lee un secreto de prueba. Así se demuestra cada semana que la clave guardada y los datos sirven juntos.

---

## 5. Conexión de los servicios

### 5.1 Con qué identidad

| Método | Cómo | Veredicto |
|---|---|---|
| **`kubernetes`** | El cliente presenta el token de su `ServiceAccount` y OpenBao lo valida contra la API con `TokenReview`. Borrar el pod o la cuenta invalida el token | **Recomendado dentro del cluster** (DOB9). El `ServiceAccount` de OpenBao necesita `system:auth-delegator` |
| `jwt` | OpenBao verifica la firma con las claves públicas del emisor | Para lo externo: CI, otro cluster. No detecta una revocación: TTL cortos |
| Identidad de la cloud | IAM de cada proveedor | No: una configuración por cloud |
| AppRole | Un identificador y un secreto | No: el secreto que da acceso a los secretos hay que guardarlo en algún sitio |

Las reglas son las mismas para todos los consumidores:

| Regla | Por qué |
|---|---|
| Un rol por consumidor, con `ServiceAccount` y namespace **exactos**, sin comodines | Es el equivalente del `sub` exacto en OIDC (R12) |
| Token con audiencia `openbao` | Un token robado a otro servicio no sirve aquí, ni al revés |
| Política de lectura solo sobre `kv/data/<arquetipo>/*` | El aislamiento entre consumidores está en OpenBao, no en quien sincroniza |
| TTL de 1 h o menos | Limita lo que vale un token filtrado |
| Las personas entran por OIDC contra el IdP corporativo, **no contra Keycloak** | Keycloak necesita secretos de OpenBao para arrancar: sería un ciclo |

### 5.2 Las opciones

![Conexión de servicios](diagrams/04-service-connection.svg)

Fuente: [`diagrams/04-service-connection.mmd`](diagrams/04-service-connection.mmd)

| Criterio | **A · ESO** | **B · Agent declarado** | C · Agent Injector | D · Driver CSI | **E · API directa** |
|---|---|---|---|---|---|
| Qué recibe la aplicación | `Secret` de Kubernetes | Fichero en memoria | Fichero en memoria | Fichero montado | Lo que pida |
| Cambios en la aplicación | Ninguno | Leer un fichero | Leer un fichero | Leer un fichero | Cliente de OpenBao |
| Sirve para charts de terceros | **Sí** | Si admiten un sidecar | Sí | Si admiten un volumen | No |
| El valor queda en etcd | **Sí** | No | No | No, salvo que se sincronice | No |
| Renueva credenciales dinámicas | Limitado | **Sí** | Sí | No | Sí, si se programa |
| Lo que se añade | Un operador, que ya existe | Un contenedor por pod | Un webhook mutante y un contenedor por pod | Un DaemonSet con `hostPath` | Nada |
| Si OpenBao cae | Los `Secret` siguen; no hay refresco | Lo ya entregado vale hasta su TTL; un pod nuevo no arranca | Igual que B | Un pod nuevo no arranca | Falla la llamada |
| Lo revisado en el PR es lo que corre | Sí | **Sí** | **No**: el webhook cambia el pod en la admisión | Sí | Sí |
| Veredicto | **Por defecto** | **Credenciales dinámicas** | No (DOB10) | Si el valor no puede estar en etcd y no rota | **`transit`** |

El OpenBao Secrets Operator (BSO) aparece en guías de terceros, pero su repositorio está archivado: descartado.

**Por qué no el Injector.** Hace lo mismo que B, pero con un webhook mutante: el contenedor añadido no aparece en `_rendered/`, y la plataforma ya decidió no mutar en la admisión (`CLAUDE.md`). B declara el mismo agente en el chart del consumidor, a la vista de quien revisa.

**ESO y OpenBao.** ESO 3.0 tiene dos caminos: el proveedor `vault`, estable, que funciona por compatibilidad de API, y uno propio de OpenBao, en alfa. Un consumidor puede tener dos `SecretStore` en su namespace, uno por almacén, y en los dos ESO actúa con el `ServiceAccount` del consumidor. Se usa `vault` hasta que el propio sea estable (DOB11, VOB4).

### 5.3 Qué opción para cada servicio

| El servicio… | Opción | Motor |
|---|---|---|
| Es un chart de terceros o lee variables de entorno | A | `kv` |
| Es propio y usa PostgreSQL con credenciales de vida corta | B | `database` |
| Es de terceros y usa PostgreSQL | A, con **rol estático**: el mismo usuario, con la contraseña rotada por OpenBao | `database` |
| Cifra datos sin tener la clave | E | `transit` |
| Necesita un secreto de infraestructura (§1.1) | Ninguna: ESO contra el gestor de la cloud, como hoy | — |
| Necesita un certificado TLS interno | Ninguna: sigue siendo `cert-manager` con la CA interna | — |
| Corre fuera del cluster (CI, máquina virtual) | E, con `jwt` y un balanceador **interno** | `kv` |

**Credenciales dinámicas: lo que hay que cambiar en la aplicación.** El usuario caduca, así que el pool de conexiones debe releer el fichero y reconectar sin reiniciar. Y lo que cree un usuario temporal le pertenece: las migraciones usan un rol propietario fijo, no el usuario dinámico. Sin esas dos cosas, el rol estático es la opción correcta.

---

## 6. Operación

### 6.1 Dependencias y ciclos

| OpenBao necesita | De dónde sale | Ciclo |
|---|---|---|
| La clave de desellado | Gestor de la cloud, por ESO | No: ESO no depende de OpenBao |
| Certificado TLS | `cert-manager` y la CA interna | No, mientras la CA no se mueva al motor `pki` de OpenBao |
| Imagen | Registro de la plataforma, con la identidad del nodo | No |
| Monitorización | La declara el arquetipo de monitorización (`external-secrets-qa` §9.1) | No: sus receptores están en el gestor de la cloud (§1.1) |

### 6.2 Snapshots

| Aspecto | Diseño |
|---|---|
| Qué | Snapshot de Raft cada hora: se pierde 1 h de cambios como máximo |
| Cómo | `CronJob` con un rol que solo lee `sys/storage/raft/snapshot`, y `rclone`, que habla con los tres almacenes de objetos con identidad de workload **(VOB5)**. El agente del chart solo documenta S3 con claves estáticas (DOB12) |
| Dónde | Un bucket por entorno, en la misma cuenta, con versionado y retención bloqueada |
| Quién lo lee | Una identidad distinta de la que lee la clave. La excepción es la del ensayo, que necesita las dos y solo existe durante el workflow |
| Retención | Ningún snapshot vive más que la versión de la clave que lo cifra |

### 6.3 Upgrades

El workflow toma un snapshot, aplica el chart (que no reinicia nada), borra las réplicas en espera de una en una esperando a que cada una se deselle y se una, y borra la activa la última. Si una no vuelve, se detiene con el quórum intacto. No hay vuelta atrás garantizada: volver a la versión anterior es restaurar el snapshot. OpenBao publica parches de seguridad casi cada mes.

### 6.4 Auditoría y alertas

**Si ningún dispositivo de auditoría puede escribir, OpenBao deja de responder.** Es deliberado. Se declaran dos en la configuración: salida estándar, que recoge el agente de logs, y un fichero en su propio volumen.

| Alerta | Umbral |
|---|---|
| Pod sellado | > 2 min |
| Sin nodo activo, o quórum sin margen (2 de 3) | > 1 min / > 10 min |
| Réplicas con distinto identificador de cluster | Cualquiera |
| Volumen de auditoría o de datos | > 80 % |
| Último snapshot correcto, o último ensayo correcto | > 2 h / > 8 días |
| Lectura de la clave de desellado por una identidad no prevista | Cualquiera, desde los logs de la cloud |
| Uso de la identidad del `Job` fuera de un despliegue | Cualquiera |

---

## 7. Lo que cambia por cloud

| Pieza | GKE | EKS | AKS |
|---|---|---|---|
| Almacén que lee ESO para la clave | Secret Manager | Secrets Manager | Key Vault |
| Identidad del pod (ESO y snapshots) | Workload Identity Federation | Pod Identity o IRSA | Workload Identity |
| Disco | `pd-ssd` / `hyperdisk-balanced` | `gp3` | Premium SSD |
| Destino de snapshots | Cloud Storage | S3 | Blob Storage |

Las cuatro filas son infraestructura que cada cloud ya tenía resuelta. **OpenBao no cambia en nada**: misma imagen, misma configuración, mismo seal. Con la variante de KMS se añaden el plugin, el bloque `seal` y el procedimiento de importación (§3.3).

Los `ServiceAccount` con permisos en la cloud llevan el prefijo del entorno (`<env>-eso-openbao`, `<env>-openbao-snapshot`), porque en GKE el pool es uno por proyecto (R54).

---

## 8. Encaje en el modelo de arquetipos

| Aspecto | Propuesta |
|---|---|
| Capability | **`app-secrets`** 1.0.0 (nueva), junto a `secrets`, que no cambia. Son dos, porque un entorno usa las dos a la vez y cada capability tiene un solo proveedor |
| Arquetipo | `app-secrets-openbao`, capa 3. Requiere `secrets` (la clave), `certs` y `policy` |
| Salidas | `address`, `auth_mount`, `kv_mount`, `ca_ref` |
| Consumidores | Quien tenga secretos de aplicación requiere `app-secrets` y los declara en su manifiesto, generados o no |
| Gatekeeper | La regla de forma del `SecretStore` admite dos: el del gestor de la cloud y el de OpenBao del propio entorno |
| D1 de `sonarqube-qa` (ESO y Secret Manager, sin OpenBao en `qa`) | Se mantiene para los secretos de infraestructura. Para los de aplicación, la sustituye esta propuesta cuando `qa` enlace `app-secrets` |

Cambios en otros documentos, pendientes de VOB1 y VOB2:

| Documento | Cambio |
|---|---|
| `registry/capabilities.yaml` y los esquemas | Capability `app-secrets` |
| `keycloak-qa` §5.4, §6.5 y §7 | `-admin`, `-config-cli`, `-realm-signing` y los client secrets OIDC pasan a OpenBao; el reconciliador los lee de allí con su `ServiceAccount`. `-db` se queda en Secret Manager |
| `sonarqube-qa`, `kafka-qa`, `monitoring-qa` | Sus secretos de aplicación, según §1.1 |
| `external-secrets-qa` §11.2 | El segundo `SecretStore` admitido |

---

## 9. Lo que ya se ha probado

Con el binario oficial de OpenBao 2.7.4, tres procesos con Raft en una máquina, seal estático, sin Kubernetes ni TLS y con `userpass` en lugar del método `kubernetes`. Prueba el comportamiento de OpenBao, no el del chart.

| Prueba | Resultado |
|---|---|
| Bloque `initialize` solo en el nodo 0, tres nodos a la vez | **10 de 10**: un cluster, tres nodos, ≈ 5 s |
| Bloque `initialize` en los tres nodos | **5 de 5 mal**: tres clusters distintos, todos «sanos» y desellados |
| Reinicio de uno en uno y de los tres a la vez | Se desellan solos; con los tres, líder en 3,5 s |
| El nodo 0 pierde el volumen, sin bloque | Se une al cluster y recupera los datos |
| El nodo 0 pierde el volumen, con bloque | **Crea un segundo cluster** |
| Restaurar un snapshot en un cluster nuevo con la **misma** clave | El secreto se lee, y los nodos se desellan tras reiniciar |
| Restaurar con **otra** clave | Rechazado. Con `-force` se acepta y el cluster queda **sellado sin remedio** |
| Rotar la clave y retirar la anterior sin `sys/rotate/root` | **Los tres nodos quedan sellados** |
| Rotar la clave con `sys/rotate/root` antes de retirarla | Correcto |
| Restaurar un snapshot cifrado con `k1` en un cluster con `k2` actual y `k1` anterior | El secreto se lee; tras `sys/rotate/root`, `k1` se retira sin problema |
| Tiempo hasta que las tres réplicas votan | ≈ 14 s |
| Generar un token root con recovery keys | Funciona, pero pide además un token válido: sin él, `403` |

---

## 10. Decisiones

| # | Decisión | Estado | Elección o recomendación | Alternativa |
|---|---|---|---|---|
| DOB1 | Topología | **Cerrada** | Uno por entorno, independientes, en su cluster | — |
| DOB2 | Instalación | Propuesta | Chart oficial | Operador, cuando sea GA |
| DOB3 | Almacenamiento | Propuesta | Raft integrado, 3 réplicas | PostgreSQL gestionado propio |
| DOB4 | Desellado | **Por confirmar** | Clave estática por entorno, generada por la pipeline y guardada en el gestor de la misma cuenta | DOB5 |
| DOB5 | Variante de desellado | **Por confirmar** | KMS con clave importada, si una norma exige que la clave se use solo en un KMS o HSM | — |
| DOB6 | Inicialización | Propuesta | Declarativa, solo en el pod 0 y solo sin la marca | — |
| DOB7 | Configuración | Propuesta | `Job` en el cluster, desde Git | — |
| DOB8 | Recovery keys | Propuesta | No se generan; la restauración cubre su caso | Generarlas si una auditoría las exige |
| DOB9 | Autenticación | Propuesta | `kubernetes` dentro, `jwt` fuera | `jwt` para todo |
| DOB10 | Entrega a los servicios | Propuesta | ESO por defecto; Agent declarado para dinámicas; API para `transit` | Driver CSI |
| DOB11 | Proveedor de ESO | Propuesta | `vault` (estable) | El propio de OpenBao, cuando salga de alfa |
| DOB12 | Snapshots | Propuesta | `CronJob` propio con `rclone` e identidad de workload | Agente del chart, solo S3 |
| DOB13 | Reparto de secretos | **Cerrada** | Aplicación en OpenBao, infraestructura en el gestor de la cloud (§1.1) | — |
| DOB14 | Intervención manual | **Cerrada** | Ninguna: generación de la clave, arranque, rotación y recuperación por pipeline | — |
| DOB15 | Dónde está la clave | **Cerrada** | En la cuenta del cliente donde corre el entorno; perder la cuenta es perder la clave | Otra cuenta del mismo cliente, con los snapshots, si ese cliente lo pide |

---

## 11. Riesgos candidatos

| # | Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|---|
| ROB1 | **Clave de desellado regenerada o perdida**: OpenBao no vuelve a arrancar y los snapshots no se leen | Baja | Crítico | §3.2: se crea solo si no existe, versión fija, `prevent_destroy`, borrado diferido, ensayo semanal |
| ROB2 | **Clave y snapshot en las mismas manos**: quien tiene los dos lo lee todo | Baja | Crítico — están en la misma cuenta, así que un administrador de la cuenta puede leer los dos | Identidades distintas (§6.2), alerta de lectura. El administrador de la cuenta es el cliente |
| ROB3 | **Dos clusters donde debía haber uno**, todos con aspecto sano | Media sin la marca | Crítico — secretos escritos donde nadie los lee | DOB6, alerta por identificador de cluster |
| ROB4 | **Restauración automática indebida**: un snapshot viejo, o ninguno, sobre aplicaciones con otras contraseñas | Baja | Alto | Las tres protecciones de §4.3 |
| ROB5 | **Auditoría bloqueada**: disco lleno, OpenBao deja de responder | Media | Alto | Dos dispositivos, volumen aparte, alerta |
| ROB6 | **La identidad de configuración equivale a root** | Baja | Crítico | §4.5 |
| ROB7 | **La pipeline puede escribir la clave**: un runner comprometido durante el primer despliegue la ve | Baja | Crítico | Runner efímero, identidad ligada a `main`, y rotación si hay sospecha |
| ROB8 | **OpenBao caído impide escalar**: un pod nuevo con Agent no arranca | Media | Medio | ESO por defecto; Agent solo donde aporta |
| ROB9 | **Pérdida o cierre de la cuenta**: desaparecen la clave, los snapshots y el entorno | Muy baja | Crítico | Aceptado por defecto; DOB15 si el cliente lo pide |

---

## 12. Verificaciones

Lo que falta por probar, ya en Kubernetes:

| # | Verificación | Resultado que la cierra |
|---|---|---|
| VOB1 | Primer arranque con el chart: init container, marca, `Job` y método `kubernetes`, repetido 10 veces | Un único identificador de cluster siempre, sin intervención |
| VOB2 | Destruir el cluster y redesplegar, con la misma clave | Los secretos vuelven solos; tiempo medido |
| VOB3 | Clave `ephemeral` escrita en el gestor, en la versión fijada de OpenTofu | Sin rastro en el estado ni en el log; un segundo `apply` no la cambia, y con el estado perdido falla en vez de sobrescribirla |
| VOB4 | ESO con el proveedor `vault` contra OpenBao 2.7, con `serviceAccountRef` y audiencia `openbao` | `ExternalSecret` en `Ready`; la auditoría muestra al consumidor, no a ESO |
| VOB5 | Snapshots con `rclone` e identidad de workload en cada cloud que se use | Copia y lectura sin claves estáticas |
| VOB6 | Agent como sidecar con `database` y una aplicación real | Rotación sin errores ni reinicios |
| VOB7 | PSS `restricted` y arranque sin `mlock` con el chart, en nodos sin swap | Pods admitidos sin excepciones; ningún nodo con swap |
| VOB8 | Solo con la variante de KMS: reimportar el material en la misma clave, y en GCP en una clave nueva | El cluster se desella; si no, la tabla de §3.3 se corrige |
| VOB9 | Pérdida de una zona y drenaje de nodos con carga | Sin pérdida de quórum; tiempo de cambio de nodo activo medido |

**VOB1 y VOB2 deciden primero.**

---

## 13. Fases

| Fase | Contenido | Criterio de salida |
|---|---|---|
| 0 | Prueba en un cluster efímero | VOB1, VOB2, VOB3 y VOB7 |
| 1 | OpenBao en un entorno no productivo, sin consumidores | Ensayo semanal en verde, VOB5 y VOB9 |
| 2 | Keycloak con sus secretos en OpenBao | VOB4 |
| 3 | El resto de los secretos de aplicación, y dinámicas en una aplicación propia | VOB6 |
| 4 | `prod` | Un trimestre en no producción, con dos upgrades y una rotación de clave |

---

## 14. Fuentes

Consultadas entre el 23 y el 25 de diciembre de 2026.

| Tema | Fuente |
|---|---|
| Versiones, seals retirados del binario | [Notas de la 2.7](https://openbao.org/community/release-notes/2-7-0/), [avisos de obsolescencia](https://openbao.org/community/deprecation/) |
| Desellado | [Seal](https://openbao.org/docs/concepts/seal/), [clave estática](https://openbao.org/docs/configuration/seal/static/) y [su RFC](https://openbao.org/community/rfcs/static-auto-unseal/) |
| Clave importada | [AWS](https://docs.aws.amazon.com/kms/latest/developerguide/importing-keys-considerations.html), [GCP](https://docs.cloud.google.com/kms/docs/importing-a-key), [Azure, BYOK](https://learn.microsoft.com/azure/key-vault/keys/byok-specification) y [backup del vault](https://learn.microsoft.com/azure/key-vault/general/backup). Lo de la versión exacta en Azure sale del código del seal, `go-kms-wrapping` 2.4.0 |
| Autoinicialización | [Self-init](https://openbao.org/docs/configuration/self-init/), [incidencia 2274](https://github.com/openbao/openbao/issues/2274) |
| Almacenamiento | [Raft y PostgreSQL](https://openbao.org/docs/configuration/storage/) |
| Helm y snapshots | [Chart](https://openbao.org/docs/platform/k8s/helm/run/), [snapshots](https://openbao.org/docs/platform/k8s/helm/examples/snapshot-cronjob/) |
| Autenticación | [`kubernetes`](https://openbao.org/docs/auth/kubernetes/), [`jwt` con Kubernetes](https://openbao.org/docs/auth/jwt/oidc-providers/kubernetes/) |
| Entrega a pods | [Injector y CSI](https://openbao.org/docs/platform/k8s/injector-csi), [estabilidad de los proveedores de ESO](https://external-secrets.io/latest/introduction/stability-support/) |
| Auditoría | [Dispositivos de auditoría](https://openbao.org/docs/audit/) |
| Operador | [`openbao-operator`](https://github.com/dc-tec/openbao-operator) |
