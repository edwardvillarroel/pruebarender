import pytest

RUTA_CRON = "/api/admin/cotizaciones/purgar"


@pytest.fixture
def app(monkeypatch):
    from gateway.infrastructure import esquema

    monkeypatch.setattr(esquema, "verificar_esquema", lambda: None)

    from gateway import create_app

    aplicacion = create_app()
    aplicacion.config.update(TESTING=True)
    return aplicacion


@pytest.fixture
def cliente(app):
    return app.test_client()


@pytest.fixture
def reenvios(monkeypatch):
    llamadas = []

    def falso_reenviar(ruta, datos_metodo, cabeceras_internas):
        llamadas.append(ruta)
        return b"{}", 200, {"Content-Type": "application/json; charset=utf-8"}

    monkeypatch.setattr(
        "gateway.api.routes.proxy_routes.reenviar", falso_reenviar
    )
    return llamadas


def _purgar(cliente, ip="203.0.113.10"):
    return cliente.post(
        RUTA_CRON,
        headers={"X-Cron-Secret": "secreto", "X-Forwarded-For": ip},
    )


def test_la_ruta_cron_se_limita_por_ip(cliente, reenvios):
    for _ in range(5):
        assert _purgar(cliente).status_code == 200

    excedida = _purgar(cliente)

    assert excedida.status_code == 429
    assert len(reenvios) == 5


def test_el_limite_cron_es_por_ip(cliente, reenvios):
    for _ in range(5):
        assert _purgar(cliente, ip="203.0.113.10").status_code == 200
    assert _purgar(cliente, ip="203.0.113.10").status_code == 429

    assert _purgar(cliente, ip="198.51.100.7").status_code == 200
    assert len(reenvios) == 6


def test_una_ruta_normal_no_queda_limitada(cliente, reenvios):
    for _ in range(20):
        respuesta = cliente.get("/api/productos")

        assert respuesta.status_code == 200

    assert len(reenvios) == 20
