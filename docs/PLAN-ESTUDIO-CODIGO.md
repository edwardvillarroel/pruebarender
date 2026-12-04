# Plan de estudio del código de ApoloVibes

Objetivo: pasar de "no sé por dónde empezar" a tener un modelo mental completo del sistema, sin leer archivos a ciegas.

La idea central de este plan: **cada fase parte de una pregunta concreta**. No leés un archivo "porque sí", leés lo mínimo para responder esa pregunta y después verificás tu respuesta con un test o con una request real.

- Duración estimada: 6-8 sesiones de 2-3 h (≈15-20 h).
- Ruta exprés si tenés poco tiempo: fases 1, 2, 3, 4 y el apartado de `api.js` de la fase 8 (≈1 día).
- Resultado esperado: al final tenés dibujados 4 mapas propios (procesos, request, datos, pago) y podés explicar el sistema a otra persona.

---

## 0. Antes de leer código: definí qué es verdad (15 min)

Este repo tiene documentación que quedó atrás del código. Si no lo tenés claro, vas a perder horas aprendiendo cosas que ya no existen.

| Fuente | Para qué sirve | Cuándo desconfiar |
|---|---|---|
| `AGENTS.md` | Reglas vigentes, trampas, contratos | Sus números de tests y su lista de rutas 501 están desactualizados (ver fase 10) |
| `docs/ARQUITECTURA.md` | Contrato de API, especialmente §6 | §2-4 siguen hablando de Oracle/Alembic; `periodo=7d\|30d\|todo` omite `semana` |
| `docs/DEPLOY_RENDER_V2NET.md` | Build y deploy reales | N/A, es la fuente válida |
| Código + tests | Estado real del sistema | Nunca; es la última palabra |
| `ARQUITECTURA.md` (raíz) | Solo histórico | Copia vieja: no la uses |
| `README.md`, `.env.example`, `gateway/requirements.txt` | Solo contexto | Desactualizados (Docker/Oracle, variables faltantes, dependencias incompletas) |
| `ApoloVibes-frontend/` | Referencia de desarrollo | Está roto por imports inexistentes; **no** es lo que se despliega |

Tres correcciones que conviene anotar desde el arranque:

1. El venv en este checkout es `env/`, no `.venv/`. Usá siempre el intérprete del repo (`env\Scripts\python.exe`) y nunca el `python` del PATH.
2. Los roles reales son `admin`, `cliente` y `empleado`, no solo los dos que mencionan algunos docs.
3. Las cotizaciones funcionan: hay 12 rutas en `app/api/routes/diseno_routes.py`, no tres rutas pendientes.

---

## Fase 1 — Ver el sistema andar (30-45 min)

**Pregunta:** ¿cuántos procesos hay y cuál habla con cuál?

1. Leé los comandos de `AGENTS.md` → sección "Comandos".
2. Levantá backend (`:8000`) y gateway (`:3000`) con el intérprete correcto. El frontend podés dejarlo para la fase 8.
3. Probá `GET http://127.0.0.1:3000/health` y `GET http://127.0.0.1:3000/api/categorias`.
4. Probá `GET http://127.0.0.1:8000/api/categorias` y compará.

**Hito:** entender que el backend **nunca se expone** y que todo pasa por el gateway. Si el gateway no está, no hay API pública.

No hace falta entender nada del código todavía. Solo confirmar que el mapa físico existe.

---

## Fase 2 — El mapa de 10.000 pies (45 min)

**Pregunta:** ¿por dónde entra una request y dónde se arma cada aplicación?

Leer, en este orden:

1. `gateway/main.py` → `gateway/__init__.py:create_app()`
2. `gateway/api/__init__.py:register_blueprints()`
3. `app/__init__.py:create_app()`
4. `app/api/__init__.py:register_blueprints()`
5. `gateway/config.py` y `app/config.py` (solo identificá las variables, no las memorices)
6. `render.yaml` y `scripts/iniciar_render.sh`

**Dibujá:** `Cliente → gateway :3000 → backend :8000 → Supabase/Postgres`, marcando qué procesos levanta cada comando y qué warmea cada factory.

**Checkpoint — deberías poder responder:**

- ¿Cuántos blueprints registra cada app y con qué prefijo?
- ¿Dónde se guardan los servicios concretos que usan las rutas del backend? (Respuesta: en `app.config`, con un contenedor de DI manual; no hay framework de DI.)
- ¿Qué pasa al arrancar el gateway si no hay base de datos? (Respuesta: `crear_tablas()` falla y el gateway no levanta.)

---

## Fase 3 — Un request de punta a punta (2 h) — la fase más importante

**Pregunta:** ¿cómo viaja la identidad de usuario desde el JWT hasta un caso de uso?

Leer en este orden:

1. `gateway/api/routes/proxy_routes.py:proxy()` — valida JWT de forma **opcional**, extrae claims.
2. `gateway/infrastructure/proxy.py:reenviar()` — reconstruye headers, timeouts, whitelist de respuesta.
3. `gateway/api/rate_limit.py` — clave por IP, storage en memoria.
4. `gateway/application/auth.py` (dejá los detalles de MFA para la fase 6; acá solo mirá qué es `iniciar_sesion`).
5. `app/api/middleware/auth.py` — `requiere_sesion`, `rol_requerido`, `usuario_actual`.
6. `app/api/middleware/error_handler.py` — excepción de dominio → `{"mensaje": ...}`.
7. `app/api/json_provider.py` y `app/api/middleware/audit_logger.py`.

**Ejercicio:** trazá en papel `GET /api/carrito` con un token válido. Escribí la lista exacta de headers que llegan al backend. Después repetí sin token y con `INTERNAL_SECRET` vacío.

**Checkpoint — deberías poder responder:**

- ¿Quién valida el JWT? (Respuesta: el gateway. El backend no sabe qué es un JWT.)
- ¿Qué significa "el backend confía ciegamente en los headers"?
- ¿Por qué un error de negocio llega al frontend como `err.message`?
- ¿Qué endpoints NO tienen rate limit? (Respuesta: el catch-all `/api/<path:ruta>`, es decir casi todo el catálogo, carrito, pedidos y pago.)

Esta fase es la que más rédito da: casi cualquier bug del sistema se entiende mejor sabiendo esta frontera.

---

## Fase 4 — Datos: de la tabla a la entidad (2-3 h)

**Pregunta:** ¿por qué hay dos clases para lo mismo y cómo se conectan?

1. `migrations/postgres/schema_completo.sql` — tablas base y FKs.
2. Los incrementos imprescindibles: `agregar_resenas.sql`, `cupones.sql`, `agregar_idempotencia_pago.sql`, `agregar_cotizacion_a_pedidos.sql`, `agregar_entrega_y_nombre.sql`, `agregar_empleado_y_sesiones_venta.sql`, `agregar_documentos_tributarios.sql`. (`schema_completo.sql` **solo** no reconstruye la BD real.)
3. `app/domain/entities/` y `app/domain/enums.py`.
4. `app/domain/interfaces/repositories.py`, `repository_base.py`, `uow.py`.
5. `app/infrastructure/database/models/` y `app/infrastructure/repositories/`.

**Ejercicio:** elegí `Pedido` y seguílo en cuatro lugares: dataclass de dominio → interfaz → modelo ORM → repositorio. Anotá qué campos existen en un lado pero no en el otro.

Cosas que vas a descubrir (y que confunden si no están dichas):

- Hay dos entidades por tabla por diseño de Clean Architecture: la del dominio y la del ORM.
- `PedidoModel` no guarda `estado_pago` ni contadores de reseñas: se calculan en el repositorio.
- `uow.py` existe pero nadie lo usa: cada repositorio hace `commit()`/`rollback()` por su cuenta.
- La cuota de Gemini/cotizaciones se controla en Postgres, no en memoria.

**Checkpoint:** ¿qué capa puede importar a cuál? Regla del repo: `domain → application → api → infrastructure`; las rutas no importan infrastructure (con alguna excepción real que vas a encontrar).

---

## Fase 5 — El flujo feliz de compra (1 día)

**Pregunta:** ¿qué pasa desde "agregar al carrito" hasta que el producto se descuenta y se emite la boleta?

Leer en orden, sin saltos:

1. `app/api/routes/cart_routes.py` → `app/application/carrito/gestionar_carrito.py`
2. `app/api/routes/pedido_routes.py` → `app/application/pedidos_pagos/crear_pedido.py`
3. `app/application/common/referencias.py` (referencia base62 del `pedido.id`)
4. `app/application/pedidos_pagos/procesar_pago.py`
5. `app/infrastructure/pagos/tuu_client.py`
6. `app/application/facturacion/emitir_documento_tributario.py` + `app/domain/facturacion.py`
7. `app/application/pedidos_pagos/cambiar_estado_pedido.py` (máquina de estados)
8. `app/infrastructure/starken/` y `app/application/pedidos_pagos/seguimiento_starken.py`

Después leé estos tests como documentación ejecutable:

- `app/tests/integration/test_pedido_pago.py` (incluye `test_descontar_stock_es_atomico_entre_hilos`)
- `app/tests/integration/test_idempotencia_pago.py`
- `app/tests/integration/test_documento_tributario.py`
- `app/tests/unit/application/pedidos_pagos/test_cambiar_estado_transiciones.py`

**Dibujá la secuencia:** front → carrito → crear pedido → `POST /pago/crear` → redirect a TUU → callback/confirmar → firma HMAC → stock → DTE → correo.

**Checkpoint — deberías poder responder:**

- ¿En qué momento se descuenta el stock y por qué solo con `x_result=completed`?
- ¿Cómo se logra idempotencia (clave en `pagos`, idempotencia `dte-<pedido_id>`)?
- ¿Cuándo se emite boleta 39 vs factura 33 y por qué el IVA es "por diferencia"?
- ¿Qué pasa si el usuario no tiene RUT?

---

## Fase 6 — Catálogo, carrito y ranking (medio día)

**Pregunta:** ¿de dónde salen las imágenes y cómo se calcula "más vendidos"?

1. `app/api/routes/catalogo_routes.py`
2. `app/application/catalogo_stock/gestionar_producto.py`
3. `app/infrastructure/repositories/producto_repository.py`
4. `app/infrastructure/storage/supabase_storage.py` e `app/infrastructure/imagenes/`
5. `app/tests/unit/application/catalogo_stock/test_gestionar_producto_mas_vendidos.py`
6. `app/tests/integration/test_mas_vendidos.py`

**Checkpoint:** el ranking solo cuenta pagos `completado`, acepta `7d|30d|todo|semana` y el frontend pide `semana`. Anotá que `gestionar_categoria.py` solo implementa `listar`; crear/actualizar/eliminar lanzan `NotImplementedError` → 501.

---

## Fase 7 — Autenticación completa (1 día)

**Pregunta:** ¿cómo se emite, rota y revoca una sesión?

Backend del gateway:

1. `gateway/domain/seguridad.py` — primitivas puras (bcrypt, TOTP, códigos, jti).
2. `gateway/application/auth.py` — todos los casos de uso. Leerlos en este orden: `iniciar_sesion` → `rotar_refresh` → `confirmar_registro` → `restablecer_contrasena` → `verificar_mfa` → `configurar/activar_mfa` → `iniciar_sesion_google`.
3. `gateway/infrastructure/token_service.py`, `repositorios.py`, `pg_pool.py`, `ddl.py`.
4. `gateway/infrastructure/google_oauth.py`, `recaptcha.py`, `correo.py`.
5. `gateway/api/routes/auth_routes.py` — los 17 endpoints y sus rate limits.

Frontend (solo lo relevante a auth, el resto va en la fase 8):

6. `apolovibes-front/src/services/api.js` — `authHeaders`, `intentarRefresh`, `request` (single-flight en 401).
7. `apolovibes-front/src/context/AuthContext.jsx` — `{token, user}` en `localStorage['apolovibes_auth']`, evento de sesión expirada.

**Checkpoint — deberías poder responder:**

- ¿Dónde vive el refresh token? (Cookie HttpOnly con `path=/api/auth`; el access token de 15 min vive en localStorage.)
- ¿Cómo se detecta reuso de refresh y qué se revoca?
- ¿Por qué el MFA devuelve un ticket en vez de tokens?
- ¿Qué valida el state de Google OAuth y cuánto dura?
- ¿Qué significa "refresh single-flight" en `api.js`?

Nota incómoda pero útil: logout/cambio de contraseña/MFA revocan **refresh**, pero los access tokens ya emitidos siguen siendo válidos hasta expirar (no hay blocklist de JWT).

---

## Fase 8 — Cotizaciones y el cotizador (medio día)

**Pregunta:** ¿cómo se pasa de una foto y unas medidas a una cotización con token firmado?

1. `app/api/routes/diseno_routes.py` (las 12 rutas).
2. `app/application/diseno/crear_solicitud_diseno.py`, `estimacion_local.py`, `firma_especificaciones.py`, `purgar_cotizaciones.py`.
3. `app/infrastructure/cotizador/cliente_cotizador.py`, `token_estimacion.py`.
4. `app/infrastructure/imagenes/` (thumbnail, validador, almacén de cotizaciones) y `app/infrastructure/storage/`.
5. Frontend: `apolovibes-front/src/pages/Cotizacion.jsx`, `services/cotizador.js`, `services/validacion-imagen.js`, `utils/optimizarImagen.js`.
6. `app/tests/unit/application/diseno/test_crear_solicitud_diseno.py` y `app/tests/integration/api/test_diseno_routes.py`.

**Aclaración importante:** `AGENTS.md` dice que `/cotizaciones` está pendiente con 501. El código real dice otra cosa: las cotizaciones están implementadas. Los 501 verdaderos son:

- `POST /api/ai/image-to-3d` y `GET /api/ai/image-to-3d/<task_id>` (`app/api/routes/llm_routes.py`).
- CRUD de categorías (`gestionar_categoria.py`).
- El código legacy de `application/disenos_personalizados/` y `application/asistente_llm/`, que no está cableado.

---

## Fase 9 — Frontend de producción (1-2 días)

**Pregunta:** ¿cómo se arma la UI y cómo consume la API?

Trabajá sobre `C:\Users\edward\Desktop\docs\tesis\apolovibes-front` (producción), **no** sobre `ApoloVibes-frontend/` (desarrollo, roto).

1. `src/main.jsx` — `HashRouter`, providers, y el hack que reescribe `?x_*` de TUU al hash.
2. `src/App.jsx` + `src/components/ProtectedRoute.jsx`, `RutaCliente.jsx`, `RutaNoAdmin.jsx`.
3. `src/services/api.js` completo (ya viste la parte de auth; ahora el resto).
4. Contextos: `AuthContext`, `CartContext` (carrito en servidor con `seqRef`), `ProductContext`, `ThemeContext`, `ToastContext`.
5. Servicios: `catalogo.js`, `supabase.js`, `products.js`, `cart.js`, `orders.js`, `payment.js`, `ventas.js`, `usuarios.js`, `reportes.js`.
6. Flujo de compra: `Home.jsx` + `hooks/useMasVendidos.js` → `ProductoDetalle.jsx` → `Carrito.jsx` → `Checkout.jsx` → `PagoRetorno.jsx`.
7. Post-venta: `MisPedidos.jsx`, `MisCotizaciones.jsx`.
8. Admin: `pages/admin/AdminLayout.jsx` → `Dashboard.jsx` → `Pedidos.jsx` → `Inventario.jsx` → `Cotizaciones.jsx` → `Usuarios.jsx` → `RegistrarVentaLocal.jsx` → `ReportesVentas.jsx`.
9. Cierre: `vite.config.js` (aborta si falta `VITE_API_URL`), `.env.production`, `public/.htaccess`.

**Checkpoint:** ¿por qué `VITE_API_URL=https://api.apolovibes3d.cl` y `.htaccess` son obligatorios en producción? (Respuesta corta: sin la URL, el refresh y las imágenes apuntan al dominio equivocado y la cookie `SameSite=Strict` se pierde; sin `.htaccess`, recargar rutas del SPA devuelve 404/503.)

Solo al final, mirá `ApoloVibes-frontend/src/App.jsx`, `services/api.js` y `services/ai-model.js` con espíritu arqueológico: sirve para entender qué quedó atrás, no para aprender el sistema actual.

---

## Fase 10 — Periférico y administración (medio día)

Leer según interés, con sus tests al lado:

- Venta local: `app/application/venta_local/gestionar_venta_local.py`, `app/api/routes/ventas_routes.py`, `app/tests/unit/api/test_ventas_routes.py`.
- Usuarios y roles: `app/application/usuarios/gestionar_usuarios.py`, `app/tests/unit/application/usuarios/test_gestionar_usuarios.py`.
- Reseñas: `app/application/resenas/gestionar_resena.py`.
- Cupones: `app/api/routes/cupon_routes.py`.
- Reportes: `app/application/reportes/gestionar_reporte.py`.
- Auditoría y notificaciones: `app/api/middleware/audit_logger.py`, `app/application/auditoria/`.
- Facturación consulta: `app/application/facturacion/consultar_documento_tributario.py`.

---

## Fase 11 — Deuda técnica y trampas (1 h, dejala para el final)

A propósito al final: si leés esto antes, vas a confundir "código viejo que queda" con "cómo funciona el sistema".

- Stubs reales: `llm_routes.py`, `application/asistente_llm/`, `application/disenos_personalizados/`, `infrastructure/tasks/llm_tasks.py`.
- `PagarCotizacion` (`application/pagar_cotizacion/`) es código muerto: usa referencia `COT-...` en vez del base62 real; el endpoint devuelve 410.
- Dos `/health` en el gateway; `health_bp` es prácticamente código muerto.
- `api/ra` es un archivo vacío trackeado.
- `app/config.py` referencia `_hay_oracle`, símbolo inexistente.
- `cupon_routes.py` lee `g.usuario_id`, que el middleware nunca setea.
- `configurar_mfa` (GET) desactiva MFA como efecto secundario.
- Codigos de registro y recuperación comparten tabla y se invalidan entre sí.
- ~~`_ip_real()` tomaba el último `X-Forwarded-For` (spoofable)~~ → corregido: usa la primera entrada (contrato de Render). El rate limit sigue en memoria (por worker, se resetea al reiniciar).
- `X-Cron-Secret` del cliente se reenvía tal cual al backend.
- `docs/ARQUITECTURA.md` dice 5/min para login (el código dice 20/min) y passlib (el código usa bcrypt directo).
- Los números de tests de `AGENTS.md` (533) y del runbook (151) están por debajo de lo que hoy se colecta (≈799, dependiendo de las dependencias opcionales).

---

## Fase 12 — Operación (opcional, 1-2 h)

- `docs/DEPLOY_RENDER_V2NET.md` (build, `.htaccess`, cookies same-site).
- `scripts/iniciar_render.sh`, `render.yaml`.
- `migrations/postgres/` (no hay Alembic activo; los incrementos son idempotentes, la base no).
- `docs/PROCEDIMIENTO-BACKUP-SUPABASE.md`, `REGISTRO-BACKUPS.md`.
- `.github/workflows/purgar-cotizaciones.yml` (el único CI real: un cron).
- `app/tests/integration/conftest.py` (guard `R0_PERMITIR_SIN_BASE`, limpieza por FK, detección de residuos).
- `tools/verificar_*.py`: **leer**, no ejecutar a ciegas; escriben filas de prueba y las borran.

---

## Consolidación: cinco ejercicios para fijar el conocimiento

1. **Diagrama de secuencia** del pago completo, incluyendo TUU, HMAC, stock y DTE.
2. **Traza real**: habilitá logs en el gateway y en el backend, hacé una request autenticada y marcá en tu diagrama cada salto.
3. **Test nuevo**: agregá un test unitario a `app/tests/unit/application/` para una regla de negocio que hayas aprendido (por ejemplo, transición de estado inválida).
4. **Contrato roto**: elegí un endpoint de `docs/ARQUITECTURA.md` §6 y verificá en código si coincide. Documentá la diferencia.
5. **Explicación oral**: explicá en 5 minutos por qué el backend confía en `X-User-Id` y qué pasaría si se expusiera `:8000` directamente.

---

## Checkpoints finales

Cuando puedas responder esto sin mirar el código, ya entendés el sistema:

1. ¿Qué tres procesos hay y cuál es la frontera de confianza entre ellos?
2. ¿Cómo llega `X-User-Id` al caso de uso y quién lo puso ahí?
3. ¿Por qué dos entidades por tabla y qué pasa si se desincronizan?
4. ¿Cuándo se descuenta el stock y cómo se evita cobrar dos veces?
5. ¿Cómo funciona la rotación de refresh y qué pasa ante un reuso?
6. ¿Por qué el carrito del front es optimista y cómo se reconcilia?
7. ¿Qué partes están realmente sin implementar y cuáles solo parecen estarlo?
8. ¿Qué pasaría si el frontend de producción se construye sin `VITE_API_URL`?

---

## Apéndice: índice de archivos esenciales

| Capa | Archivos que sí o sí tenés que leer |
|---|---|
| Entrypoints | `gateway/main.py`, `gateway/__init__.py`, `app/__init__.py`, `render.yaml` |
| Frontera | `gateway/api/routes/proxy_routes.py`, `gateway/infrastructure/proxy.py`, `app/api/middleware/auth.py`, `error_handler.py` |
| Auth | `gateway/domain/seguridad.py`, `gateway/application/auth.py`, `token_service.py`, `repositorios.py`, `auth_routes.py` |
| Dominio | `app/domain/entities/pedido.py`, `pago.py`, `producto.py`, `carrito.py`; `domain/enums.py`, `domain/facturacion.py` |
| Aplicación | `crear_pedido.py`, `procesar_pago.py`, `gestionar_carrito.py`, `gestionar_producto.py`, `crear_solicitud_diseno.py` |
| Infraestructura | `pedido_repository.py`, `producto_repository.py`, `tuu_client.py`, `openfactura_client.py`, `cliente_cotizador.py`, `supabase_storage.py` |
| Datos | `migrations/postgres/schema_completo.sql` + incrementos; `app/tests/integration/conftest.py` |
| Frontend prod | `apolovibes-front/src/main.jsx`, `App.jsx`, `services/api.js`, `context/AuthContext.jsx`, `context/CartContext.jsx` |
| Tests clave | `test_pedido_pago.py`, `test_idempotencia_pago.py`, `test_documento_tributario.py`, `test_cambiar_estado_transiciones.py` |
