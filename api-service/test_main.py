
import httpx
from fastapi.testclient import TestClient
import main


def mock_catalogue(monkeypatch, handler):
    original_client = httpx.AsyncClient

    def create_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return original_client(*args, **kwargs)

    monkeypatch.setattr(main.httpx, "AsyncClient", create_client)


# Test 1: Health check
def test_health():
    with TestClient(main.app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


# Test 2: Catalogue tra ve thanh cong
def test_products_success(monkeypatch):
    products = [
        {"id": 1, "name": "Laptop", "price": 1500, "stock": 10}
    ]

    def handler(request):
        return httpx.Response(200, json=products)

    mock_catalogue(monkeypatch, handler)

    with TestClient(main.app) as client:
        response = client.get("/products")

    assert response.status_code == 200
    assert response.json() == products


# Test 3: Catalogue khong ket noi duoc
def test_products_unavailable(monkeypatch):
    def handler(request):
        raise httpx.ConnectError(
            "Connection failed",
            request=request
        )

    mock_catalogue(monkeypatch, handler)

    with TestClient(main.app) as client:
        response = client.get("/products")

    assert response.status_code == 503


# Test 4: Catalogue phan hoi qua thoi gian
def test_products_timeout(monkeypatch):
    def handler(request):
        raise httpx.ReadTimeout(
            "Request timed out",
            request=request
        )

    mock_catalogue(monkeypatch, handler)

    with TestClient(main.app) as client:
        response = client.get("/products")

    assert response.status_code == 504


# Test 5: Readiness check
def test_readiness():
    with TestClient(main.app) as client:
        response = client.get("/ready")

    assert response.status_code == 200
    assert response.json()["status"] == "ready"
    assert response.json()["service"] == "api-service"


def test_products_catalogue_http_500(monkeypatch):
    import httpx
    import main
    from fastapi.testclient import TestClient

    real_async_client = httpx.AsyncClient

    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            500,
            json={"detail": "Internal Server Error"}
        )
    )

    monkeypatch.setattr(
        main.httpx,
        "AsyncClient",
        lambda **kwargs: real_async_client(
            transport=transport,
            **kwargs
        )
    )

    with TestClient(main.app) as client:
        response = client.get("/products")

    assert response.status_code == 502
    assert response.json() == {
        "detail": "Catalogue Service returned an error"
    }


def test_products_invalid_json(monkeypatch):
    import httpx
    import main
    from fastapi.testclient import TestClient

    real_async_client = httpx.AsyncClient

    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            content=b"{invalid-json",
            headers={"content-type": "application/json"}
        )
    )

    monkeypatch.setattr(
        main.httpx,
        "AsyncClient",
        lambda **kwargs: real_async_client(
            transport=transport,
            **kwargs
        )
    )

    with TestClient(main.app) as client:
        response = client.get("/products")

    assert response.status_code == 502
    assert response.json() == {
        "detail": "Invalid response from Catalogue Service"
    }
