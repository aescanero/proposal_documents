# OpenBao dentro de Kubernetes — despliegue, desellado, inicialización y conexión de servicios

| | |
|---|---|
| **Estado** | Propuesta · revisión 4, en fase de diseño. **Fijado:** un entorno tiene varios tenants y **un tenant nunca comparte datos con otro, tampoco credenciales**: un OpenBao independiente por cada par entorno/tenant. **Keycloak, ESO y el operador de Kafka son de system** y se reparten entre todos; el OpenBao de system es el del tenant `main`, y cada tenant tiene su realm; cada servidor de Kafka va en su tenant. Lo más agnóstico posible, sin pasos manuales, solo para los secretos de las aplicaciones, con todo dentro de la cuenta del cliente y desellado con su **KMS**. **Pendiente de confirmar:** que la clave la genere el KMS en lugar de importarla (DOB4) |
| **Alcance** | Diseño, sin desarrollo, de OpenBao como almacén de los secretos de las aplicaciones dentro de un cluster de Kubernetes en cualquier cloud: qué guarda, cómo se despliega, cómo se desella, se inicializa y se recupera solo, qué se copia, cómo se conecta cada servicio y con qué permisos |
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
| **Dónde corre** | Un OpenBao **por cada tenant de cada entorno**, todos independientes; el del tenant `main` es también el de system: 3 réplicas con Raft en el cluster del entorno, chart oficial, y la imagen oficial más los plugins de KMS | §2 |
| **Cómo se desella** | Con una clave del KMS de la cuenta del cliente, una por tenant de cada entorno. La genera el KMS, la rota solo y nadie llega a tener el material | §3 |
| **Cómo se inicializa** | Solo: autoinicialización declarativa en el primer arranque. Nadie ve el token root | §4 |
| **Cómo se recupera** | Solo: se redespliega, encuentra el último snapshot y lo restaura con la misma clave KMS | §4.3 |
| **Qué es el backup** | El snapshot de cada hora **y** la clave KMS: uno sin la otra no sirve. Hay dos niveles opcionales para sobrevivir a la pérdida de la clave o de la cuenta | §6.2 |
| **Cómo se conectan los servicios** | Cada uno con su `ServiceAccount`, su rol y su política. **ESO** por defecto, **OpenBao Agent** para credenciales dinámicas, **API directa** para cifrado | §5 |
| **Con qué permisos** | Solo lectura, y solo de las rutas que declara su manifiesto. Lo no declarado está denegado, y **nada cruza de un tenant a otro** | §5.4 |

**Lo que hay que proteger es la clave KMS.** Una clave generada dentro de un KMS no se puede exportar ni copiar, y sin ella los snapshots no se abren. Importar el material no lo evita: en AWS y en Azure, otra clave con el mismo material tampoco los abre (§3.4). Por eso la protección es que la clave no se pueda borrar por error, y no guardar una copia.

---

## 1. Qué secreto va a cada sitio

### 1.1 La regla

> **Infraestructura** — lo crea la pipeline o un recurso de la cloud, o hace falta **antes** de que OpenBao esté en marcha. Va al gestor de secretos de la cloud.
> **Aplicación** — nace y muere con la aplicación, y se iría con ella a otra cloud. Va a OpenBao.

En caso de duda decide el arranque: **nada de lo que OpenBao necesita puede estar en OpenBao.**

| Secreto | Dónde | Por qué |
|---|---|---|
| Contraseña de la base de datos gestionada | Gestor de la cloud | La crea la pipeline junto con la instancia |
| Credenciales de los receptores de alertas | Gestor de la cloud | Avisan, entre otras cosas, de que OpenBao ha caído |
| Credenciales de registros, DNS y otros servicios de la cloud | Gestor de la cloud | Son de infraestructura; donde se pueda, identidad de workload y ningún secreto |
| **Admin de arranque de Keycloak** | **OpenBao** | Es de Keycloak |
| Credencial de los reconciliadores, claves de firma de los realms y certificado ante el IdP corporativo | **OpenBao** | Son de Keycloak |
| Client secrets OIDC de los consumidores | **OpenBao** | Los comparten dos aplicaciones |
| Admin y clave de cifrado de SonarQube, admin de Grafana, contraseñas SCRAM de Kafka | **OpenBao** | Son de cada aplicación |
| Certificados TLS internos | Ninguno: `cert-manager` | Ya tienen dueño |

### 1.2 Ejemplo completo: el admin de Keycloak

Keycloak es de system, así que su OpenBao es el del tenant `main` (§2.1):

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
| **T1 · Uno por tenant, en el cluster del entorno** | El fallo, el compromiso y la restauración se quedan en un tenant; `prod` no comparte nada; autenticación local contra la API del cluster | Una instancia por tenant que operar: tres réplicas y sus volúmenes cada una | **Elegida** (DOB1) |
| T2 · Uno por tenant, en un cluster dedicado | Un administrador del cluster de aplicaciones no llega a OpenBao | Más clusters que operar; la autenticación cruza clusters | Si varios clusters de un tenant lo comparten, o si se exige separar administradores |
| T3 · Uno por entorno, compartido por sus tenants | Una instancia por entorno | Los tenants compartirían almacén, clave y snapshots; una política mal escrita los cruza, y restaurar uno los restaura a todos | No: un tenant no comparte datos con otro |
| T4 · Uno central para todos los entornos | Una sola instancia | Un fallo afecta a todos; `prod` comparte almacén con lo demás, contra `CLAUDE.md` | No |
| T5 · Fuera de Kubernetes, en máquinas virtuales | Independiente del cluster | Otro sistema operativo, otro despliegue y otro parcheado | No: fuera del modelo de arquetipos |

**Entorno y tenant.** Un entorno (`qa`, `sandbox`…) contiene uno o varios tenants, y cada tenant, varias aplicaciones. No es el «tenant» de AM §10, que es cada consumidor de un proveedor compartido.

> **Un tenant nunca comparte datos con otro, y una credencial es un dato.** Ningún tenant puede leer nada de otro: ni un secreto, ni una clave, ni un snapshot, ni con permiso del dueño.

**Independientes de verdad.** Todo lo que un OpenBao necesita está en la cuenta, proyecto o suscripción del entorno donde corre («la cuenta», en adelante), y nada sale de ella salvo que el cliente lo decida (§3.6, §6.2). Ninguno desella a otro, así que el seal `transit` queda fuera: ataría a todos al que hiciera de raíz.

| Cada tenant de cada entorno tiene lo suyo | Nombre |
|---|---|
| Namespace y dirección | `openbao-<tenant>`, `https://openbao.openbao-<tenant>.svc:8200` |
| Audiencia de los tokens | `openbao-<tenant>`: un token emitido para un tenant no sirve en el OpenBao de otro |
| Clave KMS | Una, que no se comparte con otro tenant, otro entorno ni otro uso |
| Bucket, `Job` de configuración, `CronJob` y marca | Uno de cada |
| `ServiceAccount` con permisos en la cloud | `<env>-openbao-<tenant>` y `<env>-openbao-snapshot-<tenant>` |

**System y el tenant `main`.** System son los servicios comunes del entorno. No tiene un OpenBao aparte: **es el tenant `main` de cada entorno**, y sus secretos van al OpenBao de `main`, `openbao-main` (DOB23).

| Pieza | Dónde va | Sus secretos |
|---|---|---|
| Keycloak, Grafana y las demás aplicaciones de system | `main`, compartidas | OpenBao de `main` |
| ESO, el operador de Kafka, `cert-manager`, Envoy Gateway, Gatekeeper | System, compartidas | Ninguno en OpenBao |
| Cada servidor de Kafka, con sus usuarios y sus contraseñas | **Su tenant.** El operador de usuarios de Strimzi se despliega con cada servidor, en su namespace | OpenBao de su tenant |
| Las aplicaciones | Su tenant | OpenBao de su tenant |

**`main` es un tenant más en todo, salvo en lo que guarda.** Ningún otro tenant lee de él, y sus aplicaciones no leen de ninguno. Pero tiene el admin de Keycloak, así que su OpenBao es el más sensible del entorno. En `main` también pueden correr aplicaciones. El riesgo que se acepta: comparten OpenBao con el admin de Keycloak, y lo único que las separa de él es la política de cada servicio (§5.4), no una instancia distinta.

**Qué puede cruzar.** Solo una cosa: el reconciliador de Keycloak de cada tenant, que corre en system, lee en el OpenBao de ese tenant lo que necesita su realm (§5.4).

**Límite de T1.** Quien administra el cluster puede leer la memoria de los pods de OpenBao y suplantar cualquier `ServiceAccount`, de cualquier tenant que corra en él. OpenBao no protege frente al administrador del cluster; si ese es el requisito, la opción es T2.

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
| Nodos | Pool `system`, namespace `openbao-<tenant>`, donde solo despliega la plataforma, PSS `restricted` |
| Volúmenes | Datos en disco SSD, 10 GiB por réplica (supuesto, medir: se multiplica por tres y por cada tenant), y uno aparte para auditoría: llenarlo no llena el de datos |
| Imagen | La oficial más los binarios de los plugins `kms-aws`, `kms-gcp` y `kms-azure` (0.1.0), fijados por hash y copiados al registro de la plataforma. Desde la 2.7 los seals de KMS no van en el binario. **Una sola imagen para todas las clouds**: solo cambia el bloque `seal`. No se descargan al arrancar, para que un reinicio no dependa de un registro |
| TLS | De extremo a extremo hasta el pod, con certificado de la CA interna (`cert-manager`) y `tls_auto_reload`, que recarga el certificado renovado sin reiniciar |
| Unión de réplicas | `retry_join` con las tres direcciones escritas. El descubrimiento con `auto_join` queda obsoleto en la 2.8 |
| Memoria | OpenBao 2.7 ya no admite `disable_mlock`; los nodos van sin swap **(verificar, VOB7)** |
| Exposición | Sin acceso público, ni a la API ni a la consola. Dentro del cluster por defecto; un balanceador **interno** solo si hay clientes fuera de él (§5.2). Una persona entra por `port-forward` |
| Red | `NetworkPolicy` default-deny. Entrada: 8200 desde ESO, los namespaces de ese tenant con acceso declarado, su reconciliador de Keycloak, los `Job` de la plataforma, Prometheus y, si existe, el balanceador interno; entre réplicas, 8200 y 8201: una réplica nueva pide unirse por el 8200 y recibe los datos por el 8201 (§9). Salida: 8200 y 8201 entre réplicas, la API de Kubernetes, el KMS y el servicio de tokens de la cloud (443, por endpoint privado donde lo haya), DNS y los sistemas para los que genere credenciales |

---

### 2.5 La base y las opciones

**La base la tienen todos los tenants y no necesita ningún paso manual.** Lo demás es una opción: existe solo si el cliente la pide, por tenant, y el coste va a su cargo (DOB14).

| Opción | Qué añade a la base | Dónde |
|---|---|---|
| Clave importada | Una copia del material de la clave en custodia, y su pipeline de importación | §3.2 |
| Recovery keys | Una última salida si ningún snapshot deja entrar | §4.4 |
| Backup de nivel 2 | Clave y copia de los snapshots en otra cuenta | §6.2 |
| Backup de nivel 3 | Exportación cifrada de los secretos | §6.2 |
| Sello de emergencia, cuando se publique | Fragmentos en manos de personas para desellar sin el KMS | §6.2 |
| Seal HA | Dos o tres KMS a la vez. **No se añade a OpenBao: ese tenant usa Vault Enterprise en su lugar**, con licencia a cargo del cliente | §6.2 |

## 3. Desellado automático

**Desellar** ocurre en cada arranque de cada pod: OpenBao descifra su clave raíz. Kubernetes reinicia pods por rutina, así que tiene que ser automático.

### 3.1 Las opciones

| Opción | Dónde está la clave en uso | Sin pasos manuales | Veredicto |
|---|---|---|---|
| Shamir | Repartida entre personas | **No**: tres personas en cada reinicio | No |
| **KMS, clave generada por el KMS** | Solo en el KMS; nadie tiene el material | Sí | **Recomendada** (DOB4, pendiente de confirmar) |
| KMS, clave importada | En el KMS, y un original que alguien custodia | Sí, con una pipeline que genere, guarde e importe | Variante, para un cliente que exija custodiar el material |
| Clave estática | En un `Secret` del cluster | Sí | No (DOB5). Queda como paso intermedio en una mudanza (§3.6) y para un cluster sin KMS |
| `transit` | En otro OpenBao | Sí | No: acopla los tenants (§2.1) |

**Lo que da:** la clave no está en el cluster, cada uso queda en la auditoría del KMS y se puede cortar el acceso desde fuera. **Lo que cuesta:** un plugin y un arranque que depende del KMS.

**Por qué generada y no importada:**

| | Generada | Importada |
|---|---|---|
| Quién ve el material | Nadie | La pipeline que la crea y quien lea el original |
| Qué hay que construir | Un recurso de OpenTofu | Un paso de pipeline por cloud, su identidad, y la custodia y rotación del original |
| Rotación | La hace el KMS solo | En AWS, a petición y con un máximo de 25; en todas, hay que generar y guardar cada material |
| Si se borra solo el material | En AWS no puede ocurrir: se borra con la clave entera. En GCP, una versión destruida no vuelve. En Azure se restaura dentro del plazo de soft-delete | En AWS y GCP se reimporta el mismo en la misma clave. En Azure, como la generada |
| Si se borra la clave entera | No se recupera | En AWS y Azure, **tampoco**: otra clave con el mismo material no abre lo cifrado. En GCP, una versión importada no se puede eliminar del todo |

La importada añade una copia del material que hay que proteger, y en AWS y Azure no recupera el caso grave. Da **custodia**, no un backup independiente. Solo en GCP aporta una recuperación real, y la destrucción programada (§3.4) cubre ese mismo error.

### 3.2 De dónde sale la clave

![La clave de desellado](diagrams/05-unseal-key.svg)

Fuente: [`diagrams/05-unseal-key.mmd`](diagrams/05-unseal-key.mmd)

La crea OpenTofu en el stack del arquetipo, antes que el chart. El KMS genera el material y no lo entrega nunca, así que no hay nada que pueda acabar en el estado, en un log o en un runner.

| Aspecto | Diseño |
|---|---|
| Cuántas | Una por tenant de cada entorno. Compartida, abriría los datos de varios tenants, y perderla los perdería todos |
| Dónde | En el KMS de la misma cuenta que los datos que abre |
| Quién la crea | `tf-apply-<env>`, que puede crearla y configurarla, pero **no** desactivarla, borrarla ni destruir versiones. En GCP hace falta un rol propio, porque `roles/cloudkms.admin` incluye destruirlas |
| Quién la usa | Solo el `ServiceAccount` `<env>-openbao-<tenant>`, con permiso sobre esa clave y ninguna otra |
| Caducidad | Ninguna: una clave caducada deja OpenBao sellado en el siguiente reinicio |

### 3.3 La clave en cada cloud

| | AWS | GCP | Azure |
|---|---|---|---|
| Tipo | Simétrica, material generado por KMS | Simétrica, `ENCRYPT_DECRYPT` | RSA de 3072 bits, que es lo que usa el plugin (RSA-OAEP-256) |
| Rotación automática | Anual | Periodo de la clave, un año | Política de rotación, un año, sin caducidad |
| Plugin de OpenBao | `awskms` | `gcpckms` | `azurekeyvault` |
| Permisos del pod, sobre esa clave | `Encrypt`, `Decrypt`, `DescribeKey` | `cryptoKeyEncrypterDecrypter` y `viewer` | `get`, `wrapKey`, `unwrapKey` |

Para el resto del diseño, lo que cambia por cloud es el bloque `seal`:

```hcl
# Ilustrativo — AWS. La credencial es la identidad de workload del pod
plugin "kms" "awskms" {
  command = "kms-aws"
  version = "v0.1.0"
}
seal "awskms" {
  region     = "<region>"
  kms_key_id = "<arn>"
}
```

### 3.4 Que la clave no se pueda perder

**El riesgo que queda es borrar la clave KMS**: pasado el plazo de la cloud no hay vuelta atrás. Se protege en cuatro niveles:

| Protección | AWS | GCP | Azure |
|---|---|---|---|
| Nadie en la pipeline puede borrar | Sin `ScheduleKeyDeletion` ni `DisableKey` | Sin `cryptoKeyVersions.destroy` | Sin `delete` ni `purge` |
| OpenTofu no la destruye | `prevent_destroy` | `prevent_destroy` | `prevent_destroy`, en la clave y en el vault |
| Borrado diferido, que se puede cancelar | 30 días | 30 días, fijados en la clave | Soft-delete de 90 días con purge protection |
| Alerta inmediata | Al programar el borrado o desactivarla | Al destruir o desactivar una versión | Al borrar o desactivar la clave |

Donde la organización del cliente lo permita, se añade una prohibición por encima de la cuenta: una SCP en AWS, o la política de organización de GCP que fija la duración mínima de la destrucción programada.

| Se pierde… | ¿Se recupera? |
|---|---|
| El cluster | Sí: snapshot y la misma clave |
| La clave, dentro del plazo | Sí: se cancela el borrado, se vuelve a activar la clave (en GCP y en AWS queda desactivada al cancelarlo), y los pods sellados se abren solos |
| La clave, pasado el plazo, **con OpenBao en marcha** | Sigue sirviendo hasta que reinicie. Es la ventana para sacar los secretos y cargarlos en un OpenBao nuevo: una migración de seal ya no es posible, porque necesita la clave antigua |
| La clave, pasado el plazo, con OpenBao parado | **No**, salvo con el nivel 3 de §6.2 |
| La cuenta | **No**, salvo con los niveles 2 o 3 |

En AWS, una clave multi-Region con réplica en otra región del mismo territorio añade una segunda clave que descifra lo mismo. Está en la misma cuenta, así que no protege de perderla.

**Si el KMS no responde:**

| Situación | Qué ocurre |
|---|---|
| OpenBao en marcha | Sigue sirviendo secretos (probado, §9) |
| Reinicia un pod | Ese pod no arranca y Kubernetes lo reintenta; los otros dos siguen (probado) |
| Reinician los tres | OpenBao no está disponible hasta que vuelva el KMS. Los `Secret` que ESO ya creó siguen en el cluster |

### 3.5 Rotación

**La hace el KMS, sin pipeline.** Cada año crea un material nuevo dentro de la misma clave. Lo que se cifre desde entonces usa el nuevo, y lo anterior se descifra con el suyo.

Rotar en el KMS **no vuelve a cifrar** lo que OpenBao ya tiene guardado. De ahí sale la única regla: **las versiones antiguas no se desactivan ni se destruyen nunca.** El almacén y los snapshots pueden seguir necesitando cualquiera de ellas. Conservarlas cuesta, como mucho, una versión más al año.

Si se sospecha que alguien ha usado la clave para descifrar la clave raíz, se cambia un dato del binding y el `Job` de configuración llama a **`sys/rotate/root`**, que crea una clave raíz nueva, cifrada con la versión actual. No hace falta otra identidad, y el `CronJob` toma el snapshot siguiente. Los snapshots anteriores siguen expuestos, así que además se rotan los secretos.

### 3.6 Mudanza a otra cuenta o a otra cloud

El snapshot no se abre con otra clave KMS, así que mudarse es una de estas dos cosas:

| Camino | Cómo | Precio |
|---|---|---|
| **Migración de seal** | En el origen se pasa de KMS a una clave estática temporal, se toma el snapshot, se restaura en el destino y allí se pasa a su KMS | Parada, y recovery keys que el workflow genera para la ocasión y descarta al final **(VOB10)** |
| **Exportación de secretos** (nivel 3, §6.2) | Se exportan los valores y se cargan en un OpenBao nuevo | No lleva las claves de `transit` ni el historial de versiones |

---

## 4. Arranque y recuperación sin pasos manuales

**Inicializar** ocurre una vez en la vida del cluster: crea la clave raíz. El disparador de todo es un merge en `main` o un workflow lanzado a petición; a partir de ahí no interviene nadie.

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
  # … configuración del método, política config-admin y rol openbao-config,
  # rol openbao-restore, que solo puede restaurar,
  # y rol openbao-access, que solo cambia el acceso del Job (§4.5)
}
```

### 4.2 El primer arranque

![Primer arranque](diagrams/03-initialization.svg)

Fuente: [`diagrams/03-initialization.mmd`](diagrams/03-initialization.mmd)

| Paso | Quién | Resultado |
|---|---|---|
| 1 | Pipeline | OpenTofu crea la clave KMS y el bucket del tenant, si no existen (§3.2) |
| 2 | Pipeline | Despliega el chart, solo si la clave KMS está activa |
| 3 | Pod 0 | Su init container no encuentra la marca de inicializado y añade el bloque `initialize`: OpenBao crea la clave raíz, se configura lo mínimo y revoca el token root |
| 4 | Pods 1 y 2 | Arrancan **sin** el bloque, se unen por `retry_join` y se desellan con la misma clave KMS |
| 5 | `Job` de restauración | Solo si hay un snapshot de ese tenant y entorno: entra con su propia cuenta y lo restaura (§4.3) |
| 6 | `Job` de configuración | Entra con su cuenta, aplica motores, políticas y roles desde Git, borra el rol de restauración y genera los secretos declarados que falten |
| 7 | `Job` de configuración | Espera a que las tres réplicas voten y escribe la **marca**, un `ConfigMap` |

**Por qué solo en el pod 0.** Con el bloque en las tres réplicas, cada una crea su propio cluster: **5 de 5 veces** en la prueba. Solo en el pod 0, un único cluster **10 de 10** (§9). Las réplicas de un `StatefulSet` comparten plantilla y el chart no lo resuelve hoy, así que decide un init container por el nombre del pod.

**Por qué la marca.** Si el pod 0 perdiera su volumen más adelante y volviera a ver el bloque, inicializaría un segundo cluster en vez de unirse al que existe (probado). Con la marca no lo ve, y se une solo.

**Por qué esperar a los votos.** Las réplicas nuevas entran sin voto y tardan unos 14 s en obtenerlo. Hasta entonces, perder el pod 0 deja el cluster sin quórum.

### 4.3 La recuperación es el mismo camino

![Recuperación](diagrams/06-recovery.svg)

Fuente: [`diagrams/06-recovery.mmd`](diagrams/06-recovery.mmd)

Un cluster nuevo no tiene marca, así que arranca como la primera vez. La única diferencia es que hay un snapshot y se restaura.

| Se pierde… | Qué ocurre | Pérdida |
|---|---|---|
| Un pod o un nodo | Reinicia y se desella solo | Ninguna |
| Un volumen | El pod se une vacío y Raft le copia los datos | Ninguna |
| El cluster entero | Redespliegue: autoinicialización y restauración | Hasta 1 h de cambios |
| Acceso a la clave: desactivada o con el borrado programado | Los pods en marcha siguen. Se cancela el borrado y se reactiva, avisados por la alerta, y los pods sellados se abren solos | Ninguna |
| La clave KMS, vencido el plazo | **No hay vuelta atrás** (§3.4). Mientras quede un pod en marcha se pueden sacar los secretos | Todo, si OpenBao se para; con el nivel 3 de §6.2, lo cambiado desde la última exportación |
| La cuenta | **No se recupera** con el nivel base: clave y snapshots estaban en ella | Todo; con los niveles 2 o 3 de §6.2, lo cambiado desde la última copia |
| La autenticación, por un error **dentro** de OpenBao: una política, un rol o su configuración | `openbao-restore` crea una instancia nueva y restaura en ella un snapshot anterior al error. Decidir volver atrás y a qué momento es de una persona; la ejecución, no | Lo cambiado desde entonces |
| La autenticación, por un error **fuera**: `TokenReview`, el permiso `system:auth-delegator`, la API de Kubernetes | Se corrige en Kubernetes con un `deploy`. **No se restaura**: OpenBao conserva sus datos y vuelve a admitir a todos | Ninguna |

**Se restaura siempre en una instancia nueva, nunca en la averiada.** Restaurar exige un token, y si la autenticación está rota no hay forma de obtenerlo. En la nueva lo da la autoinicialización:

1. El workflow comprueba primero `TokenReview` con la cuenta de OpenBao. Si falla, el error está fuera: se detiene sin tocar nada.
2. **Antes** de crear la instancia escribe la marca `restoring`, un `ConfigMap`, y una `NetworkPolicy` que cierra la entrada a sus pods. Mientras existan, ni un `deploy` ni el `CronJob` de snapshots hacen nada, y solo entran las otras réplicas, que se unen por esa red, y los `Job` de este workflow. Si no, ESO leería los valores antiguos y taparía con ellos los `Secret` que hoy funcionan. Después crea la instancia con volúmenes nuevos, y conserva los antiguos hasta el final. Lleva **los mismos dispositivos de auditoría** que cuando se tomó el snapshot: si difieren, OpenBao no llega a arrancar con lo restaurado (§9).
3. El `Job` de restauración entra y restaura. OpenBao responde **antes** de aplicar el snapshot. Este **sustituye** también la autenticación, las políticas y los tokens, incluidos los que acaba de crear la autoinicialización, así que el `Job` sabe que ha terminado cuando su propio token recibe un `403`. Antes de restaurar comprueba que esa misma consulta le da `200`, y después espera a las tres réplicas: las que no son la activa tardan unos segundos más (§9).
4. El `Job` de configuración entra, ya con lo restaurado. Revoca todos los tokens que venían en el snapshot, vuelve a entrar y aplica lo que hay en Git. Si no puede, falla y avisa, y se elige otro snapshot.
5. Se renuevan las credenciales que cambiaron después del snapshot. Solo entonces se borran la `NetworkPolicy` y `restoring`, se escribe la marca de inicializado y vuelven a entrar los clientes.

**Las credenciales rotadas después del snapshot.** Git recupera la configuración, no los valores: vuelve la contraseña antigua, y el destino ya tiene la nueva (ROB19).

| Cuándo | Qué se hace |
|---|---|
| Al rotar | Se toma un snapshot justo después. Si el destino admite dos credenciales, la antigua no se retira hasta que ese snapshot está en el bucket |
| Al crear o rotar una clave de `transit` | Snapshot **antes** de usar la versión nueva. Lo cifrado con una versión que se pierde no se puede descifrar |
| Al restaurar, para saber cuáles son | El registro de auditoría, que está fuera de la instancia: da la ruta de cada escritura posterior, y la versión si guardó un valor. Los textos salen en HMAC, pero **los números y los booleanos, en claro**: todo secreto se guarda como texto. Los metadatos restaurados no sirven: solo llegan hasta el snapshot (§9) |
| Al restaurar, para arreglarlas | Las generadas se rotan otra vez, con el acceso de administración del destino. Las que entregó el cliente las tiene que volver a entregar |

**Por qué se revocan los tokens.** El snapshot trae de vuelta los que valían cuando se tomó, **también los revocados después** (§9). Uno filtrado y ya anulado volvería a servir hasta caducar. Se revocan por el prefijo de login de cada método, que pide `sudo`; ESO y las aplicaciones vuelven a entrar con su cuenta (ROB18).

**Nadie conserva el permiso de restaurar.** Quien pudiera usarlo podría devolver el almacén a un estado antiguo o vaciarlo. El rol solo lo crea la autoinicialización, y el `Job` de configuración lo borra, también después de restaurar: un snapshot tomado antes de borrarlo lo trae de vuelta (§9). Su cuenta, `<env>-openbao-restore-<tenant>`, existe mientras dura la restauración: se crea, se usa y se borra, también si falla. Ningún controlador puede emitir un token para ella: Gatekeeper rechaza el RBAC que lo permita, y el de ESO nombra otras cuentas (§5.1).

**Para que un snapshot no deje fuera a todos**, la configuración del método `kubernetes` no guarda nada propio de un cluster. No fija `kubernetes_ca_cert`, `token_reviewer_jwt` ni `issuer`: OpenBao usa entonces la CA y el token de su propio pod, que vuelve a leer periódicamente, y no valida el emisor. La dirección es siempre `https://kubernetes.default.svc`. G1 rechaza una configuración que fije cualquiera de los tres (DOB25).

Otras tres protecciones, porque restaurar solo también puede salir mal:

- El `CronJob` de snapshots **no se ejecuta sin la marca**: un cluster vacío nunca publica un snapshot que tape al bueno.
- Se restaura sin `-force`, que no hace falta porque la clave KMS es la misma: lo que se comprueba es la clave del sello, y no el llavero interno, que en la instancia nueva es otro (§9). OpenBao rechaza entonces un snapshot cifrado con otra clave, y el despliegue falla en vez de quedar sellado.
- Si hay snapshots pero ninguno se puede restaurar, el `Job` falla y avisa. Nunca sigue con un OpenBao vacío, que generaría contraseñas nuevas para aplicaciones que ya tienen otras.

### 4.4 Sin recovery keys

**El primer despliegue no devuelve ninguna.** Con un KMS, `bao operator init` devolvería recovery keys y un token root; la autoinicialización no genera las primeras y revoca el segundo. No hay nada que guardar ni nadie que pueda leerlas, en ningún tenant, tampoco en `main` (DOB8).

| Pregunta | Respuesta |
|---|---|
| Para qué sirven | Autorizan operaciones: generar un token root, rotar la clave de desellado o migrar de seal |
| Para qué no | **No desellan ni abren un snapshot**: no sustituyen a la clave KMS. Por defecto, generar un token root con ellas exige además un token válido |
| Qué las sustituye | Lo normal lo hace el `Job` de configuración; una autenticación rota se resuelve restaurando en una instancia nueva (§4.3) |
| Qué se pierde sin ellas | La última salida si **ningún** snapshot deja entrar. Con ellas se podría: con `disable_unauthed_generate_root_endpoints = false` en el listener, un cambio que llega por Git, se genera un token root sin tener otro. Aquí ese caso se evita, no se rescata (§4.3) |
| Tras restaurar un snapshot | Valen las que existían cuando se tomó, y las de la instancia nueva se rechazan (§9). Aquí, ninguna |

**Se pueden generar más tarde sin parar nada**, con una identidad con permiso sobre `sys/rotate/recovery`. Hay tres casos:

| Caso | Cómo |
|---|---|
| Mudanza (§3.6) | El workflow las genera para la ocasión y las descarta al final |
| Un tenant quiere esa última salida, sin personas | El `Job` las genera al desplegar y las guarda en el gestor de secretos de la misma cuenta; solo las lee `openbao-restore`. Precio: quien las lea y pueda desplegar tiene root en ese tenant |
| Un tenant la quiere en manos de personas, o una auditoría lo exige | El `Job` las genera cifradas con las claves públicas PGP de los custodios, un juego distinto por tenant, y nadie ve un fragmento en claro. Generarlas es automático; **custodiarlas es cosa de personas**, la excepción a petición del cliente que admite DOB14 |

**Por defecto no hay; un tenant las tiene si el cliente las pide** (DOB8).

### 4.5 La configuración posterior

| Opción | En contra | Veredicto |
|---|---|---|
| **`Job` en el cluster** que aplica desde Git, con su `ServiceAccount` | Un reconciliador que mantener | **Recomendada** (DOB7): mismo patrón que `keycloak-config`, sin exponer OpenBao al pipeline |
| Proveedor de OpenTofu | Necesita llegar a OpenBao **en el plan**, y OpenBao no existe todavía en el primero: rompe la preview, como `kubernetes_manifest` (`CLAUDE.md`) | No |

**La identidad de ese `Job` equivale a root, en el OpenBao de su tenant y en ningún otro.** Quien escribe políticas puede concederse cualquiera. Se acota con token de minutos, que revoca al terminar; una cuenta que existe solo mientras corre, como la de restauración; un namespace donde solo despliega la plataforma y una alerta por cada uso fuera de un despliegue.

**Es el único reconciliador.** El mismo `Job` hace la configuración inicial y la de cada despliegue. El de restauración es aparte, no configura nada y solo corre en una instancia nueva. Si una instalación ya tiene un reconciliador para OpenBao, se usa ese y no este: nunca dos escribiendo a la vez.

**El `Job` no puede cambiar su propio acceso.** Su política le niega su rol, su política y la configuración del método `kubernetes`. Comprobar el acceso después de cambiarlo no basta: OpenBao evalúa las políticas en cada petición, así que un `Job` que recorta la suya pierde al momento el permiso para deshacerlo (§9). Eso evita errores, no a un atacante: quien puede crear una política y un rol nuevos puede ampliarse los permisos con ellos, y por eso su identidad sigue contando como root.

**Quién cambia entonces ese acceso.** Un segundo rol, `openbao-access`, que solo escribe esas tres cosas y no puede tocarse a sí mismo. Lo usa un `Job` aparte, antes del de configuración y solo si cambian en Git, con una cuenta que existe mientras corre, como la de restauración. Comprueba que el `Job` de configuración puede entrar; si no, deja lo que había, con un token cuyos permisos no dependen de lo que ha cambiado. **No se puede hacer recreando la instancia y restaurando**: el snapshot devuelve el rol, la política y la configuración antiguos (§9).

Es un cambio raro. Dar de alta un servicio solo crea su rol y su política, y rotar la CA o el emisor del cluster no cambia nada en OpenBao. Hace falta al usar un motor o un método de autenticación que la política del `Job` no cubra.

### 4.6 Qué hace cada workflow

| Workflow | Disparador | Identidad | Qué hace con la clave |
|---|---|---|---|
| `deploy` | Merge en `main` | `tf-apply-<env>` | La crea si no existe. No puede usarla ni borrarla |
| `openbao-restore` | A petición, con el tenant y el snapshot elegidos | `tf-apply-<env>` | Nada |
| `openbao-upgrade` | Merge de una versión nueva | `tf-apply-<env>` | Nada |

Los dos opcionales, la mudanza (§3.6) y la exportación (§6.2), se añaden solo a quien los necesite, con su propia identidad.

Ninguna identidad de la pipeline tiene permiso para descifrar con la clave ni para leer los snapshots. **Lo que sí puede `tf-apply-<env>` es desplegar en los namespaces `openbao-<tenant>`**, y quien despliega ahí puede ejecutar un pod con la identidad de OpenBao. Por eso solo se federa desde `main`, con revisión, y su uso fuera de un despliegue se alerta.

---

## 5. Conexión de los servicios

### 5.1 Cómo se conecta ESO, paso a paso

![ESO lee un secreto de OpenBao](diagrams/07-eso-flow.svg)

Fuente: [`diagrams/07-eso-flow.mmd`](diagrams/07-eso-flow.mmd)

**ESO es de system y es uno para todo el entorno.** Lo que separa a los tenants no es el controlador, sino la identidad con la que pide cada secreto. Su permiso de emitir tokens es un RBAC propio, más estrecho que el del chart: solo para las cuentas `<env>-eso-*`, nombradas una a una **(VOB4)**. Así no puede hacerse pasar por el `Job` de configuración, el reconciliador de Keycloak ni una aplicación con Agent o API.

**ESO no tiene acceso propio a OpenBao.** Actúa cada vez con la identidad del servicio que pide el secreto, igual que hoy con el gestor de la cloud.

| Paso | Qué pasa | Qué lo limita |
|---|---|---|
| 1 | ESO ve un `ExternalSecret` en el namespace `keycloak` y su `SecretStore` | Un `SecretStore` solo puede usar cuentas de su propio namespace |
| 2 | Pide a Kubernetes un token de `<env>-eso-keycloak`, de vida corta y con audiencia `openbao-main` | Ese token no sirve ante ningún otro servicio, ni en el OpenBao de otro tenant |
| 3 | Lo presenta en `auth/kubernetes/login` con el rol `eso-keycloak` | TLS con la CA interna |
| 4 | OpenBao lo valida con la API de Kubernetes (`TokenReview`) y compara cuenta, namespace y audiencia con el rol | Tienen que coincidir exactamente |
| 5 | Devuelve un token de OpenBao de 10 min con la política `eso-keycloak` | Solo lectura de las rutas de Keycloak |
| 6 | ESO lee `kv/keycloak/admin` y crea el `Secret` en `keycloak` | Cualquier otra ruta responde `403` |

```yaml
# Ilustrativo — lo emite el generador, no se escribe a mano
apiVersion: external-secrets.io/v1
kind: SecretStore
metadata: { name: openbao, namespace: keycloak }
spec:
  provider:
    vault:                      # compatible con OpenBao
      server: https://openbao.openbao-main.svc:8200
      path: kv
      version: v2
      caProvider: { type: ConfigMap, name: internal-ca-bundle, key: ca.crt }
      auth:
        kubernetes:
          mountPath: kubernetes
          role: eso-keycloak
          serviceAccountRef:
            name: <env>-eso-keycloak
            audiences: [openbao-main]
```

```hcl
# Ilustrativo — política eso-keycloak
path "kv/data/keycloak/admin"      { capabilities = ["read"] }
path "kv/data/keycloak/entra-cert" { capabilities = ["read"] }
```

El ejemplo es Keycloak, que es del tenant `main`. Para una aplicación de otro tenant es igual, con `openbao-<tenant>` en la dirección y en la audiencia. **Un namespace pertenece a un solo tenant**: si dos tenants usan Kafka, cada uno tiene su `kafka-<tenant>`.

El namespace tiene así dos `SecretStore`: `gcpsm` (o el de su cloud) para lo de infraestructura y `openbao` para lo de la aplicación. Se usa el proveedor `vault` de ESO, estable; el propio de OpenBao sigue en alfa (DOB11, VOB4).

### 5.2 Las otras formas de conectarse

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

**Qué opción para cada servicio:**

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

### 5.3 Con qué identidad

| Método | Cómo | Veredicto |
|---|---|---|
| **`kubernetes`** | El cliente presenta el token de su `ServiceAccount` y OpenBao lo valida contra la API con `TokenReview`. Borrar el pod o la cuenta invalida el token | **Recomendado dentro del cluster** (DOB9). El `ServiceAccount` de OpenBao necesita `system:auth-delegator` |
| `jwt` | OpenBao verifica la firma con las claves públicas del emisor | Para lo externo: CI, otro cluster. No detecta una revocación: TTL cortos |
| `oidc` | La persona entra con el IdP corporativo | Solo para personas (§5.4) |
| Identidad de la cloud | IAM de cada proveedor | No: una configuración por cloud |
| AppRole | Un identificador y un secreto | No: el secreto que da acceso a los secretos hay que guardarlo en algún sitio |

### 5.4 Permisos por servicio

**La regla: una identidad, un rol y una política por servicio y por uso.** OpenBao deniega todo lo que no está en la política. Las rutas son `kv/<dueño>/<secreto>`; el dueño es el servicio que declara el secreto. El tenant no aparece en la ruta, porque cada uno tiene su propio OpenBao.

| Servicio | OpenBao | Identidad (`namespace` / `ServiceAccount`) | Vía | Puede leer | Nada más, en particular |
|---|---|---|---|---|---|
| Keycloak | `main` | `keycloak` / `<env>-eso-keycloak` | ESO | `kv/keycloak/admin`, `kv/keycloak/entra-cert` | No lee los client secrets de otros |
| Reconciliador de Keycloak, uno por tenant | `main` | `keycloak` / `<env>-keycloak-config-<tenant>` | Agent | `kv/keycloak/config-<tenant>`: administra **el realm de ese tenant** y ningún otro | No lee el admin de arranque ni la credencial de otro realm |
| El mismo | El de su tenant | La misma | Agent | `kv/<consumidor>/oidc` de cada consumidor que lo declara, y las claves de firma del realm, `kv/realm/signing` | No lee nada más de ese tenant, ni entra en el de otro |
| Grafana | `main` | `monitoring` / `<env>-eso-grafana` | ESO | `kv/grafana/admin`, `kv/grafana/oidc` | No lee las credenciales de las alertas, que están en el gestor de la cloud |
| SonarQube | Su tenant | `sonarqube` / `<env>-eso-sonarqube` | ESO | `kv/sonarqube/admin`, `kv/sonarqube/encryption-key` | — |
| Servidor de Kafka | Su tenant | `kafka-<tenant>` / `<env>-eso-kafka` | ESO | `kv/<cliente>/kafka` de cada cliente que lo declara | No lee otros secretos de ese cliente |
| Cliente de Kafka | Su tenant | El suyo / `<env>-eso-<app>` | ESO | `kv/<app>/kafka` | No lee la contraseña de otro cliente |
| Aplicación propia con PostgreSQL | Su tenant | El suyo / el de la propia aplicación | Agent | `database/creds/<app>`: un usuario temporal suyo | No puede pedir el usuario de otra |
| Aplicación que cifra | Su tenant | El suyo / el de la propia aplicación | API | Nada. **Usa** `transit/encrypt/<app>` y `transit/decrypt/<app>` | No puede leer ni exportar la clave |
| Repositorio de CI | Su tenant | `jwt`: repositorio y rama exactos | API | `kv/ci/<repositorio>/<secreto>`, los que declara | No lee secretos de aplicaciones |

El operador de Kafka no aparece: no necesita ningún secreto de OpenBao. Sí puede leer los `Secret` de los namespaces de Kafka que vigila (ROB16).

**Un realm por tenant (DOB24).** El Keycloak es común; las aplicaciones, los clientes y las claves de firma de cada tenant van en su realm. Las de system, como Grafana, usan el realm `main`. Un token emitido para un tenant no vale en las aplicaciones de otro.

| Quién administra | Hasta dónde llega |
|---|---|
| El realm de un tenant, con el rol `realm-admin` de ese realm | Solo su realm |
| El realm `main` | Solo el realm `main`, **si no es el `master` de Keycloak** |
| El realm `master` | **Todos los realms.** Es como los administra Keycloak |

Por eso `main` se crea como un realm propio, distinto de `master`. En `master` queda solo el admin de emergencia: ninguna aplicación ni ningún usuario habitual, y la consola no se publica. Cada reconciliador entra con una cuenta de su realm, no de `master`. El de un realm nuevo se crea una vez, con el admin de emergencia, en un `Job` del despliegue de Keycloak.

El nombre del realm sale en URLs públicas, así que lleva un identificador neutro y no el nombre del tenant, como ya se hace con el entorno.

**Las identidades de la plataforma y las personas**, en cada OpenBao:

| Quién | Permiso | Cómo se acota |
|---|---|---|
| `Job` de configuración | Motores, políticas, roles y creación de secretos. **Equivale a root** (§4.5) | Sobre `kv`, solo `create`: un error no sobrescribe un secreto que ya existe (§9). Token de minutos, namespace cerrado, alerta por uso fuera de un despliegue |
| `Job` de acceso | El rol y la política del `Job` de configuración, y la configuración del método `kubernetes`. Nada más, ni lo suyo | Corre solo si cambian en Git; la cuenta se borra al terminar. También equivale a root: decide lo que puede el otro (§4.5) |
| `Job` de restauración | Restaurar un snapshot, y nada más | Solo en una instancia nueva; la cuenta y el rol se borran al terminar (§4.3) |
| `CronJob` de snapshots | Leer `sys/storage/raft/snapshot` | Nada en `kv`. El snapshot sale cifrado |
| `Job` de rotación de una aplicación | Escribir **una** ruta, la del secreto que rota | Es el único escritor aparte del `Job` de configuración |
| `Job` de exportación, solo con el nivel 3 de §6.2 | Leer todos los valores de su tenant | Un namespace cerrado; solo escribe cifrado; alerta por uso fuera de horario |
| Prometheus | Leer `sys/metrics` | Nada en `kv` |
| SRE de guardia | Leer `kv/keycloak/admin` y los demás admin de emergencia | OIDC contra el IdP corporativo, **no contra Keycloak**, que sería un ciclo; pertenencia temporal a un grupo por tenant; alerta en cada lectura |
| Administrador de la plataforma | Estado, montajes y nombres de los secretos | **No lee valores.** Los permisos cambian en Git, no en la consola |

**Reglas comunes a los roles de los servicios:**

| Regla | Por qué |
|---|---|
| `ServiceAccount` y namespace **exactos**, sin comodines | Es el equivalente del `sub` exacto en OIDC (R12) |
| La política enumera rutas; nada de `kv/data/*` | Un servicio nuevo no hereda el acceso a lo que ya había |
| Solo `read`. Ni `list`, ni escritura, ni `kv/metadata` | Un consumidor no descubre qué más existe ni borra versiones |
| Audiencia `openbao-<tenant>` | Un token robado a otro servicio o a otro tenant no sirve aquí, ni al revés |
| TTL de 10 min para ESO, 1 h para Agent y API | Limita lo que vale un token filtrado |
| Tokens de tipo `service`, nunca `batch`. Se fija con `token_type = "service"` **en el método de login**, no en cada rol | Un token `batch` no se puede revocar: tras restaurar seguiría valiendo hasta caducar. El valor del método manda sobre el del rol, así que un rol mal escrito no puede cambiarlo (§9) |
| Al fallar la renovación, volver a entrar | OpenBao vuelve a comprobar el token de Kubernetes **con el que se entró**, y no el actual del pod: cuando ese deja de valer, renovar da `403` (§9). Agent vuelve a entrar solo; una aplicación que usa la API tiene que hacerlo |

### 5.5 Quién declara los permisos

El servicio dice en su manifiesto qué secretos tiene y quién más los lee. Nadie escribe una política a mano:

```yaml
# Ilustrativo — manifiesto de una aplicación de un tenant
app_secrets:
  - name: admin
    generate: password
  - name: oidc
    generate: password
    readers: [keycloak-config]   # el reconciliador de su tenant: lectura cruzada, visible en el PR
```

| Del manifiesto sale… | Dónde |
|---|---|
| El secreto generado, si no existe | OpenBao, por el `Job` de configuración |
| El rol y la política del servicio, y la línea que se añade a la de cada lector | OpenBao, por el `Job` de configuración |
| `ServiceAccount`, `SecretStore`, `ExternalSecret` y `NetworkPolicy` | El namespace del servicio |

**La lectura cruzada la concede el dueño del secreto, no quien quiere leerlo.** Así, el cambio aparece en el PR de quien asume el riesgo.

**Nunca vale entre tenants.** El único lector de fuera que se admite es el reconciliador de Keycloak de ese tenant, que es de system. Un `readers` que nombre un servicio de otro tenant no es un permiso que se pueda conceder: es un error. Lo impiden cuatro controles:

| Entre tenants | Qué lo impide |
|---|---|
| Declararlo | G1 rechaza un lector de otro tenant |
| Apuntar a otro OpenBao | Gatekeeper rechaza un `SecretStore` cuyo servidor no es el del tenant de su namespace |
| Llegar por red | La `NetworkPolicy` de `openbao-<tenant>` solo admite namespaces de ese tenant, su reconciliador y la plataforma. ESO llega a todos: ante él, este control no separa |
| Autenticarse | El token lleva la audiencia de su tenant, y en el otro OpenBao no hay un rol para él |

Los controles, en conjunto:

| Control | Dónde | Qué rechaza |
|---|---|---|
| Rol y política | OpenBao | Todo lo no declarado. **Es la barrera real** |
| G1, sobre los manifiestos | CI | Comodines, un lector que no existe o es de otro tenant, dos servicios con la misma identidad, una ruta ajena sin `readers` |
| Gatekeeper | Admisión | Un `SecretStore` que apunta al OpenBao de otro tenant, incluido el de `main`, con el rol de otro namespace o con una credencial fija. Compara con la etiqueta de tenant del namespace, que pone el generador |
| `NetworkPolicy` | Red | El puerto 8200 desde cualquier pod que no sea ESO, un consumidor de ese tenant con Agent o API, su reconciliador o la plataforma |

**Lo que se acepta al compartir.** Los tenants no se leen entre sí, pero las piezas de system sí tocan credenciales de todos. Quien comprometa una de ellas llega a varios tenants:

| Pieza de system | A qué llega si se compromete | Qué lo reduce |
|---|---|---|
| Controlador de ESO | Todo lo que leen por ESO los servicios de **todos los tenants** | Solo puede usar las cuentas `<env>-eso-*`; tokens de 10 min; lo más sensible, por Agent o API, que no pasan por él |
| Keycloak | Entrar en las aplicaciones de todos: guarda los client secrets y firma los tokens | Un realm por tenant, sin consola pública y con `master` solo para la emergencia. Las aplicaciones propias pueden no tener client secret: desde Keycloak 26.6 se identifican con el token de su `ServiceAccount` |
| Operador de Kafka | Los `Secret` de los namespaces de Kafka que vigila | RBAC solo en esos namespaces, donde no corre ninguna aplicación |

Un controlador de ESO por tenant cerraría la primera fila. No se elige porque ESO es de system; queda como opción para un tenant que lo exija (DOB21).

---

## 6. Operación

### 6.1 Dependencias y ciclos

| OpenBao necesita | De dónde sale | Ciclo |
|---|---|---|
| La clave de desellado | KMS de la cuenta, con la identidad de workload del pod | No: el KMS no depende de OpenBao |
| Certificado TLS | `cert-manager` y la CA interna | No, mientras la CA no se mueva al motor `pki` de OpenBao |
| Imagen | Registro de la plataforma, con la identidad del nodo | No |
| Monitorización | La declara el arquetipo de monitorización (`external-secrets-qa` §9.1) | No: sus receptores están en el gestor de la cloud (§1.1) |

### 6.2 Backup

**El backup son dos cosas: el snapshot y la clave KMS que lo abre.** El snapshot sale ya cifrado; copiarlo sin poder usar la clave no sirve de nada.

| Aspecto del snapshot | Diseño |
|---|---|
| Qué | Snapshot de Raft cada hora: se pierde 1 h de cambios como máximo |
| Cómo | `CronJob` con un rol que solo lee `sys/storage/raft/snapshot`, y `rclone`, que habla con los tres almacenes de objetos con identidad de workload **(VOB5)**. El agente del chart solo documenta S3 con claves estáticas (DOB12) |
| Dónde | Un bucket por tenant de cada entorno, en la misma cuenta, con versionado y retención bloqueada |
| Quién lo lee | El `Job` de restauración. Ni esa identidad ni la del `CronJob` pueden usar la clave KMS |
| Retención | La que fije el cliente. Ninguna versión de la clave se destruye (§3.5), así que cualquier snapshot conservado se puede abrir |

**De qué protege, según lo que pida el cliente:**

| Nivel | Qué añade | De qué protege además | Lo que cuesta |
|---|---|---|---|
| **1 · Base** | Clave y snapshots en la cuenta del cliente | Pérdida de pods, volúmenes, cluster o datos, y borrado accidental de la clave dentro del plazo | Nada más |
| **2 · Otra cuenta** (opcional) | La clave KMS y una copia de los snapshots en **otra cuenta del mismo cliente** | Pérdida de la cuenta donde corre OpenBao | Cada arranque de un pod depende de las dos cuentas, y el permiso sobre la clave cruza de una a otra |
| **3 · Exportación** (opcional) | Un `Job` programado exporta los secretos cifrados con una clave pública, una por tenant. El cliente guarda la privada fuera de esa cuenta | Pérdida de la clave KMS, de la cuenta o de la cloud entera | Una identidad que lee todos los valores del tenant, un segundo formato que restaurar, y las claves de `transit` se quedan fuera salvo que se marquen como exportables, que las debilita |

**Recomendación: nivel 1**, y el 3 si el cliente exige sobrevivir a la pérdida de la clave o cambiar de cloud (DOB19). El nivel 2 no protege de perder la propia clave: solo la separa de la cuenta donde corre OpenBao. En el nivel 3, custodiar la clave privada es cosa del cliente, fuera de la pipeline.

**Opción futura: el sello de emergencia.** Una propuesta de OpenBao (*Emergency Seal*) añade al sello KMS un segundo sello Shamir, independiente: unas personas con fragmentos de una clave podrían desellar cuando el KMS no responde. **Es un RFC, no una función de la 2.7.4**, y su implementación es un [borrador en curso](https://github.com/openbao/openbao/pull/4410), sin versión prevista.

| Aspecto | Valoración |
|---|---|
| Qué resolvería | Un KMS caído al reiniciar, que hoy deja OpenBao sellado (ROB10). Por diseño debería servir también si la clave se borra (ROB1), pero el RFC no lo dice, ni habla de restaurar snapshots |
| Frente al nivel 3 | Ningún `Job` lee todos los valores, no hay segundo formato y las claves de `transit` van incluidas. A cambio, no se ha demostrado que sirva para cambiar de cloud |
| Seguridad | Otro camino para abrir el almacén: comprometer cualquiera de los dos sellos basta |
| Rotación | La de la clave raíz queda bloqueada mientras el KMS no esté disponible |
| Custodia | Los fragmentos los guardan y los usan personas, un juego por tenant y sin compartir. Solo si el cliente lo pide (DOB14) |

**Recomendación:** no diseñar contando con él. Cuando se publique, preferirlo al nivel 3 si el cliente pide esa custodia (DOB22).

**Varios KMS a la vez: Seal HA.** OpenBao 2.7.4 no lo tiene; su equivalente (*Parallel Unseal*) es otro RFC sin versión. Si el cliente lo exige hoy, la vía es Vault Enterprise, 1.16 o posterior, y paga la licencia (DOB26).

| Aspecto | Valoración |
|---|---|
| Qué resuelve | Vault arranca con cualquiera de sus dos o tres KMS, así que uno caído no lo deja sellado (ROB10) |
| Qué no admite | Sellos Shamir: no sirve para que lo abran personas |
| Qué no aclara su documentación | Si el segundo KMS basta cuando la clave del primero se pierde para siempre, ni si abre los snapshots. Hay que comprobarlo antes de ofrecerlo como backup de la clave |
| Qué cambia | El producto entero de ese tenant. Este diseño parte de la autoinicialización de OpenBao (§4.1): el arranque y la recuperación se rediseñan para Vault |

**Lo que se acepta.** El diseño no incluye una prueba periódica de restauración: que un snapshot se puede restaurar se comprueba una vez al implementar (VOB2) y cuando se usa. **Hasta entonces, el único remedio si nadie puede entrar es un procedimiento sin probar** (ROB13).

### 6.3 Upgrades

El workflow toma un snapshot, aplica el chart (que no reinicia nada), borra las réplicas en espera de una en una esperando a que cada una se deselle y se una, y borra la activa la última. Si una no vuelve, se detiene con el quórum intacto. No hay vuelta atrás garantizada: volver a la versión anterior es restaurar el snapshot. OpenBao publica parches de seguridad casi cada mes, y cada tenant se actualiza por separado: un fallo se detiene en el primero.

### 6.4 Auditoría y alertas

**Si ningún dispositivo de auditoría puede escribir, OpenBao deja de responder.** Es deliberado. Se declaran dos en la configuración: salida estándar, que recoge el agente de logs, y un fichero en su propio volumen.

Cada alerta lleva el tenant y el entorno:

| Alerta | Umbral |
|---|---|
| Pod sellado | > 2 min |
| Sin nodo activo, o quórum sin margen (2 de 3) | > 1 min / > 10 min |
| Réplicas con distinto identificador de cluster | Cualquiera |
| Volumen de auditoría o de datos | > 80 % |
| Último snapshot correcto | > 2 h |
| Borrado o desactivación de la clave KMS o de una de sus versiones | Cualquiera, inmediata: hay un plazo para cancelarlo |
| Uso de la clave KMS por una identidad no prevista | Cualquiera, desde los logs de la cloud |
| Fallo de la comprobación periódica del KMS que hace OpenBao | > 10 min |
| Lectura de un admin de emergencia, o `403` repetidos de un mismo servicio | Cualquiera / > 5 en 10 min |
| Uso de la identidad del `Job` fuera de un despliegue | Cualquiera |

---

## 7. Lo que cambia por cloud

| Pieza | GKE | EKS | AKS |
|---|---|---|---|
| KMS y plugin | Cloud KMS, `gcpckms` | KMS, `awskms` | Key Vault, `azurekeyvault` |
| Identidad del pod (KMS y snapshots) | Workload Identity Federation | Pod Identity o IRSA | Workload Identity |
| Disco | `pd-ssd` / `hyperdisk-balanced` | `gp3` | Premium SSD |
| Destino de snapshots | Cloud Storage | S3 | Blob Storage |

Cambian el bloque `seal`, la clave y la infraestructura de alrededor. **La imagen, el chart, la inicialización, los permisos y la conexión de los servicios son los mismos.**

Los `ServiceAccount` con permisos en la cloud llevan el prefijo del entorno (`<env>-openbao-<tenant>`, `<env>-openbao-snapshot-<tenant>`), porque en GKE el pool es uno por proyecto (R54).

---

## 8. Encaje en el modelo de arquetipos

| Aspecto | Propuesta |
|---|---|
| Capability | **`app-secrets`** 1.0.0 (nueva), junto a `secrets`, que no cambia. Son dos, porque un entorno usa las dos a la vez y cada capability tiene un solo proveedor |
| Arquetipo | `app-secrets-openbao`, capa 3. Requiere `certs` y `policy`. Quien se conecta por ESO requiere además `secrets` con el trait `eso` |
| Instancias | Un proveedor por entorno, como en toda capability, con **una instancia por tenant**; la de `main` sirve también a system. El consumidor usa la de su tenant: no elige |
| Salidas | `address`, `audience`, `auth_mount`, `kv_mount`, `ca_ref`, por tenant |
| Consumidores | Quien tenga secretos de aplicación requiere `app-secrets` y los declara en su manifiesto, generados o no |
| KMS | La clave de cada OpenBao vive en la cuenta del entorno, no en la landing zone, donde está el resto de claves: es del cliente y se protege con los datos que abre. Es una excepción que hay que recoger en `landing-zone-qa` |
| Gatekeeper | La regla de forma del `SecretStore` admite dos: el del gestor de la cloud y el del OpenBao del tenant del namespace. Ninguna excepción: el reconciliador entra con Agent, no con un `SecretStore` |
| D1 de `sonarqube-qa` (ESO y Secret Manager, sin OpenBao en `qa`) | Se mantiene para los secretos de infraestructura. Para los de aplicación, la sustituye esta propuesta cuando `qa` enlace `app-secrets` |

Cambios en otros documentos, pendientes de VOB1 y VOB2:

| Documento | Cambio |
|---|---|
| `registry/capabilities.yaml`, `registry/labels.yaml` y los esquemas | Capability `app-secrets` y una etiqueta de tenant, que hoy no existe |
| `archetype-model.md` | Cómo declara un binding los tenants de su entorno, cómo se elige la instancia de un proveedor por el tenant del consumidor, y qué arquetipos son de system, en `main` |
| `keycloak-qa` §5.4, §6.5 y §7 | Un realm y un reconciliador por tenant, en lugar de uno para todos. `-admin` y `-config-cli` pasan al OpenBao de `main`; `-realm-signing` y los client secrets OIDC, al del tenant de cada realm. El reconciliador deja de entrar por `master`. `-db` se queda en Secret Manager |
| `kafka-qa` | El operador se separa del servidor: el operador es de system y vigila los namespaces `kafka-<tenant>`, con un servidor por tenant |
| `sonarqube-qa`, `kafka-qa`, `monitoring-qa` | Sus secretos de aplicación, según §1.1 |
| `external-secrets-qa` §11.2 | El RBAC de tokens limitado a las cuentas `<env>-eso-*`, y el segundo `SecretStore` admitido, con las comprobaciones de §5.5 |
| `landing-zone-qa` | La excepción de la clave KMS y el rol de `tf-apply-<env>`, que crea claves y no las destruye |

---

## 9. Lo que ya se ha probado

Con el binario oficial de OpenBao 2.7.4, tres procesos con Raft en una máquina, sin Kubernetes ni TLS y con `userpass` en lugar del método `kubernetes`, salvo donde se indica. Prueba el comportamiento de OpenBao, no el del chart ni el de una cloud.

**Con el plugin oficial `kms-aws` 0.1.0 y un KMS simulado**, que imita lo que AWS documenta: texto cifrado ligado a la clave, rotación con varios materiales y material importado. Las dos pruebas con material importado, la de otra clave del mismo material y la de reimportarlo, no se aplican a una clave generada; el resto vale igual:

| Prueba | Resultado |
|---|---|
| Autoinicialización con el seal de KMS, y reinicio de los tres | Un cluster; se desellan solos |
| Restaurar un snapshot en un cluster nuevo con la misma clave KMS | El secreto se lee, también tras reiniciar |
| Restaurarlo con otra clave KMS del **mismo material**, con la original borrada | **Rechazado** |
| KMS caído con OpenBao en marcha | Sigue sirviendo secretos |
| Un nodo reinicia con el KMS caído | El proceso termina con error; al volver el KMS hay que arrancarlo de nuevo, que es lo que hace Kubernetes |
| Material borrado y reinicio de los tres | Quedan sellados, reintentando. Al reimportarlo se abren solos en ≈ 5 s |
| Rotar el material y llamar a `sys/rotate/root` | Arranca sin necesitar el material anterior |
| Restaurar después un snapshot anterior a la rotación | El secreto se lee |

**Con el seal estático**, para lo que no depende del seal y para la mudanza (§3.6):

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
| Generar un token root con recovery keys | Funciona, pero con la configuración por defecto pide además un token válido: sin él, `403` |

**Restauración y permisos**, con un nodo salvo donde se indica, el KMS simulado y el método `kubernetes` contra un `TokenReview` simulado:

| Prueba | Resultado |
|---|---|
| Restaurar en una instancia nueva con la misma clave KMS, sin `-force` | Correcto. Con `-force`, también |
| Lo mismo con sello Shamir, donde la instancia nueva tiene otra clave | Sin `-force`, rechazado; con `-force`, aceptado |
| Permiso mínimo | Guardar: `read` sobre `sys/storage/raft/snapshot`. Restaurar: `update` sobre la misma ruta. Ninguno pide `sudo`, tampoco `snapshot-force` |
| Rol de restauración tras restaurar | Desaparece, salvo que el snapshot sea anterior a su borrado: entonces **vuelve** |
| Cambiar la política del `Job` en la autoinicialización y restaurar | **Vuelve la antigua** |
| El `Job` recorta su propia política | Pierde el permiso al momento: `403` al deshacerlo |
| El `Job` tiene negado su rol y su política, pero puede crear otros | Crea una política y un rol nuevos, entra con ellos y **lo lee todo** |
| Renovar un token cuando el de Kubernetes con el que se entró ya no vale | `403`. El token sigue sirviendo hasta que caduca |
| Escribir en `kv` con `create` y sin `update` | Crea lo que no existe. No sobrescribe, tampoco tras un borrado lógico |
| Tokens tras restaurar | Los de la instancia nueva dejan de valer. Los que valían al tomar el snapshot vuelven, **también uno revocado después** |
| Revocarlos por el prefijo de login del método | Correcto, y pide `sudo`. Un login nuevo funciona. No alcanza a los tokens creados sin login ni a los de tipo `batch`, **ni siquiera a uno emitido después del snapshot** |
| Tipo de token fijado en el método de login y en el rol | Manda el del método: con `service`, un rol `batch` da tokens `service`; con `batch`, un rol `service` da tokens `batch` |
| Unir una réplica sin alcanzar el puerto 8201 | La petición de unión, por el 8200, sale bien, pero la réplica **queda sellada**: no recibe los datos |
| Recovery keys tras restaurar | Con las del snapshot se genera un token root; las de la instancia nueva se rechazan |
| Saber cuándo se ha aplicado el snapshot | Las peticiones esperan mientras se aplica, y después el token que lo restauró recibe `403`. Con tres nodos, ninguno mezcló datos antiguos y nuevos; los dos que no eran el activo dieron errores durante unos 5 s |
| Dispositivo de auditoría distinto del que había al tomar el snapshot | **OpenBao queda sellado, y tras reiniciar no llega a activo.** Con la configuración de entonces y un reinicio, arranca. Tienen que coincidir tipo, descripción y opciones; uno de más se añade sin problema |
| Secreto cambiado después del snapshot | Vuelve el valor antiguo, con su versión antigua: los metadatos no muestran que hubo otra. La auditoría sí da la ruta y el número de versión, con el texto en HMAC y los números en claro |
| Cifrar con una versión de `transit` posterior al snapshot | **No se puede descifrar** tras restaurar |

---

## 10. Decisiones

| # | Decisión | Estado | Elección o recomendación | Alternativa |
|---|---|---|---|---|
| DOB1 | Topología | **Cerrada** | Uno por cada par entorno/tenant, independientes, en el cluster del entorno | — |
| DOB2 | Instalación | Propuesta | Chart oficial | Operador, cuando sea GA |
| DOB3 | Almacenamiento | Propuesta | Raft integrado, 3 réplicas | PostgreSQL gestionado propio |
| DOB4 | Desellado | **Cerrado** el KMS de la cuenta del cliente; el origen de la clave, **pendiente de confirmar** | Clave generada por el KMS, una por tenant de cada entorno, con rotación automática y versiones que no se destruyen | Clave importada, si el cliente exige custodiar el material |
| DOB5 | Clave estática | **Descartada** | Solo como paso intermedio en una mudanza (§3.6), o en un cluster sin KMS | — |
| DOB6 | Inicialización | Propuesta | Declarativa, solo en el pod 0 y solo sin la marca | — |
| DOB7 | Configuración | Propuesta | `Job` en el cluster, desde Git | — |
| DOB8 | Recovery keys | **Cerrada** | Por defecto, ninguna: se evita quedar fuera (DOB25). Si el cliente las pide, por tenant: en el gestor de secretos de la cuenta o cifradas para sus custodios | — |
| DOB9 | Autenticación | Propuesta | `kubernetes` dentro, `jwt` fuera | `jwt` para todo |
| DOB10 | Entrega a los servicios | Propuesta | ESO por defecto; Agent declarado para dinámicas; API para `transit` | Driver CSI |
| DOB11 | Proveedor de ESO | Propuesta | `vault` (estable) | El propio de OpenBao, cuando salga de alfa |
| DOB12 | Snapshots | Propuesta | `CronJob` propio con `rclone` e identidad de workload | Agente del chart, solo S3 |
| DOB13 | Reparto de secretos | **Cerrada** | Aplicación en OpenBao, infraestructura en el gestor de la cloud (§1.1) | — |
| DOB14 | Intervención manual | **Cerrada** | Ninguna por defecto en la creación de la clave, el arranque, la rotación y la recuperación. Lo que se sale de la base existe solo si el cliente lo pide, y a su cargo (§2.5) | — |
| DOB15 | Dónde está la clave | **Cerrada** | En la cuenta del cliente donde corre el entorno; perder la cuenta es perder la clave | Los niveles 2 y 3 de §6.2, si el cliente los pide |
| DOB16 | Plugins de KMS | Propuesta | Dentro de la imagen, la misma para todas las clouds | Descarga OCI al arrancar: depende de un registro |
| DOB17 | Permisos | Propuesta | Una identidad, un rol y una política por servicio y por uso; rutas enumeradas, solo lectura | Una política por arquetipo con comodín |
| DOB18 | Lectura cruzada | **Cerrada** entre tenants: nunca. El resto, propuesta | La concede el dueño del secreto en su manifiesto, solo a servicios de su tenant y a su reconciliador de Keycloak | La pide el lector |
| DOB19 | Backup | Propuesta | Nivel 1 por defecto; el 3 si hay que sobrevivir a la clave o cambiar de cloud | Nivel 2 |
| DOB20 | Qué es de system y qué de cada tenant | **Cerrada** | Keycloak, ESO y el operador de Kafka, compartidos; cada servidor de Kafka, en su tenant | — |
| DOB21 | Permisos del ESO compartido | Propuesta | RBAC propio: tokens solo de las cuentas `<env>-eso-*` | Un controlador por tenant, si uno lo exige |
| DOB22 | Sello de emergencia | Propuesta, opción futura | No forma parte del diseño. Cuando se publique, preferirlo al nivel 3 si el cliente pide custodiar los fragmentos | Nivel 3 |
| DOB23 | Secretos propios de system | **Cerrada** | En el OpenBao del tenant `main` de cada entorno. En `main` también puede haber aplicaciones | — |
| DOB24 | Realms de Keycloak | **Cerrada**: uno por tenant, y las aplicaciones de system en `main`. El resto, propuesta | `main` es un realm propio, no `master`; un reconciliador por realm, con cuenta de su realm | Usar `master` como `main`: su administrador llegaría a todos los realms |
| DOB25 | Restauración | Propuesta | Siempre en una instancia nueva, con un rol y una cuenta que se borran después; autenticación sin datos del cluster; el `Job` de configuración no puede cambiar su propio acceso, que tiene un rol aparte (§4.5) | Restaurar en la averiada: imposible sin un token |
| DOB26 | Seal HA | **Cerrada** | Fuera de la base. Si el cliente lo exige, Vault Enterprise en lugar de OpenBao para ese tenant, con la licencia a su cargo | Esperar a *Parallel Unseal* en OpenBao |

---

## 11. Riesgos candidatos

| # | Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|---|
| ROB1 | **Clave KMS borrada**: OpenBao no vuelve a arrancar y los snapshots no se leen | Baja | Crítico, para un tenant | §3.4: sin permiso de borrado, `prevent_destroy`, borrado diferido y alerta inmediata; nivel 3 de §6.2 si el cliente lo pide |
| ROB2 | **Clave y snapshot en las mismas manos**: quien puede usar la clave KMS y leer un snapshot lo descifra todo | Baja | Crítico — están en la misma cuenta, así que un administrador de la cuenta puede llegar a los dos | Identidades distintas (§6.2), alerta de uso. El administrador de la cuenta es el cliente |
| ROB3 | **Dos clusters donde debía haber uno**, todos con aspecto sano | Media sin la marca | Crítico — secretos escritos donde nadie los lee | DOB6, alerta por identificador de cluster |
| ROB4 | **Restauración automática indebida**: un snapshot viejo, o ninguno, sobre aplicaciones con otras contraseñas | Baja | Alto | Las protecciones de §4.3 |
| ROB5 | **Auditoría bloqueada**: disco lleno, OpenBao deja de responder | Media | Alto | Dos dispositivos, volumen aparte, alerta |
| ROB6 | **La identidad de configuración equivale a root** | Baja | Crítico | §4.5 |
| ROB8 | **OpenBao caído impide escalar**: un pod nuevo con Agent no arranca | Media | Medio | ESO por defecto; Agent solo donde aporta |
| ROB9 | **Pérdida o cierre de la cuenta**: desaparecen la clave, los snapshots y el entorno | Muy baja | Crítico | Aceptado (DOB15) |
| ROB10 | **KMS caído y reinicio de las tres réplicas**: OpenBao no arranca hasta que vuelva | Muy baja | Alto | `PodDisruptionBudget`, endpoint privado, alerta de la comprobación del KMS; los `Secret` de ESO siguen en el cluster |
| ROB11 | **Controlador de ESO comprometido**: lee lo que llega por ESO a los servicios de todos los tenants | Baja | Crítico | §5.5: tokens solo de las cuentas `<env>-eso-*`, de 10 min; lo más sensible por Agent o API; alerta de `403` y de uso anómalo |
| ROB12 | **Plugins de KMS jóvenes** (0.1.0): un fallo impide desellar | Media | Alto | Fijados por hash; un cambio llega antes a un entorno no productivo, y se actualiza réplica a réplica (§6.3) |
| ROB13 | **Un backup que no se puede restaurar** y nadie lo sabe hasta que hace falta | Baja | Crítico | Aceptado en esta fase: alerta de snapshot, restauración sin `-force` y VOB2 al implementar |
| ROB14 | **El coste crece con los tenants**: tres réplicas, seis volúmenes y un upgrade casi mensual por cada uno, más su servidor de Kafka si lo usa | Alta | Medio | Todo sale del mismo arquetipo y de los mismos workflows; dimensionar el pool `system` con el número de tenants previsto |
| ROB15 | **Cruce de tenants por el cluster**: comparten nodos, etcd y API; quien lo administra, o escapa de un contenedor, llega a todos | Baja | Crítico | Los cuatro controles de §5.5 no lo cubren. Si se exige, un cluster por tenant |
| ROB16 | **Keycloak o el operador de Kafka comprometidos**: Keycloak abre las aplicaciones de todos los tenants; el operador, los `Secret` de sus Kafka | Baja | Crítico | Consecuencia de compartirlos (DOB20). §5.4 y §5.5: un realm por tenant, `master` solo para la emergencia, sin client secret donde se pueda, RBAC por namespace |
| ROB17 | **Snapshot que no deja entrar**: trae una autenticación que no vale en el cluster donde se restaura, y no hay token para corregirla | Muy baja | Crítico, para un tenant | DOB25; los volúmenes antiguos se conservan hasta comprobar el acceso; las recovery keys, si el cliente quiere una última salida (§4.4) |
| ROB18 | **Un token revocado vuelve a valer** al restaurar un snapshot anterior a su revocación | Baja | Alto, para un tenant | §4.3: el `Job` de configuración los revoca todos antes de escribir la marca; TTL de 10 min a 1 h |
| ROB19 | **Una restauración deshace rotaciones**: la aplicación recibe una contraseña que el destino ya no acepta, o se pierde una clave de `transit` con lo que cifró | Baja | Alto, para un tenant | §4.3: snapshot después de cada rotación; la auditoría, fuera de la instancia, dice qué cambió |

ROB7 se retira: sin importación, la pipeline no ve la clave. Vuelve si se elige la variante importada (DOB4).

---

## 12. Verificaciones al implementar

No bloquean el diseño. Son lo que hay que comprobar cuando se construya, ya en Kubernetes:

| # | Verificación | Resultado que la cierra |
|---|---|---|
| VOB1 | Primer arranque con el chart: init container, marca, `Job` y método `kubernetes`, repetido 10 veces | Un único identificador de cluster por tenant siempre, sin intervención |
| VOB2 | Ensayo único del camino de recuperación: destruir el cluster y redesplegar con la misma clave KMS y con otra CA y otro emisor de Kubernetes: instancia nueva, rol de restauración, snapshot | Los secretos vuelven solos; el `Job` de configuración entra después; el rol y la cuenta de restauración ya no existen; el permiso mínimo de §9 basta; tiempo medido |
| VOB4 | ESO con el proveedor `vault` contra OpenBao 2.7, con `serviceAccountRef`, audiencia `openbao-<tenant>`, y RBAC que solo emite tokens de las cuentas `<env>-eso-*` | `ExternalSecret` en `Ready`; la auditoría muestra al servicio, no a ESO; una ruta ajena da `403`, ESO no puede emitir un token de otra cuenta, y un token de un tenant se rechaza en el OpenBao de otro |
| VOB5 | Snapshots con `rclone` e identidad de workload en cada cloud que se use | Copia y lectura sin claves estáticas |
| VOB6 | Agent como sidecar con `database` y una aplicación real | Rotación sin errores ni reinicios |
| VOB7 | PSS `restricted` y arranque sin `mlock` con el chart, en nodos sin swap | Pods admitidos sin excepciones; ningún nodo con swap |
| VOB9 | Pérdida de una zona y drenaje de nodos con carga | Sin pérdida de quórum; tiempo de cambio de nodo activo medido |
| VOB10 | Migración de seal de KMS a clave estática y de vuelta, por workflow | Los secretos se leen en el destino; parada medida |
| VOB11 | Si un tenant pide recovery keys: generar con ellas un token root sin tener otro, con la opción del listener de §4.4 | Se genera; si no, §4.4 se corrige |

**VOB1 y VOB2 van primero.** VOB3 y VOB8 trataban de la importación de la clave y se retiran con ella; vuelven si se elige la variante importada (DOB4).

---

## 13. Fases

| Fase | Contenido | Criterio de salida |
|---|---|---|
| 0 | Prueba en un cluster efímero | VOB1, VOB2 y VOB7 |
| 1 | OpenBao de un tenant en un entorno no productivo, sin consumidores | VOB5 y VOB9 |
| 2 | OpenBao de `main`, con Keycloak | VOB4 |
| 3 | El resto de los secretos de aplicación, y dinámicas en una aplicación propia | VOB6 |
| 4 | `prod` | Un trimestre en no producción, con dos tenants y dos upgrades |

---

## 14. Fuentes

Consultadas entre el 23 y el 27 de diciembre de 2026.

| Tema | Fuente |
|---|---|
| Versiones, seals retirados del binario | [Notas de la 2.7](https://openbao.org/community/release-notes/2-7-0/), [avisos de obsolescencia](https://openbao.org/community/deprecation/) |
| Desellado | [Seal](https://openbao.org/docs/concepts/seal/), [clave estática](https://openbao.org/docs/configuration/seal/static/) y [su RFC](https://openbao.org/community/rfcs/static-auto-unseal/), [RFC del sello de emergencia](https://openbao.org/community/rfcs/emergency-seal/), [RFC de Parallel Unseal](https://openbao.org/community/rfcs/parallel-unseal/), [Seal HA de Vault Enterprise](https://developer.hashicorp.com/vault/docs/configuration/seal/seal-ha) |
| Claves del KMS | AWS: [rotación automática](https://docs.aws.amazon.com/kms/latest/developerguide/rotate-keys.html), [borrado](https://docs.aws.amazon.com/kms/latest/developerguide/deleting-keys.html), [importar](https://docs.aws.amazon.com/kms/latest/developerguide/importing-keys-import-key-material.html). GCP: [rotar](https://docs.cloud.google.com/kms/docs/rotate-key), [destruir y restaurar versiones](https://docs.cloud.google.com/kms/docs/destroy-restore), [importar](https://docs.cloud.google.com/kms/docs/importing-a-key). Azure: [rotación automática](https://learn.microsoft.com/azure/key-vault/keys/how-to-configure-key-rotation), [soft-delete](https://learn.microsoft.com/azure/key-vault/general/soft-delete-overview). Que Azure guarda la versión exacta sale del código del seal, `go-kms-wrapping` 2.4.0 |
| Plugins de KMS | [Declaración de plugins](https://openbao.org/docs/configuration/plugins/), [`awskms`](https://openbao.org/docs/configuration/seal/awskms/), [comprobación periódica del seal](https://openbao.org/docs/configuration/seal/) |
| Autoinicialización | [Self-init](https://openbao.org/docs/configuration/self-init/), [incidencia 2274](https://github.com/openbao/openbao/issues/2274) |
| Almacenamiento | [Raft y PostgreSQL](https://openbao.org/docs/configuration/storage/) |
| Helm y snapshots | [Chart](https://openbao.org/docs/platform/k8s/helm/run/), [snapshots](https://openbao.org/docs/platform/k8s/helm/examples/snapshot-cronjob/) |
| Autenticación | [`kubernetes`](https://openbao.org/docs/auth/kubernetes/) y [sus parámetros](https://openbao.org/docs/api/auth/kubernetes/), [token root sin autenticar](https://openbao.org/docs/configuration/listener/tcp/), [`jwt` con Kubernetes](https://openbao.org/docs/auth/jwt/oidc-providers/kubernetes/) |
| Entrega a pods | [Injector y CSI](https://openbao.org/docs/platform/k8s/injector-csi), [ESO, proveedor `vault`](https://external-secrets.io/latest/provider/hashicorp-vault/), [estabilidad de los proveedores de ESO](https://external-secrets.io/latest/introduction/stability-support/) |
| Servicios de system | [Strimzi, namespaces que vigila el operador](https://strimzi.io/docs/operators/latest/full/deploying), [Keycloak sin client secret](https://www.keycloak.org/2026/01/federated-client-authentication), con soporte desde la [26.6](https://www.keycloak.org/2026/04/keycloak-2660-released) |
| Auditoría | [Dispositivos de auditoría](https://openbao.org/docs/audit/) |
| Operador | [`openbao-operator`](https://github.com/dc-tec/openbao-operator) |
