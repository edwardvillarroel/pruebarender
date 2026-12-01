import pytest

from app.infrastructure.cotizador import ClienteCotizadorIA, CotizadorNoConfigurado
from app.infrastructure.cotizador import cliente_cotizador as modulo


class _RespuestaFalsa:
    def __init__(self, body):
        self._body = body
        self.status_code = 200

    def raise_for_status(self):
        return None

    def json(self):
        return self._body


def test_estimar_sin_api_key_falla_cerrado(monkeypatch):
    monkeypatch.delenv("APOLO_API_KEY", raising=False)
    cliente = ClienteCotizadorIA(base_url="http://cotizador.test")

    def _post_prohibido(*args, **kwargs):
        raise AssertionError("no debe llamar al cotizador sin clave configurada")

    monkeypatch.setattr(modulo.requests, "post", _post_prohibido)

    with pytest.raises(CotizadorNoConfigurado):
        cliente.estimar(imagen_bytes=b"imagen", filename="x.jpg")


def test_estimar_envia_la_api_key_y_parsea_la_respuesta(monkeypatch):
    capturado = {}

    def _post(url, files=None, data=None, headers=None, timeout=None):
        capturado.update(url=url, headers=headers, data=data, files=files)
        return _RespuestaFalsa(
            {
                "precio_clp": "19990",
                "precio_unitario_clp": 9995,
                "gramos_estimados": 12.5,
                "tiempo_estimado_horas": 2,
                "material_detectado": "MDF",
                "complejidad": "media",
                "confianza_material": 0.8,
                "confianza_complejidad": 0.6,
                "detalle": "ok",
            }
        )

    monkeypatch.setattr(modulo.requests, "post", _post)
    cliente = ClienteCotizadorIA(base_url="http://cotizador.test", api_key="clave-test")

    resultado = cliente.estimar(imagen_bytes=b"imagen", filename="x.jpg", cantidad=3)

    assert capturado["url"] == "http://cotizador.test/cotizar"
    assert capturado["headers"] == {"x-apolo-key": "clave-test"}
    assert capturado["data"]["cantidad"] == "3"
    assert resultado["precio_estimado_ia"] == 19990.0
    assert resultado["precio_unitario_ia"] == 9995.0
    assert resultado["material_sugerido_ia"] == "MDF"
    assert resultado["confianza_material_ia"] == 0.8


def test_estimar_rechaza_respuesta_que_no_es_dict(monkeypatch):
    monkeypatch.setattr(
        modulo.requests, "post", lambda *a, **k: _RespuestaFalsa(["no", "es", "dict"])
    )
    cliente = ClienteCotizadorIA(base_url="http://cotizador.test", api_key="clave")

    with pytest.raises(ValueError):
        cliente.estimar(imagen_bytes=b"imagen", filename="x.jpg")
