"""Test lớp truy cập DB với pool giả: kiểm tra SQL, tham số và việc chuyển kiểu."""

from contextlib import contextmanager
from decimal import Decimal

import psycopg
import pytest

from app import db


class FakeCursor:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None


class FakeConn:
    def __init__(self, results):
        self.results = list(results)  # kết quả trả về lần lượt cho mỗi execute
        self.calls = []

    def execute(self, sql, params=None):
        self.calls.append((" ".join(sql.split()), params))
        return FakeCursor(self.results.pop(0))


class FakePool:
    def __init__(self, results):
        self.conn = FakeConn(results)

    @contextmanager
    def connection(self):
        yield self.conn


@pytest.fixture
def use_pool(monkeypatch):
    def _install(*results):
        pool = FakePool(results)
        monkeypatch.setattr(db, "pool", pool)
        return pool.conn

    return _install


def test_row_doi_decimal_sang_float():
    row = db._row({"id": 1, "name": "A", "description": None, "price": Decimal("12.30"), "stock": 1})
    assert row["price"] == 12.3 and isinstance(row["price"], float)
    assert row["description"] is None


def test_list_products_sql_va_tong(use_pool):
    conn = use_pool(
        [{"id": 1, "name": "A", "description": None, "price": Decimal("1.00"), "stock": 1}],
        [{"n": 42}],
    )
    items, total = db.list_products(limit=10, offset=20)
    assert total == 42 and items[0]["price"] == 1.0
    sql, params = conn.calls[0]
    assert "ORDER BY id LIMIT %s OFFSET %s" in sql and params == (10, 20)
    assert "count(*)" in conn.calls[1][0]


def test_get_product_khong_co_tra_none(use_pool):
    use_pool([])
    assert db.get_product(5) is None


def test_create_product_tham_so(use_pool):
    conn = use_pool([{"id": 7, "name": "A", "description": "d", "price": Decimal("2.50"), "stock": 3}])
    out = db.create_product("A", "d", 2.5, 3)
    assert out["id"] == 7
    sql, params = conn.calls[0]
    assert sql.startswith("INSERT INTO products") and "RETURNING" in sql
    assert params == ("A", "d", 2.5, 3)


def test_update_khong_dung_cot_updated_at(use_pool):
    """Hồi quy: schema của TV3 không có cột updated_at (từng gây PUT 500)."""
    conn = use_pool([{"id": 1, "name": "B", "description": None, "price": Decimal("1"), "stock": 0}])
    db.update_product(1, "B", None, 1, 0)
    sql, params = conn.calls[0]
    assert "updated_at" not in sql
    assert params == ("B", None, 1, 0, 1)


def test_update_khong_ton_tai_tra_none(use_pool):
    use_pool([])
    assert db.update_product(9, "B", None, 1, 0) is None


def test_delete_tra_bool(use_pool):
    use_pool([{"id": 1}])
    assert db.delete_product(1) is True
    use_pool([])
    assert db.delete_product(1) is False


def test_ping_chay_select_1(use_pool):
    conn = use_pool([{"?column?": 1}])
    db.ping()
    assert conn.calls[0][0] == "SELECT 1"


def test_schema_giong_init_sql_tv3():
    ddl = " ".join(" ".join(db.SCHEMA_STATEMENTS).split())
    for col in ("id SERIAL PRIMARY KEY", "name VARCHAR(255) NOT NULL", "description TEXT",
                "price NUMERIC(10, 2) NOT NULL", "stock INT NOT NULL DEFAULT 0", "created_at TIMESTAMP"):
        assert col in ddl
    assert "updated_at" not in ddl


# ---- init_schema: chờ DB khởi động ----------------------------------------------------------
def test_init_schema_thu_lai_roi_thanh_cong(monkeypatch):
    attempts = {"n": 0}

    class Conn:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def execute(self, *a, **k):
            pass

    def fake_connect(*a, **k):
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise psycopg.OperationalError("chưa sẵn sàng")
        return Conn()

    monkeypatch.setattr(db.psycopg, "connect", fake_connect)
    monkeypatch.setattr(db.time, "sleep", lambda s: None)
    db.init_schema()
    assert attempts["n"] == 3


def test_init_schema_het_so_lan_thu_thi_ngung(monkeypatch):
    def always_fail(*a, **k):
        raise psycopg.OperationalError("DB không có")

    monkeypatch.setattr(db.psycopg, "connect", always_fail)
    monkeypatch.setattr(db.time, "sleep", lambda s: None)
    monkeypatch.setattr(db, "settings", type("S", (), {
        "db_connect_retries": 3, "db_connect_delay": 0, "conninfo": "", "db_host": "h", "db_port": 1,
    })())
    with pytest.raises(RuntimeError):
        db.init_schema()
