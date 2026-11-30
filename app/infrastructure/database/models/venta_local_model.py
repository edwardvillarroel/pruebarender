

import uuid
from datetime import datetime

from app.infrastructure.database.connection import db, utcnow


class SesionVentaModel(db.Model):
    __tablename__ = "sesiones_venta"

    id = db.Column(db.Uuid, primary_key=True, default=uuid.uuid4)
    lugar = db.Column(db.String(150), nullable=False)
    fecha = db.Column(db.Date, nullable=False)
    estado = db.Column(db.String(20), nullable=False)
    usuario_id = db.Column(db.Uuid, db.ForeignKey("usuarios.id"), nullable=False, index=True)
    creado_en = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    cerrada_en = db.Column(db.DateTime(timezone=True), nullable=True)

    ventas = db.relationship(
        "VentaLocalModel",
        back_populates="sesion",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class VentaLocalModel(db.Model):
    __tablename__ = "ventas_local"

    id = db.Column(db.Uuid, primary_key=True, default=uuid.uuid4)
    sesion_id = db.Column(db.Uuid, db.ForeignKey("sesiones_venta.id"), nullable=False, index=True)
    usuario_id = db.Column(db.Uuid, db.ForeignKey("usuarios.id"), nullable=True, index=True)
    medio_pago = db.Column(db.String(20), nullable=False)
    total = db.Column(db.BigInteger, nullable=False, default=0)
    creado_en = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    sesion = db.relationship("SesionVentaModel", back_populates="ventas")
    items = db.relationship(
        "VentaLocalItemModel",
        back_populates="venta",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class VentaLocalItemModel(db.Model):
    __tablename__ = "venta_local_items"

    id = db.Column(db.Uuid, primary_key=True, default=uuid.uuid4)
    venta_id = db.Column(db.Uuid, db.ForeignKey("ventas_local.id"), nullable=False, index=True)
    producto_id = db.Column(db.Uuid, db.ForeignKey("productos.id"), nullable=False)
    nombre = db.Column(db.String(200), nullable=False)
    cantidad = db.Column(db.Integer, nullable=False)
    precio_unitario = db.Column(db.BigInteger, nullable=False)

    venta = db.relationship("VentaLocalModel", back_populates="items")
