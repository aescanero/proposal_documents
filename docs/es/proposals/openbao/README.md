# OpenBao dentro de Kubernetes — opciones de despliegue, inicialización y conexión de servicios

| | |
|---|---|
| **Estado** | Propuesta · revisión 1 · **ninguna opción elegida** |
| **Alcance** | Diseño, sin desarrollo, de OpenBao como almacén de secretos dentro de un cluster de Kubernetes en cualquier cloud: dónde y cómo se despliega, cómo se inicializa y se desella, y cómo se conectan los servicios |
| **Agnóstica de cloud** | El diseño es el mismo en GKE, EKS y AKS. Lo que cambia por cloud cabe en una tabla (§6) |
| **Especificación de referencia** | `archetype-model.md` (AM §n), `external-secrets-qa` (el contrato `secrets` y ESO), `cert-manager-qa`, `gatekeeper-qa`, `source-hydration` |
| **Diagramas** | `diagrams/*.mmd` (fuente Mermaid) y `diagrams/*.svg` (renderizados). `diagrams/01-presentation-blocks.svg` (1920×1080, para presentaciones) se genera con su `.py`, no con Mermaid |
| **Identificadores locales** | Decisiones `DOB1…`, riesgos candidatos `ROB1…`, verificaciones `VOB1…`. Los riesgos se adoptan en `risk-register.md` si se elige OpenBao |
| **Versiones** | OpenBao 2.7.4 (17 de diciembre de 2026), chart oficial `openbao/openbao` 0.30.x **(fijar la patch al implementar)** |

**No reabre D1 de E1:** `qa` sigue con ESO y Secret Manager. Esta propuesta describe la alternativa que la plataforma puede ofrecer donde el gestor de la cloud no baste (§1).

![OpenBao en Kubernetes, en bloques](diagrams/01-presentation-blocks.svg)

Fuente: [`diagrams/01-presentation-blocks.py`](diagrams/01-presentation-blocks.py) — vista de presentación; el detalle está en §2–§5.

---

## 0. Resumen

| Pregunta | Recomendación | Alternativa que se mantiene | Detalle |
|---|---|---|---|
| **Cómo se despliega** | Un OpenBao **por entorno**, dentro de su cluster: 3 réplicas con almacenamiento integrado (Raft), una por zona, con el **chart oficial de Helm** | PostgreSQL gestionado como almacenamiento, si ya se opera y se acepta la dependencia | §2 |
| **Cómo se inicializa** | **Auto-unseal con el KMS de la cloud** por identidad de workload, y **autoinicialización declarativa**: el token root nunca sale del servidor. Las recovery keys se generan después, en una ceremonia | Seal `transit` donde no hay KMS | §3 |
| **Cómo se conectan los servicios** | **External Secrets Operator** por defecto. **OpenBao Agent** como sidecar declarado en el chart cuando hacen falta credenciales dinámicas. **API directa** para cifrado (`transit`) | Driver CSI, si no se admite que el valor quede en un `Secret` | §4 |
| **Con qué identidad** | El `ServiceAccount` del pod, por el método de autenticación `kubernetes`. Un rol por consumidor, atado a su namespace y a su `ServiceAccount` | Método `jwt` para lo que está fuera del cluster | §4.1 |

Tres hechos condicionan el diseño y son fáciles de pasar por alto:

1. **Desde la 2.7, los seals de KMS son plugins externos.** `gcpckms`, `awskms` y `azurekeyvault` ya no están en el binario. Sin el plugin, OpenBao no arranca; si se descarga al arrancar, cada reinicio depende de un registro de internet (§3.2).
2. **Perder la clave de KMS es perder todos los secretos, también los de los backups.** Las recovery keys no desellan (§3.4).
3. **La autoinicialización con varias réplicas de Raft tiene una incidencia abierta:** los pods pueden acabar en clusters distintos. El bloque `initialize` va solo en el primer pod y se retira después (§3.3).

---

## 1. Cuándo compensa OpenBao

La regla de la plataforma es **gestionado primero** (`CLAUDE.md`). OpenBao cambia un servicio que opera la cloud por uno que opera el equipo: solo compensa por algo que el gestor de la cloud no da.

| Necesidad | Gestor de la cloud | OpenBao |
|---|---|---|
| Guardar contraseñas y claves estáticas y entregarlas a pods | **Suficiente**, sin nada que operar | Sin ventaja |
| Las mismas políticas, rutas y auditoría en varias clouds | Un modelo de IAM por cloud | **Un solo modelo** |
| Credenciales de base de datos de vida corta, una por pod | Rotación programada de una credencial compartida | **Motor `database`**: usuario nuevo con caducidad |
| Cifrado como servicio sin entregar la clave | Con el KMS, por cloud | **Motor `transit`**, igual en todas |
| Requisito de no depender del gestor de secretos del proveedor | No lo cumple | Lo cumple **en parte**: el seal sigue en su KMS, salvo con HSM propio o `transit` |
| Coste de operación | Casi nulo | Upgrades, backups, ensayos de restauración, ceremonia de claves y guardia |

**Lectura.** Con una sola cloud y secretos estáticos, OpenBao no compensa. Compensa con la segunda cloud, con credenciales dinámicas o con un requisito de soberanía.

---

## 2. Despliegue

### 2.1 Dónde corre

| Opción | A favor | En contra | Veredicto |
|---|---|---|---|
| **T1 · Uno por entorno, en el cluster del entorno** | El fallo y el compromiso se quedan en un entorno; `prod` no comparte nada; autenticación local contra la API del cluster | Una instancia por entorno que operar | **Recomendada** (DOB1) |
| T2 · Uno por entorno, en un cluster dedicado | Un administrador del cluster de aplicaciones no llega a OpenBao | Un cluster más por entorno; la autenticación cruza clusters | Si varios clusters de un entorno lo comparten, o si se exige separar administradores |
| T3 · Uno central para todos los entornos | Una sola instancia | Un fallo afecta a todos; `prod` comparte almacén con lo demás, contra `CLAUDE.md` | No |
| T4 · Fuera de Kubernetes, en máquinas virtuales | Independiente del cluster | Otro sistema operativo, otro despliegue y otro parcheado | No: fuera del modelo de arquetipos |

**Límite de T1.** Quien administra el cluster puede leer la memoria de los pods de OpenBao y suplantar cualquier `ServiceAccount`. OpenBao no protege frente al administrador del cluster; si ese es el requisito, la opción es T2.

### 2.2 Con qué se instala

| Opción | A favor | En contra | Veredicto |
|---|---|---|---|
| **Chart oficial de Helm** | Mantenido por el proyecto; se renderiza en `_rendered/` y se revisa en el PR (`source-hydration`) | No opera: backups, upgrades y claves son del equipo | **Recomendada** (DOB2) |
| Operador de la comunidad (`openbao-operator`, KubeBao) | Autoinicialización, backups a S3, GCS y Azure, upgrades azul-verde | No es del proyecto OpenBao; API `v1alpha1` con cambios incompatibles entre versiones menores; sin GA | Reevaluar cuando llegue a GA |
| Manifiestos propios | Control total | Reescribe el chart | No |

El `StatefulSet` del chart usa la estrategia `OnDelete`: **`helm upgrade` no reinicia nada**. El upgrade es un procedimiento (§5.3), no un efecto del `apply`.

### 2.3 Dónde guarda los datos

OpenBao cifra todo antes de escribirlo; el almacenamiento solo ve datos cifrados. Los dos backends admiten producción y alta disponibilidad:

| Opción | A favor | En contra | Veredicto |
|---|---|---|---|
| **Raft integrado, sobre volúmenes persistentes** | No depende de nada más; igual en toda cloud; snapshot atómico propio | El equipo opera el quórum; escrituras más lentas, porque vota la mayoría | **Recomendada** (DOB3) |
| PostgreSQL gestionado (Cloud SQL, RDS, Flexible Server) | Backups y failover del proveedor. La documentación de OpenBao lo sugiere a quien empieza, por ser más fácil de operar que Raft | OpenBao depende de otra pieza y de su credencial, que no puede salir de OpenBao; en la plataforma, `secrets` es capa 3 y `database-platform` capa 4: sería una dependencia hacia arriba | Alternativa, con una instancia propia creada en la capa del arquetipo |
| PostgreSQL en el cluster (CloudNativePG) | Sin servicio de la cloud | Dos sistemas con quórum en vez de uno, y la misma dependencia hacia arriba | No |
| `file` | — | Eliminado en la 2.7 | No existe |

### 2.4 Forma del despliegue recomendado

![Topología](diagrams/02-topology.svg)

Fuente: [`diagrams/02-topology.mmd`](diagrams/02-topology.mmd)

| Aspecto | Diseño |
|---|---|
| Réplicas | 3, con `topologySpreadConstraints` por zona y anti-afinidad por nodo. Toleran la pérdida de una; 5 toleran dos, a cambio de más escrituras |
| Interrupciones | `PodDisruptionBudget` con `maxUnavailable: 1`: el drenaje de un nodo nunca rompe el quórum |
| Nodos | Pool `system`, namespace `openbao` solo de la plataforma, PSS `restricted` |
| Volúmenes | Datos en disco SSD, 10 GiB por réplica (supuesto, medir), y uno aparte para auditoría: llenarlo no llena el de datos |
| TLS | De extremo a extremo hasta el pod, con certificado de la CA interna (`cert-manager`) y `tls_auto_reload`, que recarga el certificado renovado sin reiniciar |
| Unión de réplicas | `retry_join` con las tres direcciones escritas. El descubrimiento con `auto_join` queda obsoleto en la 2.8 |
| Memoria | OpenBao 2.7 ya no admite `disable_mlock`; los nodos van sin swap **(verificar, VOB8)** |
| Exposición | Solo dentro del cluster. Ni la API ni la consola se publican; una persona entra por `port-forward` |
| Red | `NetworkPolicy` default-deny. Entrada: 8200 desde ESO y los namespaces con acceso declarado; 8201 solo entre réplicas. Salida: 8201 entre réplicas, la API de Kubernetes, el KMS, DNS y los sistemas para los que genere credenciales |

---

## 3. Inicialización y desellado

Son dos cosas distintas. **Inicializar** ocurre una vez en la vida del cluster: crea la clave raíz. **Desellar** ocurre en cada arranque de cada pod: descifra esa clave. Kubernetes reinicia pods por rutina (upgrades de nodos, drenajes), así que un desellado manual es una caída cada vez.

### 3.1 Quién desella

| Opción | Cómo | Problema | Veredicto |
|---|---|---|---|
| Shamir | 3 de 5 personas introducen su parte en cada pod | Cada reinicio necesita a tres personas; **no admite autoinicialización** | No en Kubernetes |
| **KMS de la cloud** | El pod pide al KMS que descifre la clave raíz, con su identidad de workload | Dependencia del KMS al arrancar, y de su clave para siempre (§3.4) | **Recomendada** (DOB4) |
| `transit` | Otro OpenBao hace de KMS | Alguien tiene que desellar ese otro, y su token es un secreto más | Donde no hay KMS |
| PKCS#11 / KMIP | Un HSM | Hardware o servicio dedicado | Si un requisito exige HSM propio |
| Clave estática | Clave de 32 bytes en un fichero o una variable | Si está en un `Secret` del mismo cluster, quien lee el `Secret` y el volumen lo tiene todo | Solo entornos efímeros |

### 3.2 El plugin de KMS

Desde la 2.7.0, `gcpckms`, `awskms`, `azurekeyvault`, `ocikms`, `alicloudkms` y `pkcs11` son plugins externos, y se declaran en el fichero de configuración porque tienen que funcionar con OpenBao sellado. `transit` y la clave estática siguen dentro del binario. Cómo llega el plugin al pod:

| Opción | En contra | Veredicto |
|---|---|---|
| **Imagen propia**: la oficial más el binario del plugin, por digest, en el registro de la plataforma | Una imagen que construir en cada upgrade | **Recomendada** (DOB5): lo que se revisa es lo que arranca, y no hay descarga en el arranque |
| `plugin_auto_download` | Un pod sin el plugin en caché lo descarga al arrancar; si el registro no responde, **no arranca**. Con el egress denegado por defecto no llega nunca | Solo contra un registro propio |
| Volumen de imagen de Kubernetes | Depende de la versión del cluster | Reevaluar |

### 3.3 Quién inicializa

| Opción | Qué pasa con el token root | Veredicto |
|---|---|---|
| A mano, `bao operator init` | Aparece en el terminal de una persona, con las recovery keys | Solo como procedimiento de emergencia |
| Un `Job` que inicializa y guarda el resultado en un `Secret` | **Queda en etcd**, legible por quien lea ese `Secret`. Es el patrón más copiado y el peor | No |
| **Autoinicialización declarativa** (bloque `initialize`) | Se usa dentro del servidor y se revoca; nadie lo ve | **Recomendada** (DOB6) |
| Operador | Autoinicialización por debajo | Con el operador (§2.2) |

El bloque `initialize` se ejecuta **una sola vez**, exige auto-unseal y hace lo mínimo: dejar entrar a quien configura el resto.

```hcl
# Ilustrativo — solo en el pod 0 y solo en el primer despliegue
initialize "bootstrap" {
  request "enable-kubernetes" {
    operation = "update"
    path      = "sys/auth/kubernetes"
    data      = { type = "kubernetes" }
  }
  # … configuración del método, política config-admin y rol openbao-config
}
```

![Inicialización](diagrams/03-initialization.svg)

Fuente: [`diagrams/03-initialization.mmd`](diagrams/03-initialization.mmd)

| Paso | Quién | Resultado |
|---|---|---|
| 1 | Capa 0 | Clave de KMS con permiso solo para el `ServiceAccount` de OpenBao de ese entorno |
| 2 | Despliegue | El pod 0 arranca con el bloque `initialize`, crea la clave raíz, la cifra con el KMS, aplica el arranque y revoca el token root |
| 3 | Pods 1 y 2 | Arrancan **sin** el bloque, se unen por `retry_join` y se desellan con el KMS |
| 4 | `Job` de configuración | Entra con su `ServiceAccount` y aplica motores, políticas y roles desde Git (§3.5) |
| 5 | Ceremonia | Personas designadas generan las recovery keys, 3 de 5, cada parte cifrada con la clave PGP de su custodio |
| 6 | Un PR | Retira el bloque `initialize` |

**Cómo se limita al pod 0.** Las réplicas de un `StatefulSet` comparten plantilla y configuración, y el chart no lo resuelve hoy. El bloque va en un fichero aparte, y un init container lo copia a la configuración solo si el nombre del pod termina en `-0` (VOB1).

**Por qué solo en el pod 0.** Con el bloque en las tres réplicas, una que no consigue unirse mientras la primera se inicializa puede crear su propio cluster (incidencia 2274 de OpenBao, abierta). **Por qué se retira.** Si el pod 0 perdiera su volumen más adelante, arrancaría vacío y con el bloque: inicializaría un cluster nuevo en vez de unirse al que ya existe (ROB3).

**Por qué la ceremonia es un criterio de salida.** La autoinicialización no genera recovery keys. Sin ellas no se puede generar un token root: si además se rompe el método de autenticación, nadie puede volver a administrar OpenBao.

### 3.4 La clave de KMS es el secreto que importa

| Hecho | Consecuencia |
|---|---|
| Si la clave se borra, el cluster no se recupera, **ni desde un backup** | Protección contra borrado en IaC, retención máxima antes de destruir y alerta en cualquier operación de destrucción |
| Las recovery keys autorizan operaciones; **no desellan** | No son un plan B ante la pérdida del KMS. Hay que decirlo en el runbook |
| Rotar la clave crea una versión; las anteriores siguen haciendo falta | Nunca se deshabilitan versiones antiguas |
| Si el KMS no responde, lo que está en marcha sigue; lo que reinicia se queda sellado | Alerta por pod sellado; ningún upgrade durante una incidencia del KMS |
| Cambiar de cloud es una migración de seal: con parada y con **los dos KMS accesibles** | La portabilidad existe, pero se planifica **antes** de cerrar la cuenta de origen |

### 3.5 La configuración posterior

| Opción | En contra | Veredicto |
|---|---|---|
| **`Job` en el cluster** que aplica desde Git, con su `ServiceAccount` | Un reconciliador que mantener | **Recomendada** (DOB7): mismo patrón que `keycloak-config`, sin exponer OpenBao al pipeline |
| Proveedor de OpenTofu | Necesita llegar a OpenBao **en el plan**, y OpenBao no existe todavía en el primero: rompe la preview, como `kubernetes_manifest` (`CLAUDE.md`) | No |
| A mano | Sin revisión ni historial | No |

Dos aclaraciones:

- **La identidad de ese `Job` equivale a root.** Quien escribe políticas puede concederse cualquiera. Se acota con token de minutos, un namespace donde solo despliega la plataforma y una alerta por cada uso fuera de un despliegue.
- **Los valores no pasan por Git ni por el pipeline.** Las contraseñas las genera OpenBao con una política de contraseñas; el `Job` solo crea las que faltan y nunca las imprime. Un valor que viene de fuera lo escribe una persona con un rol de solo escritura sobre esa ruta.

---

## 4. Conexión de los servicios

### 4.1 Con qué identidad

| Método | Cómo | Veredicto |
|---|---|---|
| **`kubernetes`** | El cliente presenta el token de su `ServiceAccount` y OpenBao lo valida contra la API con `TokenReview`. Borrar el pod o la cuenta invalida el token | **Recomendado dentro del cluster** (DOB8). El `ServiceAccount` de OpenBao necesita `system:auth-delegator` |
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
| Las personas entran por OIDC contra el IdP corporativo, **no contra Keycloak** | Keycloak necesita `secrets` para arrancar: sería un ciclo |

### 4.2 Las opciones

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
| Veredicto | **Por defecto** | **Credenciales dinámicas** | No (DOB9) | Si el valor no puede estar en etcd y no rota | **`transit`** |

El OpenBao Secrets Operator (BSO) aparece en guías de terceros, pero su repositorio está archivado: descartado.

**Por qué no el Injector.** Hace lo mismo que B, pero con un webhook mutante: el contenedor añadido no aparece en `_rendered/`, y la plataforma ya decidió no mutar en la admisión (`CLAUDE.md`). B declara el mismo agente en el chart del consumidor, a la vista de quien revisa.

**ESO y OpenBao.** ESO 3.0 tiene dos caminos: el proveedor `vault`, estable, que funciona por compatibilidad de API, y uno propio de OpenBao, en alfa. Se usa `vault` hasta que el propio sea estable (DOB10, VOB5).

### 4.3 Qué opción para cada servicio

| El servicio… | Opción | Motor |
|---|---|---|
| Es un chart de terceros o lee variables de entorno | A | `kv` |
| Es propio y usa PostgreSQL con credenciales de vida corta | B | `database` |
| Es de terceros y usa PostgreSQL | A, con **rol estático**: el mismo usuario, con la contraseña rotada por OpenBao | `database` |
| Cifra datos sin tener la clave | E | `transit` |
| Necesita un certificado TLS interno | Ninguna: sigue siendo `cert-manager` con la CA interna | — |
| Corre fuera del cluster (CI, máquina virtual) | E, con `jwt` y un balanceador **interno** | `kv` |

**Credenciales dinámicas: lo que hay que cambiar en la aplicación.** El usuario caduca, así que el pool de conexiones debe releer el fichero y reconectar sin reiniciar. Y lo que cree un usuario temporal le pertenece: las migraciones usan un rol propietario fijo, no el usuario dinámico. Sin esas dos cosas, el rol estático es la opción correcta.

---

## 5. Operación

### 5.1 Dependencias y ciclos

La regla: **nada de lo que OpenBao necesita para arrancar puede salir de OpenBao.**

| OpenBao necesita | De dónde sale | Ciclo |
|---|---|---|
| Desellarse | KMS, con identidad de workload; sin secreto | No |
| Certificado TLS | `cert-manager` y la CA interna | No, mientras la CA no se mueva al motor `pki` de OpenBao |
| Imagen | Registro de la plataforma, con la identidad del nodo | No |
| Monitorización | La declara el arquetipo de monitorización, que sí requiere `secrets` | No, con la misma solución que ESO (`external-secrets-qa` §9.1) |

### 5.2 Backup y restauración

| Aspecto | Diseño |
|---|---|
| Qué | Snapshot de Raft cada hora: se pierde 1 h de cambios como máximo |
| Cómo | `CronJob` con un rol que solo lee `sys/storage/raft/snapshot` |
| Dónde | Bucket con versionado y retención, en otra cuenta o proyecto, con identidad de workload |
| El agente del chart | Solo documenta destinos S3 con claves estáticas. Un `CronJob` propio con la CLI de cada cloud evita esa clave (DOB11) |
| Confidencialidad | El snapshot va cifrado; sin la clave de KMS no sirve de nada, **tampoco al equipo** |
| Ensayo | Restaurar en un cluster vacío cada trimestre. Un backup que no se ha restaurado no cuenta |

### 5.3 Upgrades

Snapshot → `helm upgrade` (no reinicia nada) → borrar las réplicas en espera de una en una, esperando a que cada una se deselle y se una → borrar la activa la última. No hay vuelta atrás garantizada: volver a la versión anterior es restaurar el snapshot. OpenBao publica parches de seguridad casi cada mes; ese es el ritmo que hay que asumir.

### 5.4 Auditoría y alertas

**Si ningún dispositivo de auditoría puede escribir, OpenBao deja de responder.** Es deliberado. Se declaran dos en la configuración: salida estándar, que recoge el agente de logs, y un fichero en su propio volumen.

| Alerta | Umbral |
|---|---|
| Pod sellado | > 2 min |
| Sin nodo activo, o quórum sin margen (2 de 3) | > 1 min / > 10 min |
| Volumen de auditoría o de datos | > 80 % |
| Último snapshot correcto | > 2 h |
| Uso de un token root o de la identidad del `Job` fuera de un despliegue | Cualquiera |
| Deshabilitar o destruir una versión de la clave de KMS | Cualquiera, desde los logs de la cloud |

---

## 6. Lo que cambia por cloud

| Pieza | GKE | EKS | AKS |
|---|---|---|---|
| Seal (plugin) | `gcpckms` | `awskms` | `azurekeyvault` |
| Permiso, sobre **una** clave | Cifrar y descifrar, más `cloudkms.cryptoKeys.get` | `kms:Encrypt`, `kms:Decrypt`, `kms:DescribeKey` | Leer, `wrapKey` y `unwrapKey` |
| Identidad del pod | Workload Identity Federation | Pod Identity o IRSA | Workload Identity |
| Nombre del `ServiceAccount` | `<env>-openbao`: el pool es uno por proyecto (R54) | `<env>-openbao`, por uniformidad | `<env>-openbao`, por uniformidad |
| Disco | `pd-ssd` / `hyperdisk-balanced` | `gp3` | Premium SSD |
| Destino de snapshots | Cloud Storage | S3 | Blob Storage |
| KMS sin salir a internet | Private Google Access | VPC endpoint | Private Endpoint |

Todo lo demás —chart, configuración, políticas, roles, rutas y forma de conectarse— es idéntico. En un cluster sin cloud, cambia el seal (`transit` o HSM) y el almacén de snapshots.

---

## 7. Encaje en el modelo de arquetipos

| Aspecto | Propuesta |
|---|---|
| Arquetipo | `secrets-eso-openbao`, capa 3, hermano de `secrets-eso-gsm`: mismo contrato `secrets` y mismo trait `eso`. Dos stacks: `openbao` y `eso` |
| Consumidores con ESO | Sin cambios en su manifiesto. Cambia la rama del generador, de `gcpsm` a `vault` |
| Contrato | `secrets` 2.1.0: añade `address` y `auth_mount`, solo para quien se conecta sin ESO |
| Trait | `openbao` (nuevo): lo exige quien use Agent, `database` o `transit` |
| Elección | En el binding, **uno por entorno**, como cualquier capability |
| Gatekeeper | La regla de forma del `SecretStore` admite el proveedor del entorno, no solo `gcpsm` |

Nada de esto se aplica al registro ni a los documentos de referencia hasta que se elija OpenBao para un entorno.

---

## 8. Decisiones

| # | Decisión | Estado | Recomendación | Alternativa |
|---|---|---|---|---|
| DOB1 | Topología | Propuesta | Uno por entorno, en su cluster | Cluster dedicado por entorno |
| DOB2 | Instalación | Propuesta | Chart oficial | Operador, cuando sea GA |
| DOB3 | Almacenamiento | Propuesta | Raft integrado, 3 réplicas | PostgreSQL gestionado propio |
| DOB4 | Seal | Propuesta | KMS de la cloud con identidad de workload | `transit`, o HSM |
| DOB5 | Plugin de KMS | Propuesta | Dentro de una imagen propia, por digest | `plugin_auto_download` desde un registro propio |
| DOB6 | Inicialización | Propuesta | Declarativa, solo en el pod 0, y se retira después | `bao operator init` a mano, con claves PGP |
| DOB7 | Configuración | Propuesta | `Job` en el cluster, desde Git | — |
| DOB8 | Autenticación | Propuesta | `kubernetes` dentro, `jwt` fuera | `jwt` para todo |
| DOB9 | Entrega a los servicios | Propuesta | ESO por defecto; Agent declarado para dinámicas; API para `transit` | Driver CSI |
| DOB10 | Proveedor de ESO | Propuesta | `vault` (estable) | El propio de OpenBao, cuando salga de alfa |
| DOB11 | Snapshots | Propuesta | `CronJob` propio con identidad de workload | Agente del chart, solo S3 |

---

## 9. Riesgos candidatos

| # | Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|---|
| ROB1 | **Clave de KMS destruida**: todos los secretos y sus backups, perdidos | Baja | Crítico | §3.4: protección, retención, alerta |
| ROB2 | **Plugin de KMS ausente** al arrancar: OpenBao no arranca tras un reinicio o un upgrade a 2.7 | Alta si se descarga; baja en la imagen | Alto | DOB5, VOB2 |
| ROB3 | **Dos clusters donde debía haber uno**: el bloque `initialize` en varias réplicas, o en un pod 0 que perdió su volumen | Media | Crítico — secretos escritos en un cluster que nadie lee | DOB6, VOB1 |
| ROB4 | **Sin recovery keys** y con la autenticación rota: nadie puede administrar | Media si se pospone la ceremonia | Alto | Criterio de salida del primer despliegue, VOB3 |
| ROB5 | **Auditoría bloqueada**: disco lleno, OpenBao deja de responder | Media | Alto | Dos dispositivos, volumen aparte, alerta |
| ROB6 | **La identidad de configuración equivale a root** | Baja | Crítico | §3.5 |
| ROB7 | **Coste de operación subestimado**: upgrades mensuales, ensayos, ceremonia | Alta | Medio | §1: elegirlo solo por una necesidad concreta |
| ROB8 | **OpenBao caído impide escalar**: un pod nuevo con Agent no arranca | Media | Medio | ESO por defecto; Agent solo donde aporta |

---

## 10. Verificaciones

Ninguna está hecha: esta propuesta sale de la documentación, no de una prueba.

| # | Verificación | Resultado que la cierra |
|---|---|---|
| VOB1 | Autoinicialización con 3 réplicas y el bloque solo en el pod 0, repetida 10 veces | Un único identificador de cluster siempre |
| VOB2 | Seal de KMS por plugin en la imagen propia, con identidad de workload y sin egress a internet, en cada cloud que se vaya a usar | Los pods se desellan solos tras borrarlos |
| VOB3 | Generar recovery keys tras la autoinicialización, y con ellas un token root | Las dos operaciones funcionan con los endpoints autenticados de la 2.7 |
| VOB4 | Restaurar un snapshot en un cluster vacío con la misma clave de KMS | Secretos legibles; tiempo medido |
| VOB5 | ESO con el proveedor `vault` contra OpenBao 2.7, con `serviceAccountRef` y audiencia `openbao` | `ExternalSecret` en `Ready`; la auditoría muestra al consumidor, no a ESO |
| VOB6 | Agent como sidecar con `database` y una aplicación real | Rotación sin errores ni reinicios |
| VOB7 | Pérdida de una zona y drenaje de nodos con carga | Sin pérdida de quórum; tiempo de cambio de nodo activo medido |
| VOB8 | PSS `restricted` y arranque sin `mlock` con el chart, en nodos sin swap | Pods admitidos sin excepciones; ningún nodo con swap |

**VOB1 y VOB2 deciden primero:** si fallan, cambian DOB5 y DOB6.

---

## 11. Si se elige

| Fase | Contenido | Criterio de salida |
|---|---|---|
| 0 | Prueba en un cluster efímero | VOB1, VOB2, VOB3 y VOB8 |
| 1 | OpenBao en un entorno no productivo, sin consumidores | Ceremonia hecha, VOB4 y VOB7 |
| 2 | ESO y un consumidor con `kv` | VOB5 |
| 3 | Credenciales dinámicas en una aplicación propia | VOB6 |
| 4 | `prod` | Un trimestre en no producción, con dos upgrades y una restauración |

---

## 12. Fuentes

Consultadas el 23 de diciembre de 2026.

| Tema | Fuente |
|---|---|
| Versiones, seals retirados del binario | [Notas de la 2.7](https://openbao.org/community/release-notes/2-7-0/), [avisos de obsolescencia](https://openbao.org/community/deprecation/) |
| Plugins | [Configuración de plugins](https://openbao.org/docs/configuration/plugins/) |
| Desellado y recovery keys | [Seal](https://openbao.org/docs/concepts/seal/), [`gcpckms`](https://openbao.org/docs/configuration/seal/gcpckms/), [clave estática](https://openbao.org/docs/configuration/seal/static/), [`transit`](https://openbao.org/docs/configuration/seal/transit/) |
| Autoinicialización | [Self-init](https://openbao.org/docs/configuration/self-init/), [incidencia 2274](https://github.com/openbao/openbao/issues/2274) |
| Almacenamiento | [Raft y PostgreSQL](https://openbao.org/docs/configuration/storage/) |
| Helm y snapshots | [Chart](https://openbao.org/docs/platform/k8s/helm/run/), [snapshots](https://openbao.org/docs/platform/k8s/helm/examples/snapshot-cronjob/) |
| Autenticación | [`kubernetes`](https://openbao.org/docs/auth/kubernetes/), [`jwt` con Kubernetes](https://openbao.org/docs/auth/jwt/oidc-providers/kubernetes/) |
| Entrega a pods | [Injector y CSI](https://openbao.org/docs/platform/k8s/injector-csi), [estabilidad de los proveedores de ESO](https://external-secrets.io/latest/introduction/stability-support/) |
| Auditoría | [Dispositivos de auditoría](https://openbao.org/docs/audit/) |
| Operador | [`openbao-operator`](https://github.com/dc-tec/openbao-operator) |
