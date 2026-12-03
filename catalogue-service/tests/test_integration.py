"""Kiểm thử với PostgreSQL thật. Mặc định bị bỏ qua; bật bằng:

    CATALOGUE_TEST_DB=1 DB_HOST=localhost DB_PORT=5432 DB_NAME=catalogue_db \
    DB_USER=postgres DB_PASSWORD=... pytest -m integration

Chỉ tạo và xóa các bản ghi của chính test (tên bắt đầu bằng "pytest-"), không động tới dữ liệu của TV3.
"""

import os

import pytest
from fastapi.testclient import TestClient

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("CATALOGUE_TEST_DB") != "1", reason="đặt CATALOGUE_TEST_DB=1 để chạy"),
]


@pytest.fixture(scope="module")
def real_client():
    from app.main import app

    with TestClient(app) as c:  # lifespan thật: init_schema + open_pool
        yield c


@pytest.fixture
def created(real_client):
    ids = []
    yield ids
    for pid in ids:
        real_client.delete(f"/products/{pid}")


def test_ready_voi_db_that(real_client):
    assert real_client.get("/ready").status_code == 200


def test_vong_doi_crud(real_client, created):
    r = real_client.post("/products", json={"name": "pytest-a", "description": "d", "price": 12.345, "stock": 3})
    assert r.status_code == 201
    pid = r.json()["id"]
    created.append(pid)
    assert r.json()["price"] == 12.35  # NUMERIC(10,2) làm tròn

    assert real_client.get(f"/products/{pid}").json()["name"] == "pytest-a"

    # Hồi quy: PUT từng trả 500 do cột updated_at không tồn tại
    r = real_client.put(f"/products/{pid}", json={"name": "pytest-b", "price": 1, "stock": 0})
    assert r.status_code == 200 and r.json()["name"] == "pytest-b"

    assert real_client.delete(f"/products/{pid}").status_code == 204
    created.remove(pid)
    assert real_client.get(f"/products/{pid}").status_code == 404


def test_phan_trang_va_tong(real_client, created):
    for i in range(3):
        created.append(real_client.post("/products", json={"name": f"pytest-p{i}", "price": 1}).json()["id"])
    r = real_client.get("/products", params={"limit": 2})
    assert r.status_code == 200 and len(r.json()) == 2
    assert int(r.headers["X-Total-Count"]) >= 3
