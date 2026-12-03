"""Test endpoint theo API Contract v1.0 (không cần PostgreSQL)."""

import pytest

VALID = {"name": "Bàn phím", "description": "Cơ, blue switch", "price": 59.9, "stock": 7}


# ---- Hạ tầng -------------------------------------------------------------------------------
def test_health_khong_cham_db(client, fake_db):
    fake_db.ping_error = RuntimeError("DB chết")  # /health vẫn phải 200
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "catalogue-service"}


def test_ready_ok(client):
    r = client.get("/ready")
    assert r.status_code == 200
    assert r.json()["status"] == "ready"


def test_ready_503_khi_mat_db(client, fake_db):
    fake_db.ping_error = RuntimeError("không kết nối được")
    r = client.get("/ready")
    assert r.status_code == 503
    assert "detail" in r.json()


def test_metrics_tra_van_ban_prometheus(client):
    r = client.get("/metrics")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/plain")
    assert "http_requests_total" in r.text


# ---- GET /products -------------------------------------------------------------------------
def test_list_rong(client):
    r = client.get("/products")
    assert r.status_code == 200
    assert r.json() == []
    assert r.headers["X-Total-Count"] == "0"


def test_list_tra_ve_mang_va_dung_truong(client, fake_db):
    fake_db.seed(3)
    r = client.get("/products")
    body = r.json()
    assert isinstance(body, list) and len(body) == 3
    assert set(body[0]) == {"id", "name", "description", "price", "stock"}
    assert [p["id"] for p in body] == [1, 2, 3]
    assert r.headers["X-Total-Count"] == "3"


def test_list_phan_trang(client, fake_db):
    fake_db.seed(10)
    r = client.get("/products", params={"limit": 3, "offset": 4})
    assert [p["id"] for p in r.json()] == [5, 6, 7]
    assert r.headers["X-Total-Count"] == "10"  # tổng, không phải số trong trang


@pytest.mark.parametrize(
    "params",
    [{"limit": 0}, {"limit": 1001}, {"limit": "abc"}, {"offset": -1}, {"offset": "x"}],
)
def test_list_tham_so_sai_tra_422(client, params):
    r = client.get("/products", params=params)
    assert r.status_code == 422
    assert r.json()["detail"].startswith("Dữ liệu không hợp lệ")


# ---- GET /products/{id} --------------------------------------------------------------------
def test_get_ton_tai(client, fake_db):
    fake_db.seed(2)
    r = client.get("/products/2")
    assert r.status_code == 200
    assert r.json()["id"] == 2


def test_get_khong_ton_tai_404(client):
    r = client.get("/products/999")
    assert r.status_code == 404
    assert r.json() == {"detail": "Product not found"}


def test_get_id_khong_phai_so_422(client):
    r = client.get("/products/abc")
    assert r.status_code == 422
    assert r.json()["detail"].startswith("Dữ liệu không hợp lệ")


# ---- POST /products ------------------------------------------------------------------------
def test_create_201(client):
    r = client.post("/products", json=VALID)
    assert r.status_code == 201
    body = r.json()
    assert body["id"] == 1
    assert body["name"] == "Bàn phím"
    assert body["price"] == 59.9
    assert body["stock"] == 7


def test_create_stock_mac_dinh_la_0_va_description_null(client):
    r = client.post("/products", json={"name": "A", "price": 1})
    assert r.status_code == 201
    assert r.json()["stock"] == 0
    assert r.json()["description"] is None


def test_create_cat_khoang_trang_ten(client):
    r = client.post("/products", json={"name": "  Chuột  ", "price": 1})
    assert r.status_code == 201
    assert r.json()["name"] == "Chuột"


@pytest.mark.parametrize(
    "payload",
    [
        {"price": 1},                                   # thiếu name
        {"name": "A"},                                  # thiếu price
        {"name": "", "price": 1},                       # name rỗng
        {"name": "   ", "price": 1},                    # name chỉ có khoảng trắng
        {"name": "x" * 256, "price": 1},                # name quá dài
        {"name": "A", "price": -0.01},                  # giá âm
        {"name": "A", "price": 100_000_000},            # vượt NUMERIC(10,2)
        {"name": "A", "price": "mười"},                 # sai kiểu
        {"name": "A", "price": 1, "stock": -1},         # tồn kho âm
        {"name": "A", "price": 1, "stock": 2_147_483_648},  # vượt INT
        {"name": "A", "price": 1, "stock": 1.5},        # không phải số nguyên
    ],
)
def test_create_du_lieu_sai_422(client, fake_db, payload):
    r = client.post("/products", json=payload)
    assert r.status_code == 422
    assert r.json()["detail"].startswith("Dữ liệu không hợp lệ")
    assert fake_db.rows == {}  # không ghi gì vào DB


def test_create_bien_hop_le(client):
    for price, stock in [(0, 0), (99_999_999.99, 2_147_483_647)]:
        r = client.post("/products", json={"name": "A", "price": price, "stock": stock})
        assert r.status_code == 201, r.text


def test_create_body_khong_phai_json_422(client):
    r = client.post("/products", content="không phải json", headers={"content-type": "application/json"})
    assert r.status_code == 422


# ---- PUT /products/{id} --------------------------------------------------------------------
def test_update_200(client, fake_db):
    fake_db.seed(1)
    r = client.put("/products/1", json={"name": "Mới", "description": None, "price": 5, "stock": 9})
    assert r.status_code == 200
    assert r.json() == {"id": 1, "name": "Mới", "description": None, "price": 5.0, "stock": 9}
    assert client.get("/products/1").json()["name"] == "Mới"


def test_update_khong_ton_tai_404(client):
    r = client.put("/products/999", json=VALID)
    assert r.status_code == 404
    assert r.json() == {"detail": "Product not found"}


def test_update_du_lieu_sai_422(client, fake_db):
    fake_db.seed(1)
    r = client.put("/products/1", json={"name": "", "price": 1})
    assert r.status_code == 422


# ---- DELETE /products/{id} -----------------------------------------------------------------
def test_delete_204_khong_co_body(client, fake_db):
    fake_db.seed(2)
    r = client.delete("/products/1")
    assert r.status_code == 204
    assert r.content == b""
    assert client.get("/products/1").status_code == 404
    assert client.get("/products/2").status_code == 200  # không xóa nhầm sản phẩm khác


def test_delete_khong_ton_tai_404(client):
    r = client.delete("/products/999")
    assert r.status_code == 404
    assert r.json() == {"detail": "Product not found"}


# ---- Định dạng lỗi chung -------------------------------------------------------------------
def test_duong_dan_khong_ton_tai_404_dinh_dang_detail(client):
    r = client.get("/khong-co")
    assert r.status_code == 404
    assert isinstance(r.json()["detail"], str)


def test_sai_phuong_thuc_405_dinh_dang_detail(client):
    r = client.patch("/products/1", json={})
    assert r.status_code == 405
    assert isinstance(r.json()["detail"], str)


def test_loi_noi_bo_tra_500_json_dung_contract(client, fake_db):
    fake_db.crash = RuntimeError("DB đột ngột lỗi")
    r = client.get("/products")
    assert r.status_code == 500
    assert r.json() == {"detail": "Lỗi nội bộ của Catalogue Service"}
