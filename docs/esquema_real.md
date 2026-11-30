# Esquema real de PostgreSQL

Generado por `tools/volcar_esquema.py`. No editar a mano:
se regenera contra la base y refleja lo que existe de verdad.

- Base: `postgres`
- Servidor: `PostgreSQL 17.11 on x86_64-pc-linux-gnu, compiled by gcc (GCC) 15.2.0, 64-bit`
- Esquema: `public`
- Tablas: 25
- Tablas con RLS: 25

## bloqueos_login

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| id | int8 | NO |  |
| clave | varchar(255) | NO |  |
| tipo | varchar(20) | NO |  |
| fallos | numeric | NO | 0 |
| nivel | numeric | NO | 0 |
| bloqueo_hasta | timestamptz | si |  |
| creado_en | timestamptz | si | now() |
| actualizado_en | timestamptz | si | now() |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| PRIMARY KEY | bloqueos_login_pkey | PRIMARY KEY (id) |

### Indices

| Nombre | Definicion |
| --- | --- |
| bloqueos_login_clave_tipo_uq | CREATE UNIQUE INDEX bloqueos_login_clave_tipo_uq ON public.bloqueos_login USING btree (lower((clave)::text), tipo) |
| bloqueos_login_pkey | CREATE UNIQUE INDEX bloqueos_login_pkey ON public.bloqueos_login USING btree (id) |

### RLS: habilitado

_Sin policies (deny total salvo superusuario)._

## carrito

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| id | uuid | NO | gen_random_uuid() |
| usuario_id | uuid | NO |  |
| creado_en | timestamptz | NO | now() |
| actualizado_en | timestamptz | NO | now() |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| FOREIGN KEY | fk_carrito_usuario | FOREIGN KEY (usuario_id) REFERENCES usuarios(id) |
| PRIMARY KEY | carrito_pkey | PRIMARY KEY (id) |
| UNIQUE | uq_carrito_usuario | UNIQUE (usuario_id) |

### Indices

| Nombre | Definicion |
| --- | --- |
| carrito_pkey | CREATE UNIQUE INDEX carrito_pkey ON public.carrito USING btree (id) |
| uq_carrito_usuario | CREATE UNIQUE INDEX uq_carrito_usuario ON public.carrito USING btree (usuario_id) |

### RLS: habilitado

_Sin policies (deny total salvo superusuario)._

## carrito_items

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| id | uuid | NO | gen_random_uuid() |
| carrito_id | uuid | NO |  |
| producto_id | uuid | NO |  |
| cantidad | numeric | NO | 1 |
| agregado_en | timestamptz | NO | now() |
| color | varchar(50) | si |  |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| CHECK | carrito_items_cantidad_check | CHECK ((cantidad > (0)::numeric)) |
| CHECK | ck_carrito_items_color_vacio | CHECK (((color IS NULL) OR ((color)::text <> ''::text))) |
| FOREIGN KEY | fk_carrito_item_carrito | FOREIGN KEY (carrito_id) REFERENCES carrito(id) |
| FOREIGN KEY | fk_carrito_item_producto | FOREIGN KEY (producto_id) REFERENCES productos(id) |
| PRIMARY KEY | carrito_items_pkey | PRIMARY KEY (id) |

### Indices

| Nombre | Definicion |
| --- | --- |
| carrito_items_pkey | CREATE UNIQUE INDEX carrito_items_pkey ON public.carrito_items USING btree (id) |
| idx_carrito_item_producto | CREATE INDEX idx_carrito_item_producto ON public.carrito_items USING btree (producto_id) |
| ux_carrito_item_producto_color | CREATE UNIQUE INDEX ux_carrito_item_producto_color ON public.carrito_items USING btree (carrito_id, producto_id, color) NULLS NOT DISTINCT |

### RLS: habilitado

_Sin policies (deny total salvo superusuario)._

## categorias

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| id | uuid | NO | gen_random_uuid() |
| nombre | varchar(100) | NO |  |
| descripcion | text | si |  |
| imagen_url | text | si |  |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| PRIMARY KEY | categorias_pkey | PRIMARY KEY (id) |
| UNIQUE | uq_categorias_nombre | UNIQUE (nombre) |

### Indices

| Nombre | Definicion |
| --- | --- |
| categorias_pkey | CREATE UNIQUE INDEX categorias_pkey ON public.categorias USING btree (id) |
| uq_categorias_nombre | CREATE UNIQUE INDEX uq_categorias_nombre ON public.categorias USING btree (nombre) |

### RLS: habilitado

| Policy | Comando | Roles | USING | WITH CHECK |
| --- | --- | --- | --- | --- |
| categorias publicas | SELECT | anon, authenticated | true |  |

## codigos_respaldo

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| id | int8 | NO |  |
| user_id | varchar(36) | NO |  |
| codigo_hash | varchar(255) | NO |  |
| usado | bool | NO | false |
| creado_en | timestamptz | si | now() |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| PRIMARY KEY | codigos_respaldo_pkey | PRIMARY KEY (id) |

### Indices

| Nombre | Definicion |
| --- | --- |
| codigos_respaldo_pkey | CREATE UNIQUE INDEX codigos_respaldo_pkey ON public.codigos_respaldo USING btree (id) |

### RLS: habilitado

_Sin policies (deny total salvo superusuario)._

## codigos_verificacion

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| email | varchar(255) | NO |  |
| codigo_hash | varchar(255) | NO |  |
| expira_en | timestamptz | NO |  |
| usado | bool | NO | false |
| creado_en | timestamptz | si | now() |

### Constraints

_Sin constraints._

### Indices

_Sin indices._

### RLS: habilitado

_Sin policies (deny total salvo superusuario)._

## cupones

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| id | uuid | NO | gen_random_uuid() |
| codigo | varchar(30) | NO |  |
| tipo | varchar(10) | NO | 'porcentaje'::character varying |
| valor | numeric(10,2) | NO |  |
| activo | bool | NO | true |
| uso_unico | bool | NO | false |
| usado | bool | NO | false |
| usado_por | uuid | si |  |
| usado_en | timestamptz | si |  |
| creado_por | uuid | si |  |
| creado_en | timestamptz | NO | now() |
| descripcion | varchar(255) | si |  |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| CHECK | chk_cupones_tipo | CHECK (((tipo)::text = ANY ((ARRAY['porcentaje'::character varying, 'monto'::character varying])::text[]))) |
| CHECK | chk_cupones_valor | CHECK ((valor > (0)::numeric)) |
| FOREIGN KEY | cupones_creado_por_fkey | FOREIGN KEY (creado_por) REFERENCES usuarios(id) |
| FOREIGN KEY | cupones_usado_por_fkey | FOREIGN KEY (usado_por) REFERENCES usuarios(id) |
| PRIMARY KEY | cupones_pkey | PRIMARY KEY (id) |
| UNIQUE | cupones_codigo_key | UNIQUE (codigo) |

### Indices

| Nombre | Definicion |
| --- | --- |
| cupones_codigo_key | CREATE UNIQUE INDEX cupones_codigo_key ON public.cupones USING btree (codigo) |
| cupones_pkey | CREATE UNIQUE INDEX cupones_pkey ON public.cupones USING btree (id) |
| idx_cupones_activo | CREATE INDEX idx_cupones_activo ON public.cupones USING btree (activo) |
| idx_cupones_codigo | CREATE INDEX idx_cupones_codigo ON public.cupones USING btree (codigo) |

### RLS: habilitado

_Sin policies (deny total salvo superusuario)._

## detalle_pedidos

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| id | uuid | NO | gen_random_uuid() |
| pedido_id | uuid | NO |  |
| producto_id | uuid | si |  |
| cantidad | numeric | NO |  |
| precio_unitario | numeric(10,2) | NO |  |
| color | varchar(50) | si |  |
| nombre | varchar(150) | si |  |
| precio_original | numeric(10,2) | si |  |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| CHECK | detalle_pedidos_cantidad_check | CHECK ((cantidad > (0)::numeric)) |
| CHECK | detalle_pedidos_precio_unitario_check | CHECK ((precio_unitario >= (0)::numeric)) |
| FOREIGN KEY | fk_detalle_pedido | FOREIGN KEY (pedido_id) REFERENCES pedidos(id) |
| FOREIGN KEY | fk_detalle_producto | FOREIGN KEY (producto_id) REFERENCES productos(id) |
| PRIMARY KEY | detalle_pedidos_pkey | PRIMARY KEY (id) |

### Indices

| Nombre | Definicion |
| --- | --- |
| detalle_pedidos_pkey | CREATE UNIQUE INDEX detalle_pedidos_pkey ON public.detalle_pedidos USING btree (id) |
| idx_detalle_pedido | CREATE INDEX idx_detalle_pedido ON public.detalle_pedidos USING btree (pedido_id) |
| idx_detalle_producto | CREATE INDEX idx_detalle_producto ON public.detalle_pedidos USING btree (producto_id) |

### RLS: habilitado

_Sin policies (deny total salvo superusuario)._

## documentos_tributarios

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| id | uuid | NO | gen_random_uuid() |
| pedido_id | uuid | si |  |
| tipo_dte | int2 | NO |  |
| estado | varchar(20) | NO | 'pendiente'::character varying |
| clave_idempotencia | varchar(120) | NO |  |
| folio | int4 | si |  |
| token | varchar(120) | si |  |
| rut_emisor | varchar(20) | NO |  |
| rut_receptor | varchar(20) | NO |  |
| razon_social_receptor | varchar(200) | si |  |
| giro_receptor | varchar(200) | si |  |
| direccion_receptor | varchar(300) | si |  |
| comuna_receptor | varchar(120) | si |  |
| monto_neto | int4 | NO | 0 |
| iva | int4 | NO | 0 |
| monto_total | int4 | NO | 0 |
| fecha_emision | date | si |  |
| error | text | si |  |
| pdf | bytea | si |  |
| creado_en | timestamptz | NO | now() |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| CHECK | ck_documentos_tributarios_estado | CHECK (((estado)::text = ANY ((ARRAY['pendiente'::character varying, 'emitido'::character varying, 'error'::character varying])::text[]))) |
| CHECK | ck_documentos_tributarios_tipo_dte | CHECK ((tipo_dte = ANY (ARRAY[33, 39]))) |
| FOREIGN KEY | documentos_tributarios_pedido_id_fkey | FOREIGN KEY (pedido_id) REFERENCES pedidos(id) ON DELETE CASCADE |
| PRIMARY KEY | documentos_tributarios_pkey | PRIMARY KEY (id) |

### Indices

| Nombre | Definicion |
| --- | --- |
| documentos_tributarios_pkey | CREATE UNIQUE INDEX documentos_tributarios_pkey ON public.documentos_tributarios USING btree (id) |
| idx_documentos_tributarios_estado | CREATE INDEX idx_documentos_tributarios_estado ON public.documentos_tributarios USING btree (estado) |
| idx_documentos_tributarios_idem | CREATE UNIQUE INDEX idx_documentos_tributarios_idem ON public.documentos_tributarios USING btree (clave_idempotencia) |
| idx_documentos_tributarios_pedido | CREATE UNIQUE INDEX idx_documentos_tributarios_pedido ON public.documentos_tributarios USING btree (pedido_id) WHERE (pedido_id IS NOT NULL) |

### RLS: habilitado

_Sin policies (deny total salvo superusuario)._

## keepalive

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| id | int4 | NO | 1 |
| pinged_at | timestamptz | NO | now() |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| CHECK | keepalive_una_fila | CHECK ((id = 1)) |
| PRIMARY KEY | keepalive_pkey | PRIMARY KEY (id) |

### Indices

| Nombre | Definicion |
| --- | --- |
| keepalive_pkey | CREATE UNIQUE INDEX keepalive_pkey ON public.keepalive USING btree (id) |

### RLS: habilitado

| Policy | Comando | Roles | USING | WITH CHECK |
| --- | --- | --- | --- | --- |
| keepalive_lectura | SELECT | anon | true |  |

## logs_auditoria

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| id | uuid | NO | gen_random_uuid() |
| usuario_id | uuid | si |  |
| accion | varchar(100) | NO |  |
| entidad_tipo | varchar(50) | NO |  |
| entidad_id | varchar(50) | si |  |
| detalle | text | si |  |
| ip | varchar(45) | si |  |
| creado_en | timestamptz | NO | now() |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| FOREIGN KEY | fk_log_usuario | FOREIGN KEY (usuario_id) REFERENCES usuarios(id) |
| PRIMARY KEY | logs_auditoria_pkey | PRIMARY KEY (id) |

### Indices

| Nombre | Definicion |
| --- | --- |
| idx_log_creado | CREATE INDEX idx_log_creado ON public.logs_auditoria USING btree (creado_en) |
| idx_log_entidad | CREATE INDEX idx_log_entidad ON public.logs_auditoria USING btree (entidad_tipo, entidad_id) |
| idx_log_usuario | CREATE INDEX idx_log_usuario ON public.logs_auditoria USING btree (usuario_id) |
| logs_auditoria_pkey | CREATE UNIQUE INDEX logs_auditoria_pkey ON public.logs_auditoria USING btree (id) |

### RLS: habilitado

_Sin policies (deny total salvo superusuario)._

## logs_seguridad

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| id | int8 | NO |  |
| evento | varchar(50) | NO |  |
| user_id | varchar(36) | si |  |
| ip | varchar(45) | si |  |
| detalle | varchar(500) | si |  |
| creado_en | timestamptz | si | now() |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| PRIMARY KEY | logs_seguridad_pkey | PRIMARY KEY (id) |

### Indices

| Nombre | Definicion |
| --- | --- |
| logs_seguridad_pkey | CREATE UNIQUE INDEX logs_seguridad_pkey ON public.logs_seguridad USING btree (id) |

### RLS: habilitado

_Sin policies (deny total salvo superusuario)._

## migraciones_aplicadas

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| archivo | varchar(120) | NO |  |
| aplicado_en | timestamptz | NO | now() |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| PRIMARY KEY | migraciones_aplicadas_pkey | PRIMARY KEY (archivo) |

### Indices

| Nombre | Definicion |
| --- | --- |
| migraciones_aplicadas_pkey | CREATE UNIQUE INDEX migraciones_aplicadas_pkey ON public.migraciones_aplicadas USING btree (archivo) |

### RLS: habilitado

_Sin policies (deny total salvo superusuario)._

## notificaciones

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| id | uuid | NO | gen_random_uuid() |
| usuario_id | uuid | NO |  |
| tipo | varchar(50) | NO |  |
| canal | varchar(20) | NO | 'email'::character varying |
| asunto | varchar(255) | si |  |
| contenido | text | si |  |
| leida | bool | NO | false |
| creado_en | timestamptz | NO | now() |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| CHECK | notificaciones_canal_check | CHECK (((canal)::text = ANY ((ARRAY['email'::character varying, 'sms'::character varying, 'push'::character varying])::text[]))) |
| FOREIGN KEY | fk_notif_usuario | FOREIGN KEY (usuario_id) REFERENCES usuarios(id) |
| PRIMARY KEY | notificaciones_pkey | PRIMARY KEY (id) |

### Indices

| Nombre | Definicion |
| --- | --- |
| idx_notif_leida | CREATE INDEX idx_notif_leida ON public.notificaciones USING btree (leida) |
| idx_notif_usuario | CREATE INDEX idx_notif_usuario ON public.notificaciones USING btree (usuario_id) |
| notificaciones_pkey | CREATE UNIQUE INDEX notificaciones_pkey ON public.notificaciones USING btree (id) |

### RLS: habilitado

_Sin policies (deny total salvo superusuario)._

## pagos

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| id | uuid | NO | gen_random_uuid() |
| pedido_id | uuid | NO |  |
| monto | numeric(10,2) | NO |  |
| proveedor | varchar(50) | NO |  |
| token | varchar(255) | si |  |
| estado | varchar(30) | NO | 'pendiente'::character varying |
| creado_en | timestamptz | NO | now() |
| clave_idempotencia | varchar(100) | si |  |
| url_intento | varchar(500) | si |  |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| CHECK | pagos_estado_check | CHECK (((estado)::text = ANY ((ARRAY['pendiente'::character varying, 'autorizado'::character varying, 'completado'::character varying, 'fallido'::character varying, 'reembolsado'::character varying])::text[]))) |
| CHECK | pagos_monto_check | CHECK ((monto >= (0)::numeric)) |
| FOREIGN KEY | fk_pago_pedido | FOREIGN KEY (pedido_id) REFERENCES pedidos(id) |
| PRIMARY KEY | pagos_pkey | PRIMARY KEY (id) |

### Indices

| Nombre | Definicion |
| --- | --- |
| idx_pago_estado | CREATE INDEX idx_pago_estado ON public.pagos USING btree (estado) |
| idx_pago_idempotencia | CREATE UNIQUE INDEX idx_pago_idempotencia ON public.pagos USING btree (clave_idempotencia) WHERE ((clave_idempotencia IS NOT NULL) AND ((estado)::text = 'pendiente'::text)) |
| idx_pago_pedido | CREATE INDEX idx_pago_pedido ON public.pagos USING btree (pedido_id) |
| pagos_pkey | CREATE UNIQUE INDEX pagos_pkey ON public.pagos USING btree (id) |

### RLS: habilitado

_Sin policies (deny total salvo superusuario)._

## pedidos

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| id | uuid | NO | gen_random_uuid() |
| usuario_id | uuid | NO |  |
| estado | varchar(30) | NO | 'pendiente'::character varying |
| total | numeric(10,2) | NO | 0 |
| direccion_envio | text | si |  |
| creado_en | timestamptz | NO | now() |
| codigo_seguimiento | varchar(50) | si |  |
| estado_seguimiento | varchar(100) | si |  |
| seguimiento_actualizado_en | timestamptz | si |  |
| entrega | varchar(20) | si | 'retiro'::character varying |
| transportista | varchar(30) | si |  |
| tipo_documento | varchar(20) | si |  |
| subtotal | numeric(10,2) | si |  |
| descuento_productos | numeric(10,2) | NO | 0 |
| descuento_cupon | numeric(10,2) | NO | 0 |
| cupon_codigo | varchar(30) | si |  |
| aviso_cancelacion_en | timestamptz | si |  |
| aviso_cancelacion_visto | bool | NO | false |
| cotizacion_id | uuid | si |  |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| CHECK | pedidos_estado_check | CHECK (((estado)::text = ANY ((ARRAY['pendiente'::character varying, 'en_produccion'::character varying, 'enviado'::character varying, 'entregado'::character varying, 'cancelado'::character varying])::text[]))) |
| CHECK | pedidos_total_check | CHECK ((total >= (0)::numeric)) |
| FOREIGN KEY | fk_pedido_cotizacion | FOREIGN KEY (cotizacion_id) REFERENCES solicitudes_diseno(id) |
| FOREIGN KEY | fk_pedido_usuario | FOREIGN KEY (usuario_id) REFERENCES usuarios(id) |
| PRIMARY KEY | pedidos_pkey | PRIMARY KEY (id) |

### Indices

| Nombre | Definicion |
| --- | --- |
| idx_pedido_creado | CREATE INDEX idx_pedido_creado ON public.pedidos USING btree (creado_en) |
| idx_pedido_estado | CREATE INDEX idx_pedido_estado ON public.pedidos USING btree (estado) |
| idx_pedido_usuario | CREATE INDEX idx_pedido_usuario ON public.pedidos USING btree (usuario_id) |
| idx_pedidos_cotizacion | CREATE UNIQUE INDEX idx_pedidos_cotizacion ON public.pedidos USING btree (cotizacion_id) WHERE (cotizacion_id IS NOT NULL) |
| pedidos_pkey | CREATE UNIQUE INDEX pedidos_pkey ON public.pedidos USING btree (id) |

### RLS: habilitado

_Sin policies (deny total salvo superusuario)._

## producto_colores

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| id | uuid | NO |  |
| producto_id | uuid | NO |  |
| nombre | varchar(50) | NO |  |
| imagen_bytes | bytea | si |  |
| imagen_content_type | varchar(50) | si |  |
| orden | int4 | NO | 0 |
| creado_en | timestamptz | NO | now() |
| imagen_thumb_bytes | bytea | si |  |
| imagen_thumb_content_type | varchar(50) | si |  |
| imagen_url | text | si |  |
| imagen_thumb_url | text | si |  |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| FOREIGN KEY | fk_producto_colores_producto | FOREIGN KEY (producto_id) REFERENCES productos(id) |
| PRIMARY KEY | pk_producto_colores | PRIMARY KEY (id) |

### Indices

| Nombre | Definicion |
| --- | --- |
| ix_producto_colores_producto | CREATE INDEX ix_producto_colores_producto ON public.producto_colores USING btree (producto_id) |
| pk_producto_colores | CREATE UNIQUE INDEX pk_producto_colores ON public.producto_colores USING btree (id) |
| ux_producto_colores_nombre | CREATE UNIQUE INDEX ux_producto_colores_nombre ON public.producto_colores USING btree (producto_id, nombre) |

### RLS: habilitado

| Policy | Comando | Roles | USING | WITH CHECK |
| --- | --- | --- | --- | --- |
| producto_colores publicos | SELECT | anon, authenticated | (EXISTS ( SELECT 1    FROM productos p   WHERE ((p.id = producto_colores.producto_id) AND (p.activo = true)))) |  |

## productos

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| id | uuid | NO | gen_random_uuid() |
| categoria_id | uuid | NO |  |
| nombre | varchar(150) | NO |  |
| descripcion | text | si |  |
| precio | numeric(10,2) | NO |  |
| stock | numeric | NO | 0 |
| imagen | varchar(500) | si |  |
| activo | bool | NO | true |
| creado_en | timestamptz | NO | now() |
| imagen_bytes | bytea | si |  |
| imagen_content_type | varchar(50) | si |  |
| specs | text | si |  |
| descuento | numeric | si |  |
| badge | varchar(50) | si |  |
| precio_original | numeric | si |  |
| rating | numeric | si |  |
| material | varchar(100) | si |  |
| tamano | varchar(100) | si |  |
| color | varchar(100) | si |  |
| imagen_thumb_bytes | bytea | si |  |
| imagen_thumb_content_type | varchar(50) | si |  |
| nuevo_lanzamiento | bool | NO | false |
| stock_minimo | numeric | si |  |
| aviso_stock_enviado | bool | NO | false |
| resenas_count | int4 | NO | 0 |
| aviso_stock_notificado_en | timestamptz | si |  |
| imagen_url | text | si |  |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| CHECK | productos_precio_check | CHECK ((precio >= (0)::numeric)) |
| CHECK | productos_stock_check | CHECK ((stock >= (0)::numeric)) |
| FOREIGN KEY | fk_producto_categoria | FOREIGN KEY (categoria_id) REFERENCES categorias(id) |
| PRIMARY KEY | productos_pkey | PRIMARY KEY (id) |

### Indices

| Nombre | Definicion |
| --- | --- |
| idx_producto_activo | CREATE INDEX idx_producto_activo ON public.productos USING btree (activo) |
| idx_producto_categoria | CREATE INDEX idx_producto_categoria ON public.productos USING btree (categoria_id) |
| productos_pkey | CREATE UNIQUE INDEX productos_pkey ON public.productos USING btree (id) |

### RLS: habilitado

| Policy | Comando | Roles | USING | WITH CHECK |
| --- | --- | --- | --- | --- |
| productos publicos | SELECT | anon, authenticated | (activo = true) |  |

## refresh_tokens

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| jti | varchar(36) | NO |  |
| user_id | varchar(36) | NO |  |
| expira_en | timestamptz | NO |  |
| revocado | bool | NO | false |
| ip | varchar(45) | si |  |
| user_agent | varchar(255) | si |  |
| creado_en | timestamptz | si | now() |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| PRIMARY KEY | refresh_tokens_pkey | PRIMARY KEY (jti) |

### Indices

| Nombre | Definicion |
| --- | --- |
| refresh_tokens_pkey | CREATE UNIQUE INDEX refresh_tokens_pkey ON public.refresh_tokens USING btree (jti) |

### RLS: habilitado

_Sin policies (deny total salvo superusuario)._

## resenas

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| id | uuid | NO | gen_random_uuid() |
| usuario_id | uuid | NO |  |
| pedido_id | uuid | NO |  |
| producto_id | uuid | NO |  |
| estrellas | numeric | NO |  |
| creado_en | timestamptz | NO | now() |
| actualizado_en | timestamptz | si |  |
| comentario | text | si |  |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| CHECK | resenas_estrellas_check | CHECK (((estrellas >= (1)::numeric) AND (estrellas <= (5)::numeric))) |
| FOREIGN KEY | resenas_pedido_id_fkey | FOREIGN KEY (pedido_id) REFERENCES pedidos(id) |
| FOREIGN KEY | resenas_producto_id_fkey | FOREIGN KEY (producto_id) REFERENCES productos(id) |
| FOREIGN KEY | resenas_usuario_id_fkey | FOREIGN KEY (usuario_id) REFERENCES usuarios(id) |
| PRIMARY KEY | resenas_pkey | PRIMARY KEY (id) |
| UNIQUE | resenas_usuario_id_pedido_id_producto_id_key | UNIQUE (usuario_id, pedido_id, producto_id) |

### Indices

| Nombre | Definicion |
| --- | --- |
| idx_resenas_pedido | CREATE INDEX idx_resenas_pedido ON public.resenas USING btree (pedido_id) |
| idx_resenas_producto | CREATE INDEX idx_resenas_producto ON public.resenas USING btree (producto_id) |
| resenas_pkey | CREATE UNIQUE INDEX resenas_pkey ON public.resenas USING btree (id) |
| resenas_usuario_id_pedido_id_producto_id_key | CREATE UNIQUE INDEX resenas_usuario_id_pedido_id_producto_id_key ON public.resenas USING btree (usuario_id, pedido_id, producto_id) |

### RLS: habilitado

_Sin policies (deny total salvo superusuario)._

## sesiones_venta

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| id | uuid | NO |  |
| lugar | varchar(150) | NO |  |
| fecha | date | NO |  |
| estado | varchar(20) | NO |  |
| usuario_id | uuid | NO |  |
| creado_en | timestamptz | NO |  |
| cerrada_en | timestamptz | si |  |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| FOREIGN KEY | fk_sesiones_venta_usuario | FOREIGN KEY (usuario_id) REFERENCES usuarios(id) |
| PRIMARY KEY | pk_sesiones_venta | PRIMARY KEY (id) |

### Indices

| Nombre | Definicion |
| --- | --- |
| ix_sesiones_venta_usuario | CREATE INDEX ix_sesiones_venta_usuario ON public.sesiones_venta USING btree (usuario_id) |
| pk_sesiones_venta | CREATE UNIQUE INDEX pk_sesiones_venta ON public.sesiones_venta USING btree (id) |
| uq_sesiones_venta_abierta_usuario_fecha | CREATE UNIQUE INDEX uq_sesiones_venta_abierta_usuario_fecha ON public.sesiones_venta USING btree (usuario_id, fecha) WHERE ((estado)::text = 'abierta'::text) |

### RLS: habilitado

_Sin policies (deny total salvo superusuario)._

## solicitudes_diseno

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| id | uuid | NO | gen_random_uuid() |
| usuario_id | uuid | si |  |
| material | varchar(30) | NO |  |
| descripcion | text | NO |  |
| estado | varchar(30) | NO | 'pendiente'::character varying |
| imagen | varchar(500) | si |  |
| modelo_url | varchar(500) | si |  |
| precio | numeric(10,2) | si |  |
| creado_en | timestamptz | NO | now() |
| alto | numeric(8,2) | si |  |
| ancho | numeric(8,2) | si |  |
| largo | numeric(8,2) | si |  |
| unidad | varchar(10) | si | 'cm'::character varying |
| cantidad | int4 | NO | 1 |
| uso | varchar(30) | si |  |
| color | varchar(60) | si |  |
| material_sugerido_ia | varchar(50) | si |  |
| complejidad_ia | varchar(50) | si |  |
| gramos_estimados_ia | numeric(10,2) | si |  |
| tiempo_estimado_horas_ia | numeric(10,2) | si |  |
| precio_estimado_ia | numeric(12,0) | si |  |
| confianza_material_ia | numeric(4,2) | si |  |
| confianza_complejidad_ia | numeric(4,2) | si |  |
| ia_calculado_en | timestamptz | si |  |
| ia_origen | varchar(50) | si |  |
| aviso_estado_en | timestamptz | si |  |
| aviso_estado_visto | bool | NO | false |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| CHECK | solicitudes_diseno_cantidad_check | CHECK ((cantidad >= 1)) |
| CHECK | solicitudes_diseno_estado_check | CHECK (((estado)::text = ANY ((ARRAY['pendiente'::character varying, 'aprobada'::character varying, 'rechazada'::character varying])::text[]))) |
| CHECK | solicitudes_diseno_material_check | CHECK (((material)::text = ANY ((ARRAY['PLA'::character varying, 'PLA+'::character varying, 'ABS+'::character varying, 'ABS'::character varying, 'PETG'::character varying, 'Resina'::character varying, 'No estoy seguro'::character varying])::text[]))) |
| CHECK | solicitudes_diseno_precio_check | CHECK ((precio >= (0)::numeric)) |
| FOREIGN KEY | fk_solicitudes_usuario | FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE SET NULL |
| PRIMARY KEY | solicitudes_diseno_pkey | PRIMARY KEY (id) |

### Indices

| Nombre | Definicion |
| --- | --- |
| idx_solicitud_estado | CREATE INDEX idx_solicitud_estado ON public.solicitudes_diseno USING btree (estado) |
| idx_solicitud_usuario | CREATE INDEX idx_solicitud_usuario ON public.solicitudes_diseno USING btree (usuario_id) |
| solicitudes_diseno_pkey | CREATE UNIQUE INDEX solicitudes_diseno_pkey ON public.solicitudes_diseno USING btree (id) |

### RLS: habilitado

_Sin policies (deny total salvo superusuario)._

## usuarios

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| id | uuid | NO | gen_random_uuid() |
| email | varchar(255) | NO |  |
| password_hash | varchar(255) | NO |  |
| nombre | varchar(100) | NO |  |
| apellido | varchar(100) | si |  |
| telefono | varchar(30) | si |  |
| rol | varchar(20) | NO | 'cliente'::character varying |
| activo | bool | NO | true |
| creado_en | timestamptz | NO | now() |
| auth_provider | varchar(20) | NO | 'local'::character varying |
| google_sub | varchar(255) | si |  |
| mfa_secret | varchar(64) | si |  |
| mfa_activo | bool | NO | false |
| direccion | varchar(255) | si |  |
| numero | varchar(20) | si |  |
| departamento | varchar(50) | si |  |
| comuna | varchar(100) | si |  |
| region | varchar(100) | si |  |
| ciudad | varchar(100) | si |  |
| codigo_postal | varchar(20) | si |  |
| password_configurada | bool | NO | true |
| eliminado_en | timestamptz | si |  |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| CHECK | ck_usuarios_apellido | CHECK ((((rol)::text <> 'cliente'::text) OR (apellido IS NOT NULL))) |
| CHECK | usuarios_rol_check | CHECK (((rol)::text = ANY ((ARRAY['admin'::character varying, 'cliente'::character varying, 'empleado'::character varying])::text[]))) |
| PRIMARY KEY | usuarios_pkey | PRIMARY KEY (id) |
| UNIQUE | uq_usuarios_email | UNIQUE (email) |

### Indices

| Nombre | Definicion |
| --- | --- |
| idx_usuarios_rol | CREATE INDEX idx_usuarios_rol ON public.usuarios USING btree (rol) |
| uq_usuarios_email | CREATE UNIQUE INDEX uq_usuarios_email ON public.usuarios USING btree (email) |
| usuarios_pkey | CREATE UNIQUE INDEX usuarios_pkey ON public.usuarios USING btree (id) |

### RLS: habilitado

_Sin policies (deny total salvo superusuario)._

## venta_local_items

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| id | uuid | NO |  |
| venta_id | uuid | NO |  |
| producto_id | uuid | NO |  |
| nombre | varchar(200) | NO |  |
| cantidad | int8 | NO |  |
| precio_unitario | int8 | NO |  |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| FOREIGN KEY | fk_items_producto | FOREIGN KEY (producto_id) REFERENCES productos(id) |
| FOREIGN KEY | fk_items_venta | FOREIGN KEY (venta_id) REFERENCES ventas_local(id) |
| PRIMARY KEY | pk_venta_local_items | PRIMARY KEY (id) |

### Indices

| Nombre | Definicion |
| --- | --- |
| ix_items_producto | CREATE INDEX ix_items_producto ON public.venta_local_items USING btree (producto_id) |
| ix_items_venta | CREATE INDEX ix_items_venta ON public.venta_local_items USING btree (venta_id) |
| pk_venta_local_items | CREATE UNIQUE INDEX pk_venta_local_items ON public.venta_local_items USING btree (id) |

### RLS: habilitado

_Sin policies (deny total salvo superusuario)._

## ventas_local

### Columnas

| Columna | Tipo | NULL | Default |
| --- | --- | --- | --- |
| id | uuid | NO |  |
| sesion_id | uuid | NO |  |
| medio_pago | varchar(20) | NO |  |
| total | int8 | NO |  |
| creado_en | timestamptz | NO |  |
| usuario_id | uuid | si |  |

### Constraints

| Tipo | Nombre | Definicion |
| --- | --- | --- |
| FOREIGN KEY | fk_ventas_local_sesion | FOREIGN KEY (sesion_id) REFERENCES sesiones_venta(id) |
| FOREIGN KEY | fk_ventas_local_usuario | FOREIGN KEY (usuario_id) REFERENCES usuarios(id) |
| PRIMARY KEY | pk_ventas_local | PRIMARY KEY (id) |

### Indices

| Nombre | Definicion |
| --- | --- |
| ix_ventas_local_sesion | CREATE INDEX ix_ventas_local_sesion ON public.ventas_local USING btree (sesion_id) |
| ix_ventas_local_usuario | CREATE INDEX ix_ventas_local_usuario ON public.ventas_local USING btree (usuario_id) |
| pk_ventas_local | CREATE UNIQUE INDEX pk_ventas_local ON public.ventas_local USING btree (id) |

### RLS: habilitado

_Sin policies (deny total salvo superusuario)._

## Resumen de FKs

| Tabla | Nombre | Definicion |
| --- | --- | --- |
| carrito | fk_carrito_usuario | FOREIGN KEY (usuario_id) REFERENCES usuarios(id) |
| carrito_items | fk_carrito_item_carrito | FOREIGN KEY (carrito_id) REFERENCES carrito(id) |
| carrito_items | fk_carrito_item_producto | FOREIGN KEY (producto_id) REFERENCES productos(id) |
| cupones | cupones_creado_por_fkey | FOREIGN KEY (creado_por) REFERENCES usuarios(id) |
| cupones | cupones_usado_por_fkey | FOREIGN KEY (usado_por) REFERENCES usuarios(id) |
| detalle_pedidos | fk_detalle_pedido | FOREIGN KEY (pedido_id) REFERENCES pedidos(id) |
| detalle_pedidos | fk_detalle_producto | FOREIGN KEY (producto_id) REFERENCES productos(id) |
| documentos_tributarios | documentos_tributarios_pedido_id_fkey | FOREIGN KEY (pedido_id) REFERENCES pedidos(id) ON DELETE CASCADE |
| logs_auditoria | fk_log_usuario | FOREIGN KEY (usuario_id) REFERENCES usuarios(id) |
| notificaciones | fk_notif_usuario | FOREIGN KEY (usuario_id) REFERENCES usuarios(id) |
| pagos | fk_pago_pedido | FOREIGN KEY (pedido_id) REFERENCES pedidos(id) |
| pedidos | fk_pedido_cotizacion | FOREIGN KEY (cotizacion_id) REFERENCES solicitudes_diseno(id) |
| pedidos | fk_pedido_usuario | FOREIGN KEY (usuario_id) REFERENCES usuarios(id) |
| producto_colores | fk_producto_colores_producto | FOREIGN KEY (producto_id) REFERENCES productos(id) |
| productos | fk_producto_categoria | FOREIGN KEY (categoria_id) REFERENCES categorias(id) |
| resenas | resenas_pedido_id_fkey | FOREIGN KEY (pedido_id) REFERENCES pedidos(id) |
| resenas | resenas_producto_id_fkey | FOREIGN KEY (producto_id) REFERENCES productos(id) |
| resenas | resenas_usuario_id_fkey | FOREIGN KEY (usuario_id) REFERENCES usuarios(id) |
| sesiones_venta | fk_sesiones_venta_usuario | FOREIGN KEY (usuario_id) REFERENCES usuarios(id) |
| solicitudes_diseno | fk_solicitudes_usuario | FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE SET NULL |
| venta_local_items | fk_items_producto | FOREIGN KEY (producto_id) REFERENCES productos(id) |
| venta_local_items | fk_items_venta | FOREIGN KEY (venta_id) REFERENCES ventas_local(id) |
| ventas_local | fk_ventas_local_sesion | FOREIGN KEY (sesion_id) REFERENCES sesiones_venta(id) |
| ventas_local | fk_ventas_local_usuario | FOREIGN KEY (usuario_id) REFERENCES usuarios(id) |

Total FKs: 24

## Resumen de UNIQUE

| Tabla | Nombre | Definicion |
| --- | --- | --- |
| carrito | uq_carrito_usuario | UNIQUE (usuario_id) |
| categorias | uq_categorias_nombre | UNIQUE (nombre) |
| cupones | cupones_codigo_key | UNIQUE (codigo) |
| resenas | resenas_usuario_id_pedido_id_producto_id_key | UNIQUE (usuario_id, pedido_id, producto_id) |
| usuarios | uq_usuarios_email | UNIQUE (email) |

Total UNIQUE: 5

