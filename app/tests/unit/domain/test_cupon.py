from app.domain.entities.cupon import Cupon
from app.domain.time import utcnow


def test_usado_se_deriva_de_usado_en():
    cupon = Cupon(codigo="APOLO10", uso_unico=True)

    assert cupon.usado is False
    assert cupon.puede_usarse() is True

    cupon.usado_en = utcnow()

    assert cupon.usado is True
    assert cupon.puede_usarse() is False


def test_un_cupon_multiuso_sigue_disponible_aunque_tenga_usado_en():
    cupon = Cupon(codigo="APOLO10", uso_unico=False, usado_en=utcnow())

    assert cupon.usado is True
    assert cupon.puede_usarse() is True


def test_un_cupon_inactivo_no_se_puede_usar():
    cupon = Cupon(codigo="APOLO10", activo=False)

    assert cupon.puede_usarse() is False
