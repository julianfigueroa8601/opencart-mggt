# opencart-demo-deploy — trabajo en curso

No ejecutar como despliegue: la pipeline contiene un bloqueo explícito y aún no instala ni publica. Solo se versiona el inventario de ejemplo, con datos ficticios. El inventario real se suministra mediante la credencial de archivo de Jenkins `opencart-node02-inventory` y la variable `INVENTORY_FILE`. El inventario usa JSON válido como YAML; los IDs de credenciales son propuestas, no confirmaciones. No guardar secretos en el repositorio.

La URL privada necesita HTTPS, conectividad y un candidato aislado que conserve el host final. Quedan sin definir el directorio de releases y la base dedicada. Antes de habilitar nada se requieren SSH con verificación de host, preflight de base vacía, aprovisionamiento, instalación con secretos protegidos, validación del catálogo, cobertura completa de aceptación y promoción/recuperación segura. El bloqueo Jenkins debe abarcar todas las etapas que toquen el destino.

La pipeline usa por ahora el nodo Linux `built-in`, con concurrencia deshabilitada para este único destino. Los complementos Pipeline y JUnit deben existir; el agente necesita Python 3, curl, Git, Node.js, npm, Playwright y Chromium.

Pruebas locales: `python3 -m unittest discover -s tests -p 'test_*.py'`. Para verificar también el ZIP real, establecer `OPENCART_ZIP` con su ruta. Las pruebas Playwright son cobertura preliminar de navegación, búsqueda y opciones de carrito; aún no han sido ejecutadas contra un candidato. Esta cobertura no satisface la matriz de aceptación; requiere `playwright`, Chromium y `CANDIDATE_URL` apuntando a un candidato privado. No usarla contra una tienda pública sin aislamiento y control de datos.





## Estado del candidato descartable

`scripts/install-candidate.py` instala el ZIP verificado en un directorio nuevo y conserva el bloqueo del Jenkinsfile para node02. Lee credenciales JSON por stdin, exige una base vacía y traslada el almacenamiento fuera de `upload/`. Una reejecución de la misma instalación verifica la configuración, la conexión y las asociaciones oficiales sin volver a sembrar. El servidor web debe bloquear `install/` y proteger las configuraciones; este prototipo no configura nginx, PHP-FPM, TLS, la promoción real ni la recuperación.

`scripts/demo-manifest.py` deriva del ZIP oficial los identificadores, asociaciones y conteos; `scripts/verify-demo.php` comprueba el catálogo recién instalado y exige que existan las imágenes referenciadas. El ZIP oficial 4.1.0.4 omite `catalog/demo/htc_logo.jpg` y `catalog/demo/hp_logo.jpg` referenciadas por su SQL. Se incluyen los originales del [repositorio oficial de OpenCart, commit 6092447a22ac17dbb307339f0aa33a1b42ea36b0](https://github.com/opencart/opencart/tree/6092447a22ac17dbb307339f0aa33a1b42ea36b0/upload/image/catalog/demo). Sus SHA-256 son respectivamente `ae1ee2e895e84b7c80fe22cef321135c74cad7f5d387bdc351440cc9c005a64a` y `d48d838192e4bd481e89f52cc13ea1c828237107b01d12bba5f43cda13bd7096`. El instalador verifica sus hashes antes y después de copiarlos y verifica las copias en una repetición; una imagen ausente o alterada detiene el proceso. `scripts/local-promotion-gate.py` demuestra el bloqueo ante un fallo en un puntero descartable; no es la promoción de producción.

Las pruebas de navegador usan credenciales de prueba desde `TEST_CREDENTIALS_FILE`. Para un servidor descartable limitado a loopback puede usarse `DISPOSABLE_ALLOW_HTTP=1`; el resto requiere HTTPS. El checkout crea un cliente y un pedido de prueba, por lo que debe ejecutarse únicamente sobre una base y correo aislados. La cuenta de prueba no debe usarse como credencial real. Aún faltan el aprovisionamiento y el aislamiento del candidato en Linux, la cobertura restante, promoción y recuperación antes del primer build real.
