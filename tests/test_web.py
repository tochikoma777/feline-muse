"""L5 web server route and upload tests (no external API)."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from feline_muse.analyze import AnalysisResult, analyze_asset
from feline_muse.canonical import compute_observation_id
from feline_muse.records import ObservationStore
from feline_muse.web.server import WebConfig, create_server
from helpers import (
    PNG_1X1,
    method_record,
    observation_record,
    sha256,
    write_method,
    write_recipe,
)


def _fake_analyzer(*, asset, method, recipe, runs_dir):
    response_hash = sha256(asset.data + b"response")
    record = observation_record(
        observation_id=compute_observation_id(
            image_sha256=asset.image_sha256,
            method_id=method.method_id,
            api_response_sha256=response_hash,
            config_hash=recipe.config_hash,
        ),
        image_sha256=asset.image_sha256,
        method_id=method.method_id,
        api_model="test-model",
        api_response_sha256=response_hash,
        config_hash=recipe.config_hash,
        claims=[
            {
                "text": "红色杯子在左侧",
                "evidence": "左侧可见红色物体",
                "confidence": 0.8,
            }
        ],
    )
    stored = ObservationStore(runs_dir).append(record)
    return AnalysisResult(record=stored.record, path=stored.path, created=stored.created)


def _wait_ready(base: str) -> None:
    for _ in range(100):
        try:
            with urllib.request.urlopen(base + "/api/health", timeout=0.5) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.02)
    raise RuntimeError("web server did not become ready")


def _start_server(config: WebConfig):
    server = create_server(config)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    _wait_ready(base)
    return server, thread, base


@pytest.fixture
def web_env(tmp_path: Path):
    methods = tmp_path / "methods"
    methods.mkdir()
    method = method_record()
    write_method(methods, "method.json", method)
    recipes = tmp_path / "recipes"
    recipes.mkdir()
    write_recipe(recipes / "recipe.json")
    runs = tmp_path / "runs"
    return method, methods, recipes, runs


@pytest.fixture
def server(web_env):
    method, methods, recipes, runs = web_env
    config = WebConfig(
        port=0,
        methods_dir=methods,
        recipes_dir=recipes,
        runs_dir=runs,
        analyzer=_fake_analyzer,
    )
    server, thread, base = _start_server(config)
    try:
        yield base, method, runs
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def _get_json(base: str, path: str) -> tuple[int, dict]:
    try:
        with urllib.request.urlopen(base + path, timeout=5) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def _post_multipart(
    base: str,
    path: str,
    fields: dict[str, str],
    files: dict[str, tuple[str, bytes, str]],
) -> tuple[int, dict]:
    boundary = "----feline-test-boundary"
    chunks: list[bytes] = []
    for name, value in fields.items():
        chunks.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'
            f"{value}\r\n".encode("utf-8")
        )
    for name, (filename, data, content_type) in files.items():
        chunks.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; '
            f'filename="{filename}"\r\nContent-Type: {content_type}\r\n\r\n'.encode("utf-8")
        )
        chunks.append(data)
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    request = urllib.request.Request(
        base + path,
        data=b"".join(chunks),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def test_index_and_static_assets(server) -> None:
    base, _method, _runs = server

    with urllib.request.urlopen(base + "/", timeout=5) as response:
        html = response.read().decode("utf-8")
    assert response.status == 200
    assert "Feline Muse" in html
    assert "观察摘要" in html
    assert "/static/app.js" in html

    with urllib.request.urlopen(base + "/static/app.js", timeout=5) as response:
        assert response.status == 200
        assert "handleSubmit" in response.read().decode("utf-8")
    with urllib.request.urlopen(base + "/static/style.css", timeout=5) as response:
        assert response.status == 200
    with urllib.request.urlopen(base + "/static/logo.png", timeout=5) as response:
        assert response.status == 200
        assert response.headers.get_content_type() == "image/png"
    assert "/static/logo.png" in html

    status, _data = _get_json(base, "/static/missing.js")
    assert status == 404
    status, _data = _get_json(base, "/static/..%2fserver.py")
    assert status == 404


def test_methods_and_recipes_routes(server) -> None:
    base, method, _runs = server

    status, data = _get_json(base, "/api/methods")
    assert status == 200
    assert data["methods"][0]["method_id"] == method["method_id"]

    status, data = _get_json(base, "/api/recipes")
    assert status == 200
    assert data["recipes"][0]["file"] == "recipe.json"
    assert data["errors"] == []


def test_analyze_upload_writes_record_and_returns_view(server) -> None:
    base, method, runs = server

    status, data = _post_multipart(
        base,
        "/api/analyze",
        {"method_id": method["method_id"], "recipe": "recipe.json"},
        {"image": ("one.png", PNG_1X1, "image/png")},
    )

    assert status == 200
    assert data["record"]["status"] == "success"
    assert data["record"]["claims"][0]["text"] == "红色杯子在左侧"
    assert data["view"]["claims"][0]["observation_id"] == data["record"]["observation_id"]
    assert data["view"]["summary"]["claim_count"] == 1
    assert data["warnings"] == []
    assert list((runs / "observations").glob("*.json"))

    status, view_data = _get_json(
        base, "/api/observations/" + data["record"]["observation_id"]
    )
    assert status == 200
    assert view_data["view"]["view_id"] == data["view"]["view_id"]

    status, _data = _get_json(base, "/api/observations/" + "0" * 64)
    assert status == 404
    status, _data = _get_json(base, "/api/observations/not-a-hash")
    assert status == 400


def test_analyze_rejects_missing_image(server) -> None:
    base, method, _runs = server

    status, data = _post_multipart(
        base,
        "/api/analyze",
        {"method_id": method["method_id"], "recipe": "recipe.json"},
        {},
    )

    assert status == 400
    assert "image" in data["error"]


def test_analyze_rejects_bad_recipe_path(server) -> None:
    base, method, _runs = server

    status, data = _post_multipart(
        base,
        "/api/analyze",
        {"method_id": method["method_id"], "recipe": "../recipe.json"},
        {"image": ("one.png", PNG_1X1, "image/png")},
    )

    assert status == 400
    assert "recipe" in data["error"]


def test_analyze_rejects_unknown_method(server) -> None:
    base, _method, _runs = server

    status, data = _post_multipart(
        base,
        "/api/analyze",
        {"method_id": "0" * 64, "recipe": "recipe.json"},
        {"image": ("one.png", PNG_1X1, "image/png")},
    )

    assert status == 404
    assert "method not found" in data["error"]


def test_missing_api_key_returns_503(web_env, monkeypatch) -> None:
    _method, methods, recipes, runs = web_env
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    config = WebConfig(
        port=0,
        methods_dir=methods,
        recipes_dir=recipes,
        runs_dir=runs,
        analyzer=analyze_asset,
    )
    server, thread, base = _start_server(config)
    try:
        method = method_record()
        status, data = _post_multipart(
            base,
            "/api/analyze",
            {"method_id": method["method_id"], "recipe": "recipe.json"},
            {"image": ("one.png", PNG_1X1, "image/png")},
        )
        assert status == 503
        assert "DEEPSEEK_API_KEY" in data["error"]
        assert not runs.exists()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_evaluations_latest_is_not_exposed(server) -> None:
    base, _method, _runs = server

    status, data = _get_json(base, "/api/evaluations/latest")

    assert status == 404
    assert "error" in data
