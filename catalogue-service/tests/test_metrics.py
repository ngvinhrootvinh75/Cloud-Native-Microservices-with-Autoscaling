"""Metrics theo quy ước API_CONTRACT.md mục 8: tên, nhãn, route dạng mẫu, loại trừ endpoint hạ tầng."""

from prometheus_client import REGISTRY


def _value(name, **labels):
    return REGISTRY.get_sample_value(name, labels) or 0.0


def _labels(method, route, status):
    return {"method": method, "route": route, "status_code": str(status)}


def test_dem_request_theo_route_mau_khong_theo_id_that(client, fake_db):
    fake_db.seed(1)
    lb = _labels("GET", "/products/{product_id}", 200)
    before = _value("http_requests_total", **lb)
    client.get("/products/1")
    client.get("/products/1")
    assert _value("http_requests_total", **lb) == before + 2
    # nhãn không được chứa id thật (tránh bùng nổ cardinality)
    assert REGISTRY.get_sample_value(
        "http_requests_total", _labels("GET", "/products/1", 200)
    ) is None


def test_histogram_do_do_tre(client):
    lb = _labels("GET", "/products", 200)
    before = _value("http_request_duration_seconds_count", **lb)
    client.get("/products")
    assert _value("http_request_duration_seconds_count", **lb) == before + 1


def test_loi_4xx_tang_errors_total(client):
    lb = _labels("GET", "/products/{product_id}", 404)
    req_before = _value("http_requests_total", **lb)
    err_before = _value("http_request_errors_total", **lb)
    client.get("/products/999")
    assert _value("http_requests_total", **lb) == req_before + 1
    assert _value("http_request_errors_total", **lb) == err_before + 1


def test_thanh_cong_khong_tang_errors_total(client):
    lb = _labels("GET", "/products", 200)
    before = _value("http_request_errors_total", **lb)
    client.get("/products")
    assert _value("http_request_errors_total", **lb) == before


def test_422_duoc_dem(client):
    lb = _labels("POST", "/products", 422)
    before = _value("http_requests_total", **lb)
    client.post("/products", json={"price": 1})
    assert _value("http_requests_total", **lb) == before + 1


def test_loi_500_duoc_dem(client, fake_db):
    fake_db.crash = RuntimeError("boom")
    lb = _labels("GET", "/products", 500)
    req_before = _value("http_requests_total", **lb)
    err_before = _value("http_request_errors_total", **lb)
    client.get("/products")
    assert _value("http_requests_total", **lb) == req_before + 1
    assert _value("http_request_errors_total", **lb) == err_before + 1


def test_route_khong_khop_gan_nhan_unmatched(client):
    lb = _labels("GET", "unmatched", 404)
    before = _value("http_requests_total", **lb)
    client.get("/duong-dan-la")
    assert _value("http_requests_total", **lb) == before + 1


def test_endpoint_ha_tang_khong_bi_dem(client):
    def total():
        return sum(
            s.value
            for m in REGISTRY.collect()
            if m.name == "http_requests"
            for s in m.samples
            if s.name == "http_requests_total"
            and s.labels["route"] in {"/health", "/ready", "/metrics"}
        )

    before = total()
    client.get("/health")
    client.get("/ready")
    client.get("/metrics")
    assert total() == before == 0
