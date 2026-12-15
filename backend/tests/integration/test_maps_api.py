from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.api.routers.maps import get_maps_dir
from app.main import create_app


def test_pmtiles_byte_range_serving(tmp_path: Path) -> None:
    maps_dir = tmp_path / "maps"
    maps_dir.mkdir()
    sample = maps_dir / "region_test.pmtiles"
    sample.write_bytes(b"PMTILES_HEADER_0123456789")

    app = create_app(db_path=tmp_path / "maps_test.db")
    app.dependency_overrides[get_maps_dir] = lambda: maps_dir

    with TestClient(app) as client:
        res = client.get("/maps/tiles/region_test", headers={"Range": "bytes=0-6"})
        assert res.status_code == 206
        assert res.content == b"PMTILES"
        assert res.headers["Content-Range"] == f"bytes 0-6/{len(b'PMTILES_HEADER_0123456789')}"

        bad_range = client.get("/maps/tiles/region_test", headers={"Range": "bytes=abc-def"})
        assert bad_range.status_code == 416

        bad_pkg = client.get("/maps/tiles/..%2Fmaps_evil%2Fsecret")
        assert bad_pkg.status_code == 404
