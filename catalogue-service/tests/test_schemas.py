"""Kiểm tra ràng buộc dữ liệu của ProductIn (khớp NUMERIC(10,2), INT, VARCHAR(255) của TV3)."""

import pytest
from pydantic import ValidationError

from app.schemas import MAX_PRICE, Product, ProductIn


def test_hop_le_toi_thieu():
    p = ProductIn(name="A", price=0)
    assert p.stock == 0 and p.description is None


def test_cat_khoang_trang():
    assert ProductIn(name="  A  ", price=1).name == "A"


@pytest.mark.parametrize("name", ["", "   ", "x" * 256])
def test_name_khong_hop_le(name):
    with pytest.raises(ValidationError):
        ProductIn(name=name, price=1)


def test_name_toi_da_255_ky_tu():
    assert len(ProductIn(name="x" * 255, price=1).name) == 255


@pytest.mark.parametrize("price", [-0.01, MAX_PRICE + 0.01, float("inf"), float("-inf"), float("nan")])
def test_price_khong_hop_le(price):
    with pytest.raises(ValidationError):
        ProductIn(name="A", price=price)


@pytest.mark.parametrize("price", [0, 0.01, 123.45, MAX_PRICE])
def test_price_hop_le(price):
    assert ProductIn(name="A", price=price).price == price


@pytest.mark.parametrize("stock", [-1, 2_147_483_648])
def test_stock_khong_hop_le(stock):
    with pytest.raises(ValidationError):
        ProductIn(name="A", price=1, stock=stock)


def test_stock_bien_hop_le():
    assert ProductIn(name="A", price=1, stock=2_147_483_647).stock == 2_147_483_647


def test_product_dau_ra_khong_co_created_at():
    assert set(Product.model_fields) == {"id", "name", "description", "price", "stock"}
