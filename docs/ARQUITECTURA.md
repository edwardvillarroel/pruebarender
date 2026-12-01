# Arquitectura — ApoloVibes (estado real del código)

> Documento canónico. Última verificación: 2026-11-25 contra el código fuente de los tres repositorios.
> Reemplaza la versión de 2026-09-13, que describía un estado con Oracle y el frontend dentro del backend.
> `docs/ARQUITECTURA.md` y este archivo son copias idénticas; la fuente de verdad es el código, no este documento.
> Las secciones 5.3 y 5.4 incorporan la cadena `X-Internal-Secret`, los guards, el contrato de errores, las URLs firmadas y el flujo completo de MFA, verificados en código el 2026-11-25.

El sistema es una tienda de impresión 3D con cotizador asistido por IA. Está compuesto por **cuatro procesos desplegables** (frontend, gateway, backend y cotizador) más una base de datos PostgreSQL/Supabase. El gateway es el único punto público; el backend es interno y el cotizador solo recibe llamadas del backend. Esta separación define la frontera de confianza y explica por qué una foto del catálogo puede venir de Supabase mientras un pedido siempre pasa por el gateway.

---

## 1. Mapa rápido

| Servicio | Repositorio | Stack | Puerto | Exposición | Responsabilidad |
|---|---|---|---|---|---|
| Frontend | `D:\apolovibes-front` | React 18, Vite 8, React Router 6, Supabase JS, Three.js | 5173 (dev) / hosting estático (prod) | Público | Tienda, carrito, checkout, panel admin, visor 3D |
| Cotizador IA | `D:\Cotizador-ApoloVibes` | FastAPI, TFLite, Pillow, NumPy, slowapi | uvicorn (Render) | Privado, con `x-apolo-key` | Inferencia de material/complejidad y cálculo de precio |
| Gateway | `C:\Users\jonca\ApoloVibes\gateway` | Flask, Flask-JWT-Extended, Flask-Limiter, httpx | 3000 (dev) / `$PORT` (Render) | Público | Autenticación, refresh rotativo, CORS, rate limiting, proxy |
| Backend | `C:\Users\jonca\ApoloVibes\app` | Flask, SQLAlchemy 2, PostgreSQL/Supabase | 8000 | **Interno** | Casos de uso, reglas de negocio, integraciones |
| Datos | Supabase (prod) / Postgres 16 local (dev y tests) | PostgreSQL, Storage bucket `catalogo` | — | RLS pública solo para catálogo | Persistencia y fotos |

```
Navegador
  |-- /api/* ----------> Gateway :3000 --(X-User-Id / X-User-Rol + X-Internal-Secret)--> Backend :8000 -- PostgreSQL
  |-- PostgREST -------> Supabase (productos, categorias, producto_colores; anon + RLS)
  |-- Storage ---------> Supabase bucket `catalogo`
  `-- /api/cotizaciones/estimar ---> Backend ---> Cotizador IA (/cotizar, x-apolo-key)
```

### Servicios y repositorios: tres proyectos, cuatro procesos

El backend y el gateway viven en el **mismo repositorio y el mismo deploy** de Render, pero son dos aplicaciones Flask distintas. El cotizador es un repositorio separado. La carpeta `ApoloVibes-frontend/` dentro del backend es una copia histórica: el frontend vigente es `D:\apolovibes-front`.

---

## 2. Frontera de confianza y reglas de dependencia

1. El **gateway** es el único servicio expuesto públicamente. El backend escucha en `127.0.0.1:8000` y no debe publicarse.
2. El proxy del gateway valida el JWT con `verify_jwt_in_request(optional=True)` e inyecta `X-User-Id` (`sub`) y `X-User-Rol` (`rol`). Además inyecta `X-Internal-Secret` desde `INTERNAL_SECRET` (`gateway/infrastructure/proxy.py:29-42`), construyendo un diccionario nuevo: el cliente no puede suplantar ninguno de esos headers. `proxy_routes.py` es solo la capa de ruta; la construcción de headers ocurre un nivel abajo, en `reenviar()`.
3. El backend exige el secreto interno en sus guards (`app/api/middleware/auth.py`): si `INTERNAL_SECRET` está vacío, toda petición protegida responde 401/403 (**fail-closed**). Es defensa en profundidad, **no** una autorización para exponer el backend: el backend confía en `X-User-Id`/`X-User-Rol`, así que quien conozca el secreto puede forjar cualquier identidad o rol. Tampoco replica rate limits, MFA, rotación de refresh ni reCAPTCHA del gateway.
4. **Excepción documentada al gateway:** el catálogo público se lee directo desde Supabase con la anon key, protegido por RLS (`SELECT` para `anon` y `authenticated`). Solo lectura; nada privado pasa por PostgREST.
5. El cotizador nunca es llamado por el navegador. El backend actúa como adaptador y le envía la clave `x-apolo-key`.
6. Hay cuatro secretos distintos y no intercambiables: `INTERNAL_SECRET` (gateway → backend), `CRON_SECRET` / `X-Cron-Secret` (tareas de purga y migración, reenviado por el proxy), `APOLO_API_KEY` / `x-apolo-key` (backend → cotizador) y `UPLOAD_SIGN_SECRET` (firmas de URLs de archivos).
7. Reglas internas del backend: `api` depende de `application` y `domain`; `application` depende solo de `domain` e invoca infraestructura mediante interfaces; `domain` no importa Flask ni SQLAlchemy; `infrastructure` implementa esas interfaces; los módulos de `application` no se importan entre sí (RNF-08).

---

## 3. Frontend (`D:\apolovibes-front`)

### Stack y estructura

| Zona | Contenido | Responsabilidad |
|---|---|---|
| `src/App.jsx` | `TiendaLayout`, `Routes`, `ErrorBoundary` | Rutas públicas y `/admin` protegido por roles; `RutaCliente` y `RutaNoAdmin` filtran acceso |
| `src/pages/` | 10 páginas | Home, Categorias, ProductoDetalle, Carrito, Checkout, PagoRetorno, Cotizacion, MisPedidos, MisCotizaciones, NotFound |
| `src/pages/admin/` | 9 pantallas | Dashboard, Pedidos, Inventario, Cotizaciones, Usuarios, ReportesVentas, CuponesAdmin, RegistrarVentaLocal, AdminLayout |
| `src/components/` | 25 componentes | Navbar, Footer, ProductCard, ModelViewer, LoginModal, AvisoMfaAdmin, etc. |
| `src/context/` | 5 contexts | Auth, Cart, Product, Theme, Toast |
| `src/services/` | 14 módulos | `api.js`, `catalogo.js`, `supabase.js`, `products.js`, `cart.js`, `orders.js`, `payment.js`, `cotizador.js`, `validacion-imagen.js`, `usuarios.js`, `ventas.js`, `reportes.js`, `regiones.js`, `legal.js` |
| `src/hooks/`, `src/utils/`, `src/styles/` | 2 hooks, 5 utils, 2 hojas CSS | Lógica auxiliar y tokens de diseño |
| `public/` | `media/`, `fallback/`, `.htaccess` | Assets y reescritura SPA en cPanel |

### Cliente HTTP (`src/services/api.js`)

- `BASE_URL = ${VITE_API_URL}/api`, con fallback `/api`.
- Access token en `localStorage` (`apolovibes_auth`) enviado como `Authorization: Bearer`; refresh token en cookie HttpOnly con `credentials: 'include'`.
- `intentarRefresh()` deduplica renovaciones concurrentes con `refreshPromise`; un solo reintento del 401 y exclusión de rutas de auth.
- Timeouts: 30 s general, 120 s de subida, 60 s de refresh. Las peticiones `FormData` se instantanean y se reconstruyen para no perder el archivo al reintentar.
- Si la sesión no se puede renovar, borra el token y emite `apolovibes:sesion-expirada` para sincronizar React.
- `apiCotizador` expone `/cotizaciones/estimar` y `/cotizaciones/validar-imagen`, ambos en el backend.

### Catálogo y build

`src/services/catalogo.js` intenta Supabase primero (`productos`, `categorias`, `producto_colores`) y cae al backend si falla. Normaliza datos, resuelve fotos con `imagen_url` o URLs del endpoint de imágenes, y precarga thumbs.

`vite.config.js` aborta el build de producción si falta `VITE_API_URL`. En desarrollo, `/api` se proxya a `http://127.0.0.1:3000` usando `127.0.0.1` en vez de `localhost` para evitar el resolve IPv6 `::1`. En producción, `dist` se copia a `public_html` con `cp -a dist/.` para incluir `.htaccess`.

> El README del frontend describe una carpeta `src/data/` con mocks y una ruta `/admin/productos` que ya no existen.

---

## 4. Cotizador IA (`D:\Cotizador-ApoloVibes`)

### Stack y estructura

| Zona | Contenido | Responsabilidad |
|---|---|---|
| `main.py` | 191 líneas | Único archivo de runtime: app, modelos, endpoints y motor de precios |
| `modelo_material.tflite` + clases | `abs+`, `pla`, `pla+` | Predice material cuando el usuario no lo conoce |
| `modelo_complejidad.tflite` + clases | `complejo`, `simple` | Define el factor de ocupación |
| `modelos_v1/` | Modelos de la versión anterior | Histórico |
| `dataset/` | 48 imágenes de material, 30 de complejidad | Entrenamiento |
| `train.py`, `train_v2.py`, `convertir.py`, `medir_accuracy.py`, `probar_modelos.py`, `ver_io.py` | Pipeline offline | Entrenamiento, conversión a TFLite y validación |
| `reporte_entrenamiento.json` | CV medio 0.872 (material), 1.0 (complejidad) | Evidencia de accuracy |
| `ApoloAI/` | Repo Git vacío | Sin código activo |

### API y controles

| Endpoint | Método | Control |
|---|---|---|
| `/health`, `/` | GET | Healthchecks |
| `/cotizar` | POST | `x-apolo-key`, 1/min y 5/hour por IP, máximo 5 MB, `asyncio.Semaphore(1)` |

El semáforo existe porque TFLite no es thread-safe: serializa las inferencias. CORS permite solo `apolovibes3d.cl`, `www` y `localhost:3000`, coherente con un cliente server-to-server.

### Motor de cálculo

Densidades por material, precio por kg en CLP, factor de ocupación por complejidad, cinco perfiles de uso (`Decorativo`, `Funcional`, `Prototipo`, `Exterior`, `Otro`) con relleno/pared/velocidad/merma, costo hora máquina 600, costo base 3500 y setup 0.33 h. El flujo es: volumen de caja → volumen real → pared (18 %) + relleno (82 % × fill) → gramos con merma → tiempo → precio, con piso de 7000 CLP por pieza. La respuesta incluye material, complejidad, confianzas, gramos, horas y desglose de costos.

**Limitaciones conocidas:** no tiene base de datos, no persiste cotizaciones, no tiene tests ni configuración de deploy en el repositorio, todo el runtime está en un solo archivo y el default de `APOLO_API_KEY` es inseguro si no se configura.

---

## 5. Backend (`C:\Users\jonca\ApoloVibes`)

### 5.1 Gateway (`gateway/`)

```
gateway/
├── main.py                 → from gateway import create_app
├── __init__.py             → create_app(): CORS con credentials, JWTManager, limiter,
│                             /health, headers de seguridad, montaje opcional del SPA,
│                             verificar_esquema() read-only al arrancar
├── config.py
├── api/
│   ├── rate_limit.py
│   └── routes/
│       ├── auth_routes.py  → 17 endpoints
│       ├── proxy_routes.py → 1 endpoint, todos los métodos
│       └── health_routes.py
├── application/auth.py     → casos de uso de autenticación
├── domain/seguridad.py
└── infrastructure/         → pg_pool, repositorios, token_service, google_oauth,
                             recaptcha, correo, esquema, proxy httpx
```

Autenticación: login, refresh con rotación y detección de reuso del `jti`, logout, `me`, MFA, Google OAuth y cambio de contraseña. Access token de 15 min; refresh de 7 días en cookie HttpOnly (`path=/api/auth`, `Secure` y `SameSite` configurables). Límites: 5/min en login y 10/min en refresh, por IP.

### 5.2 Backend interno (`app/`)

```
app/
├── __init__.py             → create_app(): factory e inyección en app.config["*_SERVICE"]
├── config.py               → Config / Development / Testing; DB_BACKEND postgres|oracle
├── api/
│   ├── json_provider.py
│   ├── middleware/         → auth, error_handler, audit_logger, rate_limiter
│   └── routes/             → 10 blueprints, 71 endpoints bajo /api
├── domain/
│   ├── entities/           → 15 entidades puras
│   ├── interfaces/         → repositorios, UoW, pasarela, correo, Starken, facturación
│   └── enums.py, facturacion.py, time.py
├── application/            → 15 módulos de casos de uso
│   asistente_llm, auditoria, auth, carrito, catalogo_stock, common, diseno,
│   disenos_personalizados, facturacion, pagar_cotizacion, pedidos_pagos,
│   reportes, resenas, usuarios, venta_local
├── infrastructure/
│   ├── database/           → connection.py y 15 modelos ORM
│   ├── repositories/       → 15 archivos (incluye base e in-memory)
│   ├── cotizador/          → ClienteCotizadorIA y token_estimacion.py
│   ├── imagenes/           → validador, thumbnails, firmas de upload, almacén
│   ├── pagos/, facturacion/, starken/, llm/, correo/, storage/, tasks/
│   └── security/passwords.py
├── tests/                  → unit e integration
└── uploads/                → cotizaciones/ y modelos3d/
```

| Blueprint | Endpoints | Dominio |
|---|---:|---|
| `cart_bp` | 5 | Carrito por usuario |
| `catalogo_bp` | 15 | Productos, categorías, colores, imágenes |
| `cupon_bp` | 4 | Cupones |
| `diseno_bp` | 12 | Cotizaciones, estimación IA, avisos, purga |
| `llm_bp` | 2 | Generación 3D asíncrona |
| `pedido_bp` | 18 | Pedidos, pago TUU, seguimiento Starken, documentos |
| `reportes_bp` | 1 | Reportes de ventas |
| `resenas_bp` | 3 | Reseñas |
| `usuarios_bp` | 5 | Altas, roles, estado, baja lógica |
| `venta_bp` | 6 | Sesiones de venta local y cierre |

El factory `create_app()` instancia los casos de uso con sus repositorios y los guarda en `app.config` bajo claves como `PEDIDO_SERVICE`, `COTIZACION_SERVICE` o `VENTA_SERVICE`. Las rutas los recuperan con `current_app.config[...]`. Es un service locator explícito, no un contenedor de DI.

### 5.3 Frontera interna: proxy, guards y contrato de errores

**Proxy (`gateway/infrastructure/proxy.py`)**

- `reenviar()` construye un diccionario nuevo con `Content-Type`, `Accept`, `X-User-Id`, `X-User-Rol` y, si está configurado, `X-Internal-Secret`. No copia headers arbitrarios del cliente: la protección contra inyección es estructural. `proxy_routes.py` valida el JWT opcional y delega aquí.
- `X-Cron-Secret` sí se reenvía cuando viene del cliente; es el mecanismo de las tareas de purga y migración.
- Timeout base de 30 s. `cotizaciones/estimar` y `POST /cotizaciones` usan `COTIZADOR_IA_TIMEOUT + 10` s porque pasan por el cotizador. Ante `httpx.RequestError`, responde `502 {"mensaje": "backend no disponible"}`.
- Los headers de respuesta hacia el navegador pasan por whitelist: `content-type`, `cache-control`, `etag`, `last-modified`, `expires`, `vary`, `accept-ranges`, `content-disposition` y `location`.
- `gateway/tests/test_proxy.py:51-66` verifica que `X-Internal-Secret` **no se filtre en la respuesta** (whitelist). No hay un test que verifique la inyección del request: esa protección depende de la construcción del diccionario, no de una aserción.

**Guardas del backend (`app/api/middleware/auth.py`)**

| Guard | Condición | Respuesta si falla |
|---|---|---|
| `_es_cliente_interno_valido()` | `INTERNAL_SECRET` no vacío e igual a `X-Internal-Secret` | `False` (fail-closed) |
| `requiere_sesion()` | `X-User-Id` presente **y** secreto válido | `401 {"mensaje": "Sesión requerida"}` |
| `rol_requerido(*roles)` | secreto válido **y** `X-User-Rol in roles` | `403 {"mensaje": "No autorizado"}` |
| `usuario_confiable()` | secreto válido; si no, `None` | — |
| `usuario_actual()` / `rol_actual()` | solo leen headers, **sin validar** | — |

`usuario_actual()` y `rol_actual()` son seguros solo si la ruta además lleva `@requiere_sesion()`. Los guards están aplicados en escrituras de catálogo, carrito, pedidos, cupones, usuarios, ventas, reseñas, reportes y diseño.

**Tareas de cron (`app/api/routes/diseno_routes.py:624-649`)**

`POST /admin/cotizaciones/purgar` exige `CRON_SECRET` configurado (si no, `503`) y compara `X-Cron-Secret` con `hmac.compare_digest` (si no coincide, `401`). Acepta `dry_run`. El proxy del gateway limita esta ruta a 5 intentos por minuto y por IP (`gateway/api/routes/proxy_routes.py`); el resto de las rutas proxeadas no tiene límite.

**Contrato de errores (`app/api/middleware/error_handler.py`, registrado en `app/__init__.py:54-56`)**

Los errores gestionados por el handler usan `{"mensaje": ...}`: 400 "Solicitud inválida", 401 "No autenticado", 403 "No autorizado", 404 "Recurso no encontrado", 429 "Demasiadas solicitudes, intente más tarde", 500 "Error interno del servidor" y 501 "Endpoint no implementado". Los guards y el fallback 502 del proxy respetan el mismo formato; las rutas devuelven el mismo shape en sus respuestas de error.

**URLs firmadas de archivos**

- **Locales:** `app/infrastructure/imagenes/firmas_upload.py` emite `?exp=&sig=` con HMAC-SHA256 sobre `ruta|exp` y verifica con `hmac.compare_digest`. El secreto es `UPLOAD_SIGN_SECRET` (cae a `SECRET_KEY`) y el TTL por defecto es 86400 s, redondeado a ventanas de 3600 s, por lo que la validez efectiva puede llegar a ~25 h. `GET /api/uploads/<path>` (`diseno_routes.py:533-537`) exige la firma y responde `403 {"mensaje": "Enlace inválido o expirado."}` si no es válida.
- **Nube:** si el bucket está configurado, `servir_uploads` redirige (302) a una URL firmada de Supabase Storage generada por `url_firmada()` (`supabase_storage.py:135-165`, `POST /object/sign/...`) con `SUPABASE_SIGN_TTL_SECONDS`, default 300 s. La firma local se verifica antes de la redirección; el bucket `Cotizaciones` es privado y solo `service_role` escribe desde el servidor.
- El token de estimación de la sección 5.5 es un mecanismo distinto: protege el precio, no el acceso a archivos.

### 5.4 Autenticación y MFA

El segundo factor es **TOTP** y se valida íntegramente en el gateway, antes de emitir el JWT de sesión. El backend solo persiste `mfa_secret` y `mfa_activo` (`app/domain/entities/usuario.py`, `app/infrastructure/database/models/usuario_model.py`, `app/infrastructure/repositories/usuario_repository.py`); no verifica MFA por su cuenta.

**Alta y activación**

| Acción | Endpoint | Comportamiento |
|---|---|---|
| Generar secreto | `GET /auth/mfa/configurar` | `pyotp.random_base32()`; guarda `mfa_activo=false`; responde secreto, URI `otpauth://` y QR `data:image/png;base64` (`seguridad.py:52-65`, `auth.py:522-535`) |
| Activar | `POST /auth/mfa/activar` | Verifica TOTP con `valid_window=1` (±30 s), marca `mfa_activo=true`, revoca todos los refresh tokens, crea 8 códigos `XXXXX-XXXXX` y guarda solo hashes bcrypt. Los códigos en claro se entregan una sola vez (`auth.py:538-559`) |
| Desactivar | `POST /auth/mfa/desactivar` | Exige contraseña si la cuenta la tiene y un TOTP válido; limpia secreto y códigos y revoca sesiones (`auth.py:562-580`) |
| Regenerar respaldo | `POST /auth/mfa/codigos-respaldo` | Invalida los códigos anteriores (`auth.py:583-592`) |

Los códigos de respaldo se normalizan a mayúsculas alfanuméricas antes de hashearlos con bcrypt (`seguridad.py:87-96`).

**Login con segundo factor**

1. `POST /auth/login` (rate limit 20/min) valida bloqueo, usuario activo y contraseña, con reCAPTCHA condicional.
2. Si `mfa_activo`, `iniciar_sesion()` no construye la sesión: crea un ticket y lanza `MfaRequerido` (`auth.py:465-474`). La respuesta es 200 con `mfa_requerido: true`, `mfa_ticket` y `user`.
3. El ticket es un JWT firmado con los claims `tipo: "mfa"`, `jti`, `email` y `rol`, con TTL de 5 minutos (`token_service.py:24-35`). No es una sesión: solo acredita que pasó el primer factor.
4. `POST /auth/mfa/verificar` (rate limit 5/min) acepta el ticket en el body o en la cookie HttpOnly `mfa_ticket` (`max_age=300`, `path=/api/auth`, `auth_routes.py:106-150`). Valida firma y claim `tipo`, busca el usuario activo, prueba TOTP y luego los códigos de respaldo (comparación bcrypt y marca de usado) (`auth.py:477-514`).
5. Solo con éxito se llama a `_construir_sesion()`: access + refresh JWT con claims `rol`/`email`, refresh persistido en BD, log `mfa_ok` y borrado de la cookie `mfa_ticket` (`auth_routes.py:217-220`).

**Google OAuth**

`iniciar_sesion_google()` lanza el mismo `MfaRequerido` cuando el usuario tiene MFA (`auth.py:636-643`). El gateway guarda el ticket en la cookie HttpOnly y redirige al front con `mfa=1` (`auth_routes.py:485-487`); el front abre el modal al escuchar `apolovibes:google-mfa` o al encontrar `sessionStorage.apolovibes_mfa_pendiente`.

**Bloqueo y auditoría**

- Umbral MFA: 3 fallos → 15 minutos, sin escalado (`UMBRAL_FALLOS_MFA`, `DURACION_BLOQUEO_MFA_MINUTOS`, `auth.py:119-122`). Respuesta 429 con `espera_seg` y `mfa_requerido: false`.
- El bloqueo de password es independiente: 5 fallos con escalado 15/60/1440 minutos.
- Eventos en `logs_seguridad` con IP: `mfa_pendiente`, `mfa_ok`, `mfa_fail`, `mfa_bloqueado`, `mfa_activado`, `mfa_desactivado`.

**Frontend**

`LoginModal.jsx` guarda el ticket, cambia a `modoMfa='codigo'` y envía el código a `/auth/mfa/verificar`; con `espera_seg` deshabilita el formulario y muestra la cuenta regresiva (`148-168`, `233-247`). `api.js` excluye `/auth/mfa/verificar`, `/activar` y `/desactivar` del reintento automático por 401. `SeguridadModal.jsx` gestiona el alta/baja y `AvisoMfaAdmin.jsx` incentiva a los administradores sin MFA.

**Matiz de seguridad verificado**

`crear_ticket_mfa()` usa `create_access_token`, por lo que el ticket es un access token válido para Flask-JWT. `decodificar_ticket()` exige `tipo == "mfa"`, pero el proxy `proxy_routes.py:11-24` solo ejecuta `verify_jwt_in_request(optional=True)` y copia `sub`/`rol` sin revisar ese claim. En consecuencia, durante los 5 minutos de vigencia el ticket también sirve como Bearer contra rutas del backend y contra los endpoints `/auth/mfa/*` protegidos con `@jwt_required()`. La corrección recomendada es separar el tipo de token en un loader propio de `flask_jwt_extended` o rechazar `tipo == "mfa"` en el proxy antes de inyectar headers. No hay tests que cubran `activar_mfa`, `verificar_mfa` ni `desactivar_mfa`.

### 5.5 Flujo de cotización con IA

1. El frontend envía imagen y especificaciones a `/api/cotizaciones/estimar`.
2. El backend valida la imagen: tipo real con `filetype`, patrones incrustados sospechosos y `Image.verify()`.
3. `ClienteCotizadorIA.estimar()` hace `POST {COTIZADOR_IA_URL}/cotizar` con `x-apolo-key` y mapea la respuesta a campos `*_ia`.
4. El backend firma con `itsdangerous` un token que contiene `usuario_id`, SHA256 de la imagen, firma de especificaciones (alto, ancho, largo, unidad, cantidad, uso, material, color), los valores estimados y un TTL de 7200 s.
5. El frontend reenvía ese token al crear la cotización; el backend lo verifica antes de persistir. Así el navegador no puede inyectar un precio propio.
6. El administrador revisa la solicitud y asigna el precio final.

### 5.6 Despliegue e integraciones

`render.yaml` define un único Web Service Python 3.13.5 con `DB_BACKEND=postgres`. `scripts/iniciar_render.sh` levanta dos procesos gunicorn: backend en `127.0.0.1:8000` y gateway en `0.0.0.0:$PORT`, con healthcheck `/health`. `FRONTEND_DIST` aún apunta a la copia histórica `app/ApoloVibes-frontend/dist`.

Integraciones externas: Supabase Storage, TUU/Haulmer, OpenFactura, Resend, Starken (con modo simulación), LLM, reCAPTCHA, Google OAuth, Celery/Redis.

---

## 6. Base de datos y forma normal

### 6.1 Motores y esquema

| Entorno | Motor | Uso |
|---|---|---|
| Producción | Supabase PostgreSQL vía `DATABASE_URL` | Datos de negocio y archivos en bucket `catalogo` |
| Desarrollo | PostgreSQL 16 (`docker-compose.yaml`), `print3d_dev` | Desarrollo local |
| Tests | PostgreSQL 16, `print3d_test` | Integración y unitarios |

`migrations/postgres/schema_completo.sql` define **21 tablas base**. Las migraciones incrementales agregan `cupones` y `resenas`, por lo que el esquema effective es **23 tablas**. No hay migraciones Alembic versionadas en el repositorio: la evolución se hace con SQL idempotente en `migrations/postgres/`.

| Dominio | Tablas |
|---|---|
| Identidad y seguridad | `usuarios`, `refresh_tokens`, `codigos_respaldo`, `codigos_verificacion`, `bloqueos_login`, `logs_seguridad`, `logs_auditoria` |
| Catálogo | `categorias`, `productos`, `producto_colores` |
| Carrito | `carrito`, `carrito_items` |
| Ventas online | `pedidos`, `detalle_pedidos`, `pagos`, `documentos_tributarios`, `cupones`, `notificaciones` |
| Cotizaciones | `solicitudes_diseno` |
| Reseñas | `resenas` |
| Venta local | `sesiones_venta`, `ventas_local`, `venta_local_items` |

Migraciones relevantes: `agregar_detalle_solicitud_diseno`, `agregar_sugerencia_ia_solicitudes_diseno`, `normalizar_solicitudes_diseno_usuario_id`, `agregar_cotizacion_a_pedidos`, `agregar_descuentos_pedido`, `agregar_entrega_y_nombre`, `agregar_documentos_tributarios`, `agregar_idempotencia_pago`, `agregar_aviso_cancelacion`, `agregar_resenas`, `cupones`, `agregar_catalogo_urls` y `endurecer_catalogo_rls`.

### 6.2 Seguridad a nivel de datos

- RLS habilitado en `productos`, `categorias` y `producto_colores` con políticas `SELECT` para `anon` y `authenticated`.
- El backend usa el usuario `postgres` de `DATABASE_URL`, que bypasea RLS; por eso las escrituras de catálogo siguen pasando por el backend.
- `storage.objects` usa el bucket público `catalogo`: lectura pública, escritura y borrado solo para `service_role`.

### 6.3 Deriva entre esquema versionado y ORM

| Tabla | Situación |
|---|---|
| `solicitudes_diseno` | `schema_completo.sql` crea 8 columnas; las migraciones suman 16; el ORM tiene 21. Faltan `aviso_estado_en` y `aviso_estado_visto` en SQL versionado |
| `pedidos` | El ORM incluye `entrega`, `aviso_cancelacion_en` y `aviso_cancelacion_visto` añadidos por migraciones separadas |
| `pagos` | El ORM incluye `clave_idempotencia` y `url_intento`, agregados por `agregar_idempotencia_pago.sql` |
| `producto_colores` | `imagen_url` e `imagen_thumb_url` vienen de `agregar_catalogo_urls.sql`, no del esquema base |

Conclusión operativa: la base real de Supabase está por delante del esquema canónico. Antes de recrear un entorno desde cero hay que aplicar `schema_completo.sql` **y** todas las migraciones incrementales.

### 6.4 Forma normal

**Respuesta canónica:** *"La base está en 3FN operativa: claves primarias simples, atributos atómicos y dependencias funcionales limpias en los datos maestros. Las únicas excepciones son desnormalizaciones deliberadas y documentadas: snapshots de nombre y precio en las líneas de pedido, y agregados como totales y rating. En sentido académico estricto no es 3FN pura por esos snapshots, pero son historia de la venta, no copias del dato vigente."*

La justificación se separa en tres capas para no mezclar conceptos distintos.

**1. Lo que sí cumple 3FN**

| Forma | Estado | Evidencia |
|---|---|---|
| 1FN | Se cumple, con matices | PK simple en cada tabla, atributos atómicos, sin grupos repetitivos. `productos.specs` es JSON opaco y las imágenes `bytea` conviven con URLs |
| 2FN | Se cumple | No hay claves primarias compuestas. La unicidad compuesta está en índices: `ux_carrito_item_producto_color` con `NULLS NOT DISTINCT`, `ux_producto_colores_nombre`, `idx_pedidos_cotizacion` parcial, `idx_documentos_tributarios_pedido` parcial |
| 3FN | Se cumple en los datos maestros | Las FK (`usuario_id`, `categoria_id`, `producto_id`) llevan identidad; ningún atributo no clave depende de otro atributo no clave |

**2. Excepciones deliberadas (decisión de negocio, no deuda)**

| Caso | Por qué se guarda | Por qué no es el mismo hecho |
|---|---|---|
| `detalle_pedidos.nombre` y `precio_unitario` (`schema_completo.sql:242`, `detalle_pedido_model.py:13,16`) | Snapshot para comprobantes e historial | No es el precio *vigente* de `productos`, es el precio *cobrado en ese pedido*. Si se normalizara, una factura de 2025 cambiaría al bajar el precio en 2026 |
| `venta_local_items.nombre` y `precio_unitario` | Igual que arriba, para la venta presencial | El snapshot pertenece a la transacción, no al catálogo |
| `pedidos.total`, `subtotal` y descuentos | Comprobante y reportes | Se derivan de `detalle_pedidos`, pero dependen de la PK `pedidos.id`: son atributos derivados guardados, no dependencias transitivas dentro de la relación |
| `productos.rating` y `resenas_count` | Listados y ordenamiento | Agregado de `resenas`, depende de `productos.id`; es una caché de lectura |

En rigor académico, los snapshots son dependencias transitivas si se leen como "precio actual del producto": `producto_id → precio_unitario` y `producto_id` no es superclave de `detalle_pedidos` (su PK es `id`). Se aceptan como **excepción temporal controlada**: el hecho depende de la venta, no del catálogo. Modelar la fecha de venta como parte de la clave los devolvería a 3FN; el esquema no lo explicita y por eso se documenta la excepción.

La condición que debería cumplirse para que los derivados sean seguros es que **un solo camino de escritura** los mantenga. Si dos módulos actualizan `total` o `rating` por separado, aparece drift.

**3. Deuda que no es de forma normal**

- `codigos_verificacion` (`schema_completo.sql:33-39`) no tiene PRIMARY KEY: admite filas duplicadas y no permite razonar sobre dependencias funcionales.
- `refresh_tokens.user_id` y `codigos_respaldo.user_id` son `varchar(36)` sin FK a `usuarios.id` (UUID): integridad referencial, no NF.
- `bloqueos_login.clave` es texto con índice en `lower(clave)`, no una FK de usuario.
- Roles y estados como `varchar` con `CHECK` son una decisión de modelado, **no** una violación de BCNF ni de 3FN: un `CHECK` no crea dependencias funcionales inválidas. Se preferiría una tabla de dominio si hiciera falta metadata, auditoría o un catálogo cambiante.

**Si te preguntan en una entrevista o revisión**

- *"¿No es `precio_unitario` una dependencia transitiva?"* → Sí si se interpreta como precio vigente; no si se interpreta como precio cobrado. Depende de la venta, no del catálogo.
- *"¿Por qué no se normaliza?"* → Porque una factura de 2025 cambiaría cuando el producto baje de precio en 2026. Perder el comprobante cuesta más que la redundancia.
- *"¿Está en BCNF?"* → No se afirma. No hay evidencia de determinantes no superclave más allá de los snapshots declarados.

**Veredicto:** 3FN operativa con desnormalizaciones controladas por requerimientos de negocio; la deuda pendiente es de integridad referencial y de sincronización esquema ↔ ORM, no de forma normal.

### 6.5 Decisiones heredadas que explican el diseño actual

- Las fotos de producto se guardaron primero como BLOB en `productos` y `producto_colores`; después se agregaron thumbnails perezosos y finalmente URLs al bucket `catalogo`. Hoy conviven BLOB, URL y content type.
- Un producto puede tener N variantes de color con foto propia. Por eso dos líneas del carrito solo se fusionan si coinciden producto y color.
- La PII de las cotizaciones (`nombre`, `email`, `telefono`) se movió a `usuarios` en `normalizar_solicitudes_diseno_usuario_id.sql`; `solicitudes_diseno.usuario_id` quedó nullable con `ON DELETE SET NULL`.
- `pedidos.cotizacion_id` es única y parcial: un pedido puede venir de una cotización, pero una cotización no puede generar dos pedidos.

---

## 7. Requisitos no funcionales

| Requisito | Implementación |
|---|---|
| Rate limit en LLM y cotizador | `llm_routes.py` con límite propio; cotizador con 1/min y 5/hour por IP |
| Rate limit en gateway | Flask-Limiter: 20/min en login, 10/min en refresh, 5/min en `/auth/mfa/verificar` |
| Sanitización anti prompt-injection | `disenos_personalizados/sanitizar_input.py` y `asistente_llm/validar_prompt.py` |
| Log de acciones sensibles | `@auditar` en `api/middleware/audit_logger.py`, persiste en `logs_auditoria` |
| Módulos independientes | Regla 5 de la sección 2; casos de uso testeables por separado |
| Contraseñas | Hash con passlib/bcrypt; JWT en gateway |
| MFA | TOTP con `valid_window=1`, 8 códigos de respaldo hasheados con bcrypt, ticket de 5 minutos y bloqueo de 15 min tras 3 fallos. Se exige en el gateway antes de emitir la sesión; el backend no lo verifica |
| Cookies | `Secure`, `SameSite` y `HttpOnly` configurables; rotación con detección de reuso |
| Headers de seguridad | `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, HSTS y `Cache-Control: no-store` en JSON |
| Frontera gateway → backend | `X-Internal-Secret` inyectado por el proxy y exigido por los guards; fail-closed si `INTERNAL_SECRET` está vacío |
| Headers de petición internos | El proxy reconstruye el diccionario; el cliente no puede inyectar identidad, rol ni secreto |
| Contrato de errores | Respuestas uniformes `{"mensaje": ...}` registradas en `app/__init__.py` |
| Archivos privados | Firma HMAC-SHA256 con expiración en `/api/uploads` y URLs firmadas de Supabase Storage con TTL corto |
| Tareas administrativas | `X-Cron-Secret` comparado con `hmac.compare_digest`; `503` si no está configurado |
| Precio de cotización | Token HMAC firmado por el backend; el precio final lo fija el administrador |

---

## 8. Checklist de invariantes

- [ ] El backend no es accesible desde Internet; solo el gateway publica `/api`.
- [ ] El gateway inyecta `X-User-Id` y `X-User-Rol`; el backend rechaza peticiones sin sesión donde corresponde.
- [ ] `INTERNAL_SECRET` tiene el mismo valor en gateway y backend; si falta, las rutas protegidas fallan cerrado.
- [ ] El proxy inyecta `X-Internal-Secret` y no reenvía headers de petición del cliente; la whitelist impide filtrarlo en la respuesta.
- [ ] Todas las respuestas de error mantienen el formato `{"mensaje": ...}`.
- [ ] `/api/uploads/<path>` exige firma vigente; el bucket `Cotizaciones` es privado y solo firma el servidor.
- [ ] Las tareas de purga y migración exigen `X-Cron-Secret` y soportan `dry_run`.
- [ ] Con `mfa_activo`, `/auth/login` no emite JWT: la sesión solo se construye desde `/auth/mfa/verificar`.
- [ ] La activación del MFA revoca los refresh tokens y entrega los códigos de respaldo en claro una sola vez.
- [ ] El proxy rechaza los tokens con `tipo: "mfa"` antes de inyectar `X-User-Id`/`X-User-Rol` (hoy no lo hace; ver §9).
- [ ] El catálogo público usa Supabase con RLS; ninguna tabla privada tiene política anónima.
- [ ] El cotizador solo acepta `x-apolo-key` y serialize inferencias con el semáforo.
- [ ] El token de estimación se verifica contra usuario, SHA256 de imagen, firma de especificaciones y TTL antes de persistir.
- [ ] Los snapshots de `detalle_pedidos` y `venta_local_items` no se recalculan cuando cambia el catálogo.
- [ ] Un entorno nuevo recibe `schema_completo.sql` más todas las migraciones incrementales.
- [ ] El build del frontend falla explícitamente si falta `VITE_API_URL`.

---

## 9. Deuda y pendientes

| Ítem | Estado |
|---|---|
| Unicidad de este documento | Resuelto: raíz y `docs/` quedan idénticos |
| Comparación del secreto interno | Sin corregir: `_es_cliente_interno_valido()` usa `==` en vez de `hmac.compare_digest`; el guard de cron sí usa comparación constante |
| Cobertura del proxy | Sin corregir: `test_proxy.py` cubre el filtrado de la respuesta, pero no hay test que verifique que el cliente no pueda inyectar `X-Internal-Secret` en el request |
| Ticket MFA como access token | Sin corregir: `crear_ticket_mfa()` emite un access JWT con `tipo: "mfa"` y `proxy_routes.py` no revisa ese claim, así que el ticket sirve como Bearer durante 5 minutos |
| Tests de MFA | Sin corregir: no hay cobertura para `activar_mfa`, `verificar_mfa` ni `desactivar_mfa` |
| `_hay_oracle` en `app/config.py:40` | Sin corregir: si `DB_BACKEND=oracle` sin credenciales, lanza `NameError` en vez del `RuntimeError` previsto. No afecta producción, que usa `postgres` |
| Deriva ORM ↔ `schema_completo.sql` | Sin corregir: columnas de `solicitudes_diseno`, `pedidos`, `pagos` y `producto_colores` viven solo en migraciones |
| README del frontend desactualizado | Sin corregir: menciona mocks y rutas inexistentes |
| Cotizador sin tests ni configuración de deploy | Sin corregir; clave por defecto insegura si no se configura el entorno |
| Unicidad de escritura de agregados | Sin verificar en esta revisión: conviene confirmar que `pedidos.total` y `productos.rating` se recalculen desde un único camino de escritura |
| Facturación electrónica en producción | Pendiente: API key propia, CAF vigente, `EMISOR_*` reales y `OPENFACTURA_API_URL` apuntando a `https://api.haulmer.com` |
| Comprobante en `MisPedidos` | Pendiente: mostrar folio/tipo y descargar PDF desde `GET /api/pedidos/:id/documento{,/pdf}` |
| Dockerización de gateway y backend para desarrollo | Pendiente; producción ya usa gunicorn en Render |

---

## 10. Fuentes verificadas

- `D:\apolovibes-front`: `package.json`, `vite.config.js`, `src/App.jsx`, `src/services/api.js`, `src/services/catalogo.js`, `src/components/LoginModal.jsx`, `src/components/SeguridadModal.jsx`, `src/components/AvisoMfaAdmin.jsx`, `README.md`.
- `D:\Cotizador-ApoloVibes`: `main.py`, `requirements.txt`, `reporte_entrenamiento.json`, clasificadores TFLite.
- `C:\Users\jonca\ApoloVibes`: `app/__init__.py`, `app/config.py`, `app/api/__init__.py`, `app/api/middleware/auth.py`, `app/api/middleware/error_handler.py`, modelos ORM de `pedidos`, `pagos` y `solicitudes_diseno`, `app/api/routes/diseno_routes.py`, `app/infrastructure/imagenes/firmas_upload.py`, `app/infrastructure/storage/supabase_storage.py`, `gateway/__init__.py`, `gateway/config.py`, `gateway/api/routes/proxy_routes.py`, `gateway/api/routes/auth_routes.py`, `gateway/application/auth.py`, `gateway/domain/seguridad.py`, `gateway/infrastructure/proxy.py`, `gateway/infrastructure/token_service.py`, `gateway/infrastructure/repositorios.py`, `gateway/infrastructure/esquema.py`, `gateway/tests/test_proxy.py`, `render.yaml`, `scripts/iniciar_render.sh`, `migrations/postgres/*.sql`.
- Documentación cotejada contra código: `docs/CHECKLIST-A06-DISENO-SEGURO.md`, `docs/CHECKLIST-A08-INTEGRIDAD.md`, `docs/DEPLOY_RENDER_V2NET.md` y `docs/SGSI-INTERNO-APOLOVIBES3D.md`.
