"""Fixture dùng chung. Test API chạy với DB giả trong bộ nhớ nên không cần PostgreSQL."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app


class FakeDB:
    """Thay thế các hàm CRUD của app.db bằng dict trong bộ nhớ (id tăng dần như SERIAL)."""

    def __init__(self):
        self.rows: dict[int, dict] = {}
        self.next_id = 1
        self.ping_error: Exception | None = None
        self.crash: Exception | None = None  # nếu đặt, mọi truy vấn ném lỗi này

    def _maybe_crash(self):
        if self.crash is not None:
            raise self.crash

    def ping(self):
        if self.ping_error is not None:
            raise self.ping_error

    def list_products(self, limit, offset):
        self._maybe_crash()
        items = [dict(r) for _, r in sorted(self.rows.items())]
        return items[offset : offset + limit], len(items)

    def get_product(self, product_id):
        self._maybe_crash()
        row = self.rows.get(product_id)
        return dict(row) if row else None

    def create_product(self, name, description, price, stock):
        self._maybe_crash()
        row = {
            "id": self.next_id,
            "name": name,
            "description": description,
            "price": float(Decimal(str(price)).quantize(Decimal("0.01"))),
            "stock": stock,
        }
        self.rows[self.next_id] = row
        self.next_id += 1
        return dict(row)

    def update_product(self, product_id, name, description, price, stock):
        self._maybe_crash()
        if product_id not in self.rows:
            return None
        self.rows[product_id].update(
            name=name, description=description, price=float(price), stock=stock
        )
        return dict(self.rows[product_id])

    def delete_product(self, product_id):
        self._maybe_crash()
        return self.rows.pop(product_id, None) is not None

    def seed(self, n: int):
        for i in range(1, n + 1):
            self.create_product(f"SP {i}", f"Mô tả {i}", 10.0 * i, i)


@pytest.fixture
def fake_db(monkeypatch):
    fake = FakeDB()
    monkeypatch.setattr(db, "init_schema", lambda: None)
    monkeypatch.setattr(db, "open_pool", lambda: None)
    monkeypatch.setattr(db, "close_pool", lambda: None)
    monkeypatch.setattr(db, "ping", fake.ping)
    monkeypatch.setattr(db, "list_products", fake.list_products)
    monkeypatch.setattr(db, "get_product", fake.get_product)
    monkeypatch.setattr(db, "create_product", fake.create_product)
    monkeypatch.setattr(db, "update_product", fake.update_product)
    monkeypatch.setattr(db, "delete_product", fake.delete_product)
    return fake


@pytest.fixture
def client(fake_db):
    # raise_server_exceptions=False: lỗi 500 trả về như client thật nhìn thấy
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
