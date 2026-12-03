"""Phiên bản phải đọc được qua /openapi.json để phân biệt bản đang chạy khi rolling update/rollback."""

import re

from app.main import APP_VERSION


def test_version_theo_semver():
    assert re.fullmatch(r"\d+\.\d+\.\d+", APP_VERSION)


def test_openapi_hien_thi_version(client):
    assert client.get("/openapi.json").json()["info"]["version"] == APP_VERSION
