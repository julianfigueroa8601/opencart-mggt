# opencart-demo-deploy — trabajo en curso

No ejecutar como despliegue: la pipeline contiene un bloqueo explícito y aún no instala ni publica. Solo se versiona el inventario de ejemplo, con datos ficticios. El inventario real se suministra mediante la credencial de archivo de Jenkins `opencart-node02-inventory` y la variable `INVENTORY_FILE`. El inventario usa JSON válido como YAML; los IDs de credenciales son propuestas, no confirmaciones. No guardar secretos en el repositorio.

La URL privada necesita HTTPS, conectividad y un candidato aislado que conserve el host final. Quedan sin definir el directorio de releases y la base dedicada. Antes de habilitar nada se requieren SSH con verificación de host, preflight de base vacía, aprovisionamiento, instalación con secretos protegidos, validación del catálogo, cobertura completa de aceptación y promoción/recuperación segura. El bloqueo Jenkins debe abarcar todas las etapas que toquen el destino.

La etiqueta `opencart-linux` y los complementos Pipeline, Lockable Resources y JUnit deben existir; el agente necesita Python 3, curl, Git, Node.js, npm, Playwright y Chromium. La URL SCM necesita autorización antes de publicar o configurar Pipeline from SCM.

Pruebas locales: `python3 -m unittest discover -s tests -p 'test_*.py'`. Para verificar también el ZIP real, establecer `OPENCART_ZIP` con su ruta. La prueba Playwright es únicamente una comprobación preliminar y no satisface la matriz de aceptación; requiere `playwright`, Chromium y `CANDIDATE_URL` apuntando a un candidato privado. No usarla contra una tienda pública sin aislamiento y control de datos.


