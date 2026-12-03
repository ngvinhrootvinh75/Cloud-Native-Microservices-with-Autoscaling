"""Settings đọc từ biến môi trường. Mặc định phải khớp manifest của TV3."""

import importlib

import pytest

from app import config

ENV_VARS = [
    "PORT", "LOG_LEVEL", "DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD",
    "DB_POOL_MIN", "DB_POOL_MAX", "DB_POOL_TIMEOUT_SECONDS",
    "DB_CONNECT_RETRIES", "DB_CONNECT_DELAY_SECONDS", "DEFAULT_LIMIT", "MAX_LIMIT",
]


@pytest.fixture
def reload_config(monkeypatch):
    """Nạp lại app.config với môi trường đã chỉnh, rồi trả về trạng thái cũ sau test."""
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)

    def _reload(**env):
        for k, v in env.items():
            monkeypatch.setenv(k, v)
        return importlib.reload(config).Settings()

    yield _reload
    monkeypatch.undo()
    importlib.reload(config)


def test_mac_dinh_khop_tv3(reload_config):
    s = reload_config()
    assert (s.port, s.db_host, s.db_port, s.db_name, s.db_user) == (
        8001, "postgres-service", 5432, "catalogue_db", "postgres",
    )
    assert (s.db_pool_min, s.db_pool_max) == (1, 8)
    assert (s.default_limit, s.max_limit) == (100, 1000)


def test_rang_buoc_ket_noi_hpa(reload_config):
    """maxReplicas(10) x DB_POOL_MAX phải <= 80 (PostgreSQL max_connections = 100)."""
    assert 10 * reload_config().db_pool_max <= 80


def test_doc_bien_moi_truong(reload_config):
    s = reload_config(DB_HOST="db", DB_PORT="6543", DB_POOL_MAX="4", LOG_LEVEL="debug")
    assert (s.db_host, s.db_port, s.db_pool_max, s.log_level) == ("db", 6543, 4, "DEBUG")


def test_bien_rong_dung_mac_dinh(reload_config):
    assert reload_config(DB_POOL_MAX="  ").db_pool_max == 8


def test_bien_so_sai_gay_loi(reload_config):
    with pytest.raises(ValueError):
        reload_config(DB_PORT="abc")


def test_conninfo(reload_config):
    s = reload_config(DB_HOST="h", DB_PORT="1", DB_NAME="n", DB_USER="u", DB_PASSWORD="p")
    assert s.conninfo == "host=h port=1 dbname=n user=u password=p"
