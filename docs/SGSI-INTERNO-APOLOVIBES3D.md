# SGSI Interno — ApoloVibes 3D

**Clasificación: CONFIDENCIAL**

Basado en ISO/IEC 27001:2022 — Versión 1.3 — Vigente desde noviembre de 2026 · Próxima revisión: mayo de 2027

---

## Naturaleza y uso del documento

El presente documento consolida el estado conocido de los activos tecnológicos, los principales riesgos de seguridad, los controles identificados y las brechas que requieren implementación o verificaciones. Las referencias a rutas de código, configuraciones y proveedores se incluyen para facilitar el seguimiento técnico por parte de la administración autorizada.

Las medidas descritas como pendientes no deben interpretarse como controles ya implementados. Cuando una condición depende de un panel externo o de una revisión técnica no realizada, se identifica expresamente como verificación pendiente.

La versión 1.3 corrige los límites de tamaño de imagen, la enumeración de roles, los controles del servicio de cotización IA y el estado de la persistencia de archivos, que en la versión 1.2 no coincidían con el código revisado.

## A. Activos identificados

- Dominio https://apolovibes3d.cl (estático en V2NET + cPanel V2N).
- API y backend Flask en Render (api.apolovibes3d.cl).
- Servicio de cotización IA en Render (https://cotizadorapoloai.onrender.com). Repositorio externo `D:\Cotizador-ApoloVibes`. Procesa imágenes con modelos TensorFlow Lite locales (`ai-edge-litert`) y no muestra integraciones con APIs externas de IA en el código revisado.
- Base de datos PostgreSQL en Supabase (plan gratis).
- Bucket privado de Supabase Storage `Cotizaciones` para archivos de cotización (código implementado; verificar despliegue y migración, ver F4).
- Cuenta Resend (correo transaccional).
- Pasarela de pagos Tuu.
- Google OAuth (inicio de sesión con Google) y Google reCAPTCHA (registro e inicio de sesión).
- Archivos de cotización en `uploads/cotizaciones/` del disco efímero de Render (`app/config.py:104`, `app/infrastructure/imagenes/almacen_cotizaciones.py:6`).
- Datos de despacho (nombre, dirección, contacto) compartidos con Starken y Blue Express.
- Datos de facturación del checkout (RUT, razón social y giro, si hay factura).
- Impresoras.

## B. Evaluación de Riesgos (Top 5)

1. **Filtración de imágenes/cotizaciones de clientes — Impacto Alto.**
   Mitigación vigente (2026-11-06): nombres UUID, validación de contenido y URLs firmadas. `GET /api/uploads/<path>` exige una firma HMAC-SHA256 con expiración de 24 horas (`?exp=&sig=`); sin firma válida responde 403 (`app/api/routes/diseno_routes.py:533-537`, `app/infrastructure/imagenes/firmas_upload.py:14-62`). La expiración se redondea a la hora (`_VENTANA_SEGUNDOS = 3600`), por lo que la validez efectiva puede extenderse hasta aproximadamente 25 horas. Las firmas se emiten al consultar las cotizaciones, endpoints protegidos con `@requiere_sesion()` (`diseno_routes.py:182-183`, `277-278`, `219`, `310`). Si el bucket está configurado, `servir_uploads` redirige (302) a una URL firmada de Supabase Storage con TTL corto, 300 segundos por defecto (`app/config.py:113`, `app/infrastructure/storage/supabase_storage.py:135-165`). Quien posea una URL válida puede ver la imagen hasta que expire.

2. **Acceso no autorizado a cPanel V2N — Impacto Alto.**
   Mitigación declarada: 2FA activo, contraseña de 16 caracteres, IP whitelist.
   Verificar en el panel de V2NET (no verificable desde el repo).

3. **Inyección de archivo malicioso en el cotizador — Impacto Medio.**
   Mitigación: validación real por magic bytes + patrones sospechosos + verificación PIL (`app/infrastructure/imagenes/validador_imagen_segura.py:33-58`), con formatos permitidos JPG, PNG y WebP. Límites reales de tamaño: **15 MB en el frontend** antes de optimizar la imagen (`src/pages/Cotizacion.jsx:162-165` y `365`), **5 MB en el servicio de cotización IA** (`D:\Cotizador-ApoloVibes\main.py:29`, `117-118`) y una constante de **10 MB en el backend** (`app/config.py:102`) que no está siendo aplicada en ningún endpoint. La versión 1.2 indicaba 8 MB en frontend y 10 MB efectivos en backend; esa afirmación era incorrecta (ver F10).
   Controles adicionales del servicio de cotización IA, no documentados en la versión 1.2: cabecera `x-apolo-key` (`main.py:14`, `103`), límite de 1 solicitud por minuto y 5 por hora mediante `slowapi` (`main.py:88-89`) y lista blanca de orígenes CORS (`main.py:35-40`).
   Nota: el código revisado del cotizador utiliza `ai_edge_litert` y modelos `.tflite` locales; no se encontraron llamadas a servicios externos de IA. Queda pendiente confirmar las dependencias efectivas del despliegue (ver F5).

4. **Pérdida de archivos por disco efímero — Impacto Medio.**
   Mitigación vigente (2026-11-06): purge automático semanal de filas y archivos de cotización (ver A.8.10 y F3), con lo cual la retención publicada de 12 meses para cotizaciones no concretadas quedó respaldada por infraestructura.
   Estado F4: el código para persistir los archivos en el bucket privado de Supabase Storage `Cotizaciones`, redirigir a URL firmada y purgar el bucket está implementado, y `render.yaml:37-40` declara las variables `SUPABASE_*`. **Pendiente de verificar en Render que las variables estén cargadas, que el commit esté desplegado y que la migración de archivos se haya ejecutado** (ver F4). Hasta ese momento los archivos continúan en el disco efímero y se pierden en cada redeploy.

5. **Pérdida de la base de datos por ausencia de respaldos — Impacto Alto.**
   Mitigación vigente (2026-11-06): respaldo manual mensual de la base de datos PostgreSQL alojada en Supabase.
   La administración descarga una exportación (db dump), la cifra con AES-256 (7-Zip) y almacena la copia en un espacio privado de cPanel V2NET, fuera de `public_html`, con permisos restringidos.
   La administración verifica los respaldos, controla su conservación (6 copias) y elimina las vencidas. Primera ejecución y prueba de restauración completadas el 2026-11-06; registro oficial en `Registro de respaldos — PostgreSQL (Supabase).xlsx` y bitácora técnica complementaria en `docs/REGISTRO-BACKUPS.md:9`.
   El procedimiento no contempla conexiones automáticas ni tareas programadas. Los respaldos de PostgreSQL no incluyen los archivos de cotización; estos requieren un procedimiento independiente (ver F4).
   Ver A.8.13 y pendientes F.

## C. Controles Anexo A aplicados

- **A.5.15 Control de acceso:** roles en BD limitados a `admin`, `cliente` y `empleado` (`CHECK (rol IN ('admin', 'cliente', 'empleado'))` en `migrations/postgres/schema_completo.sql:78`, `migrations/postgres/usuarios.sql:18` y `migrations/postgres/agregar_empleado_y_sesiones_venta.sql:17`). La validación en aplicación coincide (`app/application/usuarios/gestionar_usuarios.py:16`); el rol `empleado` solo puede asignarse a correos del dominio `@apolovibes.cl` (`gestionar_usuarios.py:17`, `208-212`). No existe rol «DUEÑO». No existe campo `costo_filamento` en la base de datos, aunque el servicio de cotización IA devuelve ese concepto dentro de `detalle` en su respuesta (`D:\Cotizador-ApoloVibes\main.py:187`). El panel admin requiere sesión JWT + MFA/TOTP: las primitivas de hash y TOTP están en `gateway/domain/seguridad.py` y el bloqueo tras 3 fallos en `gateway/application/auth.py:120` (`UMBRAL_FALLOS_MFA = 3`).
- **A.8.10 Eliminación:** implementado parcialmente (2026-11-06). Purge automático semanal (GitHub Actions → `POST /api/admin/cotizaciones/purgar`, protegido con `CRON_SECRET`): `cron: '0 5 * * 1'` en `.github/workflows/purgar-cotizaciones.yml:4-5`. Elimina filas de cotización de más de 12 meses sin pedido asociado, sus archivos en disco y en el bucket, y los archivos huérfanos de `uploads/cotizaciones/` (`app/application/diseno/purgar_cotizaciones.py:22-81`, `196-225`). Además, `DELETE /api/cotizaciones/<id>` (solo admin) borra la fila y el archivo de una cotización concreta (`diseno_routes.py:687-704`). Script de respaldo manual: `scripts/purgar_cotizaciones.py`.
  Procedimiento manual para solicitudes de eliminación de titulares (compromiso público: 48 horas): (1) verificar la identidad del titular por el correo con el que cotizó; (2) borrar sus cotizaciones con `DELETE /api/cotizaciones/<id>` (borra fila y archivo) y sus datos asociados en Supabase; (3) borrar cualquier exportación manual de la base que contenga sus datos; (4) responder al titular y dejar registro en bitácora. Quedan fuera los datos que deban conservarse por obligaciones legales o tributarias (ver F6).
- **A.8.24 Cifrado:** TLS en web, API y Resend. Verificación pendiente en los paneles de Render y Supabase (no verificable desde el repo). Para el acceso a imágenes se usan firmas HMAC-SHA256 con expiración y URLs firmadas de Supabase Storage de 300 segundos por defecto (`firmas_upload.py:11-62`, `supabase_storage.py:37`, `135-165`). El servicio de cotización IA exige la cabecera `x-apolo-key` y restringe orígenes CORS (`main.py:14`, `35-40`, `103`).
- **A.8.13 Backup:** Supabase aloja la base de datos PostgreSQL de producción. Procedimiento de respaldo manual mediante exportaciones (db dump) descargadas desde Supabase y almacenadas en un espacio privado de cPanel V2NET, fuera de `public_html`.
  El almacenamiento cuenta con acceso restringido y protección mediante cifrado. La administración verifica los archivos, controla el período de conservación y elimina las copias vencidas.
  No existe integración automática ni sincronización programada entre Supabase y V2NET. Periodicidad: mensual (primer lunes). Conservación: las últimas 6 copias. Cifrado: AES-256 (7-Zip) con contraseña en el gestor de contraseñas. Permisos: carpeta 700 y archivos 600. Registro oficial: `Registro de respaldos — PostgreSQL (Supabase).xlsx` (espacio privado de cPanel V2NET); bitácora técnica complementaria: `docs/REGISTRO-BACKUPS.md`. Procedimiento completo: `docs/PROCEDIMIENTO-BACKUP-SUPABASE.md`.
  Primera ejecución (fila 1 del registro, 2026-11-06): descarga y contraseña verificadas, prueba de restauración OK con conteos idénticos a producción. Próxima ejecución: primer lunes de diciembre.
  Este control cubre la base de datos PostgreSQL, no los archivos de cotización almacenados en disco efímero o en Supabase Storage (ver F4).
- **A.5.33 Protección de datos:** el cotizador no solicita RUT como dato necesario para analizar las imágenes. Las imágenes de referencia se envían desde el backend al servicio propio de cotización IA en Render mediante `POST {COTIZADOR_IA_URL}/cotizar`, con cabecera `x-apolo-key` (`app/infrastructure/cotizador/cliente_cotizador.py:46`, `app/config.py:126-130`). No se envían a proveedores externos de inteligencia artificial. El checkout recopila datos de identificación, contacto y despacho; cuando el cliente solicita factura, también RUT, razón social y giro. Los datos de checkout y los plazos de conservación están descritos en la política pública v1.2. Los datos necesarios para el despacho se comparten con Starken y Blue Express; las imágenes de referencia de los clientes no se comparten con las empresas de transporte.

## D. Procedimiento de Incidentes

Si hay fuga de información, se deberá:

1. Desconectar la API.
2. Evaluar el alcance: qué datos y qué clientes están afectados.
3. Avisar a los clientes afectados lo antes posible (objetivo interno: menos de 72 horas).
4. Evaluar si corresponde notificar a la Agencia de Protección de Datos Personales y a los titulares afectados.
5. Registrar el incidente en bitácora.

Nota: la Ley N° 21.719 (art. 14 sexies) exige notificar a la Agencia por los medios más expeditos posibles y sin dilaciones indebidas; no fija un plazo de 72 horas. Las 72 horas son un objetivo interno de referencia, no el estándar legal. Verificar las obligaciones y plazos de notificación de la Ley 21.719 antes de dar el procedimiento por consistente con ella.

## E. Revisión

Cada 6 meses, y cada vez que cambie la infraestructura o un proveedor. Próxima revisión: mayo de 2027. Revisión anticipada al confirmar o descartar el despliegue y la migración de F4.

## F. Pendientes de implementación

1. ~~(Prioridad alta) Restringir `GET /api/uploads/<path>` con sesión (`diseno_routes.py`)~~ — **Resuelto (2026-11-06):** URLs firmadas HMAC-SHA256 con expiración de 24 h (`?exp=&sig=`) exigidas en `servir_uploads` (F1).
2. ~(Prioridad alta) Respaldos~~ — **Resuelto (2026-11-06):** exportación mensual manual desde Supabase (pg_dump), cifrado AES-256 (7-Zip), carpeta privada en cPanel V2NET fuera de `public_html` (carpeta 700, archivos 600), conservación de las últimas 6 copias y registro en `Registro de respaldos — PostgreSQL (Supabase).xlsx`. Primera ejecución completada (fila 1): respaldo 2026-11-06, verificación de descarga y contraseña OK, primera prueba de restauración OK (conteos coinciden con producción). Próxima ejecución: primer lunes de diciembre. No cubre los archivos de cotización (ver F4).
3. ~~Purge automático de archivos y filas de cotización según el plazo publicado en la política (12 meses para cotizaciones no concretadas)~~ — **Resuelto (2026-11-06):** purge semanal vía GitHub Actions (`POST /api/admin/cotizaciones/purgar`: filas de 12 meses sin pedido + huérfanos en disco y bucket) y `DELETE` admin manual para el plazo de 48 h (F3).
4. ~~Persistencia de los archivos de cotización fuera del disco efímero de Render~~ — **Implementado en código (2026-11-06), pendiente de verificación operativa:** bucket privado de Supabase Storage `Cotizaciones` (service-role solo en servidor), `servir_uploads` verifica la firma F1 y redirige (302) a URL firmada corta, el purge (F3) borra también del bucket y `POST /api/admin/cotizaciones/migrar` (mismo guard `X-Cron-Secret`, con `dry_run`) sube los archivos del disco de Render. `render.yaml:37-40` declara `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `SUPABASE_STORAGE_BUCKET` y `SUPABASE_SIGN_TTL_SECONDS`. **Pendiente:** (1) confirmar las variables en el panel de Render, (2) confirmar que el commit esté desplegado, (3) ejecutar la migración en Render antes del próximo redeploy, (4) verificar una cotización real de extremo a extremo. Hasta ejecutar la migración, los archivos siguen en el disco efímero (F4).
5. Revisar las dependencias efectivas del despliegue del cotizador IA (`https://cotizadorapoloai.onrender.com`) para confirmar que se utilizan los modelos locales `.tflite` declarados en `requirements.txt` y que no existen integraciones externas de IA. La revisión del repositorio `D:\Cotizador-ApoloVibes` confirma el uso de `ai-edge-litert`, sin llamadas a APIs externas, y además documenta API key, rate limits y CORS (F5). Si el despliegue difiere, actualizar la Política de Privacidad Pública.
6. Definir qué datos deben conservarse por obligaciones legales o tributarias y confirmar los plazos con el contador (la política pública ya declara 6 años para boletas y facturas) y agregar esa excepción a la promesa de eliminación (F6).
7. Revisar los términos de tratamiento de datos de V2NET, Render, Supabase, Resend, Tuu, Google, Starken y Blue Express (F7).
8. ~~(Prioridad media) Buzones `contacto@` y `seguridad@`~~ — **Resuelto (2026-11-06):** buzones `contacto@apolovibes3d.cl` y `seguridad@apolovibes3d.cl` creados en cPanel V2NET con reenvío a `apolovibes3d@gmail.com`.
9. Medición de disponibilidad (F9). Existe `healthCheckPath: /health` en `render.yaml:9`, pero no hay registro de disponibilidad histórica.
10. Alinear los límites de tamaño de imagen: decidir si 15 MB en frontend, 5 MB en el cotizador y 10 MB declarados en backend son los valores deseados. Aplicar `MAX_UPLOAD_SIZE` (`app/config.py:102`) en los endpoints de carga o retirar la constante, y reflejar el límite real en la interfaz y en la documentación pública (F10).
11. Retirar o documentar `LLM_API_KEY` (`app/config.py:59`), declarada en configuración pero sin uso en el código revisado (F11).

## Verificaciones pendientes en paneles externos

- cPanel V2NET: 2FA, contraseña de 16 caracteres, IP whitelist y buzones.
- Render: TLS, variables `SUPABASE_*`, despliegue del commit de F4 y ejecución de la migración.
- Supabase: TLS y políticas del bucket privado `Cotizaciones`.
- Proveedores: términos de tratamiento de datos (F7) y obligaciones de notificación de la Ley 21.719.

---

| Versión | Fecha | Descripción |
|---|---|---|
| 1.1 | Noviembre 2026 | Versión inicial de la política. |
| 1.2 | Noviembre 2026 | Actualización y formalización de las disposiciones internas de seguridad de la información. |
| 1.3 | Noviembre 2026 | Corrección de límites de carga, roles, controles del cotizador y estado de F4; actualización de referencias de código y unificación del registro de respaldos. |
