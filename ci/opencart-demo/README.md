# opencart-demo-deploy

Ejecutar desde **Build with Parameters** en el job `opencart-demo-deploy` con `TARGET=node02` o `TARGET=mggt` y `VERSION=4.1.0.4`. Los agentes exclusivos son respectivamente `opencart-node02` y `opencart-mggt`, etiquetados también `opencart-linux`. El destino, la identidad local, las etiquetas y el inventario protegido deben coincidir.

| `MODE` | Alcance |
| --- | --- |
| `validate` (predeterminado) | Comprueba inventario de ejemplo, ZIP oficial fijado y pruebas unitarias. Funciona sin la configuración privada del host. |
| `verify` | Instala un ensayo en nginx/PHP-FPM de loopback con una base y un administrador descartables. Verifica catálogo, repetición de instalación, sesiones MariaDB reales y Playwright en escritorio y móvil. |
| `deploy` | Primera publicación manual. Exige HTTPS final verificable, ejecuta el mismo ensayo aislado y solo entonces instala en la base live dedicada. Crea `current` de forma atómica y comprueba storefront y admin por HTTPS. Si falla el postcheck, retira el enlace y conserva la instalación para inspección o reintento. |

Ejecutar primero `verify` y revisar consola y reporte antes de elegir `deploy`. El primer despliegue comprueba que el backend final y su origen HTTPS están vinculados al vhost esperado. Una repetición sobre `current` verifica una instalación ya marcada sin volver a sembrar la base. Una actualización de versión o cambio de esquema requiere otra pipeline de migración con su propio plan de recuperación.

## Español y quetzales

Desde el primer `deploy`, la tienda y el administrador abren en **Español**. Una visita nueva a la tienda muestra precios en **Quetzal guatemalteco (GTQ)** con el formato `Q1,234.56`. Se puede elegir otro idioma o moneda en sus selectores. Los nombres y descripciones del catálogo demo quedan disponibles en ambos idiomas mediante una copia de los datos originales. Los textos de interfaz proceden de [Burbuja 4.1.0.4+bbj1](https://github.com/burbuja/opencart-spanish/releases/tag/4.1.0.4%2Bbbj1), una traducción comunitaria `es-cl` bajo [GPLv3](https://github.com/burbuja/opencart-spanish/blob/ee7d083e13f22e4b26cdfd5eed52a6ba9c9c4897/LICENSE). Jenkins verifica el SHA-256 del paquete y aplica los separadores de miles y decimales a los ajustes regionales de la traducción.

El catálogo demo almacena los precios base en USD. `config_currency_catalog` selecciona GTQ como la moneda inicial de presentación del storefront y respeta una moneda válida de la sesión o cookie. El valor inicial de referencia es **7.65281 GTQ por USD**, vigente el 29 de noviembre de 2026 según el [Banco de Guatemala](https://www.banguat.gob.gt/cambio/). Jenkins usa ese valor fijo para reproducir el resultado de la demo. Después se puede gestionar la tasa de GTQ desde **Sistema → Localización → Monedas**.

Cuando se aplica por primera vez a un sitio ya instalado, `deploy` ensaya primero con otra base y configura la instalación activa después de la aceptación. La actualización conserva precios base, pedidos y traducciones del catálogo. Los reintentos verifican los recursos activos.

## Contrato del host

Para `mggt`, el origen canónico es `https://modaguzzygt.com/`; Apache sirve los backends loopback en los mismos puertos mediante un pool PHP-FPM aislado. El vhost público conserva `/hola.php` y la ruta ACME. Antes de la primera publicación, la raíz pública y `/hola.php` deben coincidir con las respuestas registradas y el backend final debe devolver 404; ambos marcadores finales deben responder. El postcheck vuelve a comprobar `/hola.php` y revierte el enlace si cambia. La base persistente es `opencart_demo_mggt` y el prefijo descartable `opencart_mggt_rehearsal_`; la configuración privada tiene la misma estructura que el ejemplo de node02, cambiando `target`, URL y nombres de bases. El agente llega al controlador mediante un túnel SSH restringido a loopback. Para detenerlo, detener `opencart-jenkins-agent` en mggt y `opencart-jenkins-tunnel` en node00.

- Agente Linux local `jenkins-oc`, sin sudo, con Python 3, PHP CLI y mysqli, curl, Git, Node.js y npm. `npm ci` usa el lockfile de este repositorio. La instalación de Chromium y de los servicios es responsabilidad del operador.
- `/srv/opencart-demo` y `releases` pertenecen a `jenkins-oc`. El grupo web `opencart-web` necesita acceso de lectura al código y a la configuración y escritura en las rutas de datos de runtime e imágenes. PHP-FPM usa un worker dedicado y `UMask=0007` para permitir la limpieza del ensayo.
- nginx escucha solo en `127.0.0.1:18083` para `candidate/upload` y `127.0.0.1:18082` para `current/upload`. Usar `$realpath_root` al resolver archivos PHP y bloquear `install/`, los archivos `config.php` y el almacenamiento interno. Ambos vhosts deben servir `GET /__opencart_demo_health` independientemente del enlace y responder exactamente `opencart-demo:node02:candidate` o `opencart-demo:node02:final` con salto de línea.
- Tailscale Serve enruta el HTTPS privado final al puerto 18082 con certificado válido. Sin `current`, tanto el origen HTTPS como el backend final deben responder 404 en `/`. El ensayo usa su propia URL HTTP de loopback, que coincide con las URLs absolutas generadas por OpenCart.
- MariaDB dedicada escucha en `127.0.0.1:33306`. La cuenta live tiene acceso exclusivo a `opencart_demo`. La cuenta de ensayo tiene privilegios de crear y eliminar solo esquemas `opencart_rehearsal_...`. Cada ejecución crea y retira un esquema UUID recién creado. Los pedidos de prueba nunca se generan en live. Neutralizar correo en el servicio de la demo.
- Configuración privada `/etc/opencart-demo/deploy.json`, en directorio de root. El archivo debe ser regular, `root:jenkins-oc 0640`, y quedar fuera del workspace y del docroot. El controlador no necesita estas credenciales.

Ejemplo de estructura con valores ficticios. Completar en node02 con datos reales protegidos:

```json
{
  "target": "node02",
  "store_url": "https://node02.example-tailnet.ts.net/",
  "web_group": "opencart-web",
  "database": {
    "live": {"name": "opencart_demo", "username": "example-live-user", "password": "example-only"},
    "rehearsal": {"name_prefix": "opencart_rehearsal_", "username": "example-test-user", "password": "example-only"}
  },
  "admin": {"username": "example-admin", "email": "admin@example.invalid", "password": "example-only"},
  "browser_path": "/path/to/chromium"
}
```

La contraseña del administrador debe tener entre 12 y 20 caracteres por la validación de la CLI de esta versión. Los reportes durables incluyen solo nombres y resultados de pruebas, sin trazas, capturas o respuestas con datos de sesión.





## Estado del candidato descartable

`scripts/install-candidate.py` instala el ZIP verificado en un directorio nuevo. Lee credenciales JSON por stdin, exige una base vacía y traslada el almacenamiento fuera de `upload/`. Una reejecución de la misma instalación verifica la configuración, la conexión y las asociaciones oficiales sin volver a sembrar.

`scripts/demo-manifest.py` deriva del ZIP oficial los identificadores, asociaciones y conteos; `scripts/verify-demo.php` comprueba el catálogo recién instalado y exige que existan las imágenes referenciadas. El ZIP oficial 4.1.0.4 omite `catalog/demo/htc_logo.jpg` y `catalog/demo/hp_logo.jpg` referenciadas por su SQL. Se incluyen los originales del [repositorio oficial de OpenCart, commit 6092447a22ac17dbb307339f0aa33a1b42ea36b0](https://github.com/opencart/opencart/tree/6092447a22ac17dbb307339f0aa33a1b42ea36b0/upload/image/catalog/demo). Sus SHA-256 son respectivamente `ae1ee2e895e84b7c80fe22cef321135c74cad7f5d387bdc351440cc9c005a64a` y `d48d838192e4bd481e89f52cc13ea1c828237107b01d12bba5f43cda13bd7096`. El instalador verifica sus hashes antes y después de copiarlos y verifica las copias en una repetición; una imagen ausente o alterada detiene el proceso. `scripts/local-promotion-gate.py` demuestra el bloqueo ante un fallo en un puntero descartable; no es la promoción de producción.

Las pruebas de navegador usan credenciales descartables desde `TEST_CREDENTIALS_FILE`. Para recrear el ensayo local, instalar con `npm ci --ignore-scripts`, usar `CANDIDATE_URL` y activar `DISPOSABLE_ALLOW_HTTP=1` solo para un servidor aislado en loopback. El checkout crea un cliente y un pedido de prueba. Usar siempre una base de ensayo y correo neutralizado.

`scripts/promote-first-linux.py` solo admite una primera publicación. Usa un bloqueo POSIX, ejecuta comprobaciones antes y después de crear el symlink y lo retira si falla el postcheck. Un marcador de interrupción exige inspección manual. Si el fallo ocurre tras una instalación completa y el postcheck retira `current`, un reintento verifica el mismo directorio y el catálogo antes de promover. Si hay una instalación parcial, la falta del marcador de paquete impide el reintento automático. Revisar la release y la base existente antes de recuperar y conservar los datos. Las pruebas POSIX con symlinks se omiten en Windows.

La instalación nueva incorpora `assets/session-db-locked.php`, derivado del adaptador `upload/system/library/session/db.php` del ZIP oficial OpenCart 4.1.0.4 bajo [GPL-3.0](https://github.com/opencart/opencart/blob/4.1.0.4/LICENSE.md). El cambio toma un bloqueo consultivo MariaDB por base, prefijo y sesión antes de leer y lo libera tras escribir; un timeout falla sin escribir. El instalador verifica los SHA-256 del archivo oficial y del overlay, y registra la revisión del overlay en el marcador. Una instalación anterior sin ese marcador o con el archivo alterado se rechaza, sin migración ni modificación automática. El bloqueo requiere que todas las instancias que compartan sesiones usen el mismo adaptador y MariaDB; no cubre otros motores ni adaptadores.

El gate `verify`/`deploy` exige que se ejecuten y aprueben las pruebas de sesiones contra MariaDB. Para reproducirlas fuera de Jenkins, usar `OPENCART_DISPOSABLE_WEBROOT` con el docroot de un candidato aislado y una base descartable. Estas pruebas escriben sesiones temporales.
