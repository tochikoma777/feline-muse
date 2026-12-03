"""L5 local web server: stdlib HTTP, upload, analyze and view routes."""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass, field
from email.parser import BytesParser
from email.policy import default
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from ..analyze import AnalysisResult, analyze_asset
from ..errors import (
    InferenceConfigError,
    InferenceError,
    InputError,
    MethodError,
    MethodNotFoundError,
    RecipeError,
    RecordError,
    ViewError,
    ViewNotFoundError,
)
from ..inference.recipe import Recipe, load_recipe, parse_recipe
from ..input.image import load_image
from ..methods.library import MethodLibrary
from ..records.store import ObservationStore
from .view import build_view_from_store, validate_view

HEX64 = re.compile(r"^[0-9a-f]{64}$")
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".ico": "image/x-icon",
    ".webp": "image/webp",
}

Analyzer = Callable[..., AnalysisResult]


class RequestError(Exception):
    """A client request that should become a 4xx response."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


@dataclass(frozen=True)
class WebConfig:
    """Local server configuration; paths stay on the server side."""

    host: str = "127.0.0.1"
    port: int = 8765
    methods_dir: Path = Path("methods")
    recipes_dir: Path = Path("recipes")
    runs_dir: Path = Path("runs")
    analyzer: Analyzer = field(default=analyze_asset)


class FelineMuseServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], config: WebConfig) -> None:
        self.config = config
        super().__init__(address, FelineMuseHandler)


def _apply_parameters(recipe: Recipe, parameters: dict[str, Any]) -> Recipe:
    if parameters == recipe.parameters:
        return recipe
    base_url = os.environ.get("DEEPSEEK_BASE_URL") or None
    return parse_recipe({**recipe.payload, "parameters": parameters}, base_url=base_url)


def _parse_float(value: str, field_name: str) -> float:
    try:
        number = float(value)
    except ValueError as exc:
        raise RequestError(HTTPStatus.BAD_REQUEST, f"{field_name} must be a number") from exc
    return number


def _parse_int(value: str, field_name: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise RequestError(HTTPStatus.BAD_REQUEST, f"{field_name} must be an integer") from exc
    return number


def _parse_multipart(content_type: str, body: bytes) -> tuple[dict[str, str], dict[str, tuple[str, bytes]]]:
    header = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8")
    message = BytesParser(policy=default).parsebytes(header + body)
    if not message.is_multipart():
        raise RequestError(HTTPStatus.BAD_REQUEST, "expected multipart/form-data")

    fields: dict[str, str] = {}
    files: dict[str, tuple[str, bytes]] = {}
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        payload = part.get_payload(decode=True) or b""
        filename = part.get_filename()
        if filename is not None:
            files[name] = (filename, payload)
        else:
            fields[name] = payload.decode("utf-8", errors="replace")
    return fields, files


def _safe_recipe_path(recipes_dir: Path, filename: str) -> Path:
    if not filename or Path(filename).name != filename or "\\" in filename:
        raise RequestError(HTTPStatus.BAD_REQUEST, "invalid recipe filename")
    if not filename.endswith(".json"):
        raise RequestError(HTTPStatus.BAD_REQUEST, "recipe must be a .json file")
    path = Path(recipes_dir) / filename
    if not path.is_file():
        raise RequestError(HTTPStatus.NOT_FOUND, f"recipe not found: {filename}")
    return path


def _safe_static_path(name: str) -> Path:
    if not name or name in {".", ".."} or "/" in name or "\\" in name:
        raise RequestError(HTTPStatus.NOT_FOUND, "static file not found")
    candidate = STATIC_DIR / name
    if not candidate.is_file():
        raise RequestError(HTTPStatus.NOT_FOUND, "static file not found")
    if candidate.suffix.lower() not in STATIC_TYPES:
        raise RequestError(HTTPStatus.NOT_FOUND, "static file not found")
    return candidate


class FelineMuseHandler(BaseHTTPRequestHandler):
    server: FelineMuseServer

    def log_message(self, format: str, *args: Any) -> None:
        sys.stderr.write("web: " + (format % args) + "\n")

    def _send_json(self, status: int, payload: Any) -> None:
        data = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def _send_error_json(self, status: int, message: str) -> None:
        self._send_json(status, {"error": message})

    def _send_file(self, path: Path) -> None:
        data = path.read_bytes()
        content_type = STATIC_TYPES.get(path.suffix.lower(), "application/octet-stream")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def _read_body(self) -> bytes:
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            raise RequestError(HTTPStatus.LENGTH_REQUIRED, "Content-Length required")
        try:
            length = int(raw_length)
        except ValueError as exc:
            raise RequestError(HTTPStatus.BAD_REQUEST, "invalid Content-Length") from exc
        if length < 0 or length > MAX_UPLOAD_BYTES:
            raise RequestError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "upload too large")
        return self.rfile.read(length)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        try:
            if path in {"/", "/index.html"}:
                self._send_file(STATIC_DIR / "index.html")
                return
            if path.startswith("/static/"):
                self._send_file(_safe_static_path(path[len("/static/") :]))
                return
            if path == "/api/health":
                self._send_json(HTTPStatus.OK, {"status": "ok"})
                return
            if path == "/api/methods":
                library = MethodLibrary.from_directory(self.server.config.methods_dir)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "methods": [
                            {
                                "method_id": method.method_id,
                                "name": method.name,
                                "source_type": method.source_type,
                                "applicable_clues": list(method.applicable_clues),
                            }
                            for method in library.enumerate()
                        ]
                    },
                )
                return
            if path == "/api/recipes":
                self._send_json(HTTPStatus.OK, self._recipes_payload())
                return
            if path == "/api/evaluations/latest":
                from ..evaluation.store import EvaluationStore

                run = EvaluationStore(self.server.config.runs_dir).latest()
                if run is None:
                    self._send_json(HTTPStatus.OK, {"available": False})
                else:
                    self._send_json(HTTPStatus.OK, {"available": True, "run": run})
                return
            if path.startswith("/api/observations/"):
                observation_id = path[len("/api/observations/") :]
                if not HEX64.fullmatch(observation_id):
                    raise RequestError(HTTPStatus.BAD_REQUEST, "invalid observation_id")
                view = build_view_from_store(
                    ObservationStore(self.server.config.runs_dir),
                    [observation_id],
                )
                validate_view(view)
                self._send_json(HTTPStatus.OK, {"view": view})
                return
            self._send_error_json(HTTPStatus.NOT_FOUND, "not found")
        except RequestError as exc:
            self._send_error_json(exc.status, exc.message)
        except ViewNotFoundError as exc:
            self._send_error_json(HTTPStatus.NOT_FOUND, str(exc))
        except ViewError as exc:
            self._send_error_json(HTTPStatus.BAD_REQUEST, str(exc))
        except MethodError as exc:
            self._send_error_json(HTTPStatus.BAD_REQUEST, str(exc))
        except Exception as exc:  # keep the local server alive; log the cause
            self._send_error_json(HTTPStatus.INTERNAL_SERVER_ERROR, f"internal error: {exc}")

    def _recipes_payload(self) -> dict[str, Any]:
        recipes = []
        errors = []
        recipes_dir = Path(self.server.config.recipes_dir)
        if recipes_dir.is_dir():
            for path in sorted(recipes_dir.glob("*.json")):
                try:
                    recipe = load_recipe(path, base_url=os.environ.get("DEEPSEEK_BASE_URL") or None)
                except RecipeError as exc:
                    errors.append({"file": path.name, "error": str(exc)})
                    continue
                recipes.append(
                    {
                        "file": path.name,
                        "name": recipe.name,
                        "model": recipe.model,
                        "parameters": dict(recipe.parameters),
                    }
                )
        return {"recipes": recipes, "errors": errors}

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            if path != "/api/analyze":
                self._send_error_json(HTTPStatus.NOT_FOUND, "not found")
                return

            content_type = self.headers.get("Content-Type", "")
            if not content_type.startswith("multipart/form-data"):
                raise RequestError(
                    HTTPStatus.BAD_REQUEST, "expected multipart/form-data"
                )
            body = self._read_body()
            fields, files = _parse_multipart(content_type, body)

            method_id = (fields.get("method_id") or "").strip()
            if not HEX64.fullmatch(method_id):
                raise RequestError(HTTPStatus.BAD_REQUEST, "invalid method_id")
            recipe_file = (fields.get("recipe") or "").strip()
            recipe_path = _safe_recipe_path(
                Path(self.server.config.recipes_dir), recipe_file
            )
            image_entry = files.get("image")
            if image_entry is None:
                raise RequestError(HTTPStatus.BAD_REQUEST, "image file is required")
            filename, image_bytes = image_entry
            if not image_bytes:
                raise RequestError(HTTPStatus.BAD_REQUEST, "image file is empty")

            library = MethodLibrary.from_directory(self.server.config.methods_dir)
            try:
                method = library.select(method_id)
            except MethodNotFoundError as exc:
                raise RequestError(HTTPStatus.NOT_FOUND, str(exc)) from exc

            recipe = load_recipe(
                recipe_path, base_url=os.environ.get("DEEPSEEK_BASE_URL") or None
            )
            parameters = dict(recipe.parameters)
            raw_temperature = (fields.get("temperature") or "").strip()
            if raw_temperature:
                temperature = _parse_float(raw_temperature, "temperature")
                if not 0.0 <= temperature <= 2.0:
                    raise RequestError(
                        HTTPStatus.BAD_REQUEST, "temperature must be between 0 and 2"
                    )
                parameters["temperature"] = temperature
            raw_max_tokens = (fields.get("max_tokens") or "").strip()
            if raw_max_tokens:
                max_tokens = _parse_int(raw_max_tokens, "max_tokens")
                if max_tokens <= 0:
                    raise RequestError(
                        HTTPStatus.BAD_REQUEST, "max_tokens must be greater than 0"
                    )
                parameters["max_tokens"] = max_tokens
            recipe = _apply_parameters(recipe, parameters)

            suffix = Path(filename).suffix.lower()
            if suffix not in {".png", ".jpg", ".jpeg"}:
                suffix = ".png"
            temporary: Path | None = None
            try:
                with tempfile.NamedTemporaryFile(
                    prefix="feline-muse-upload-", suffix=suffix, delete=False
                ) as handle:
                    handle.write(image_bytes)
                    temporary = Path(handle.name)
                asset = load_image(temporary)
                result = self.server.config.analyzer(
                    asset=asset,
                    method=method,
                    recipe=recipe,
                    runs_dir=self.server.config.runs_dir,
                )
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)

            view = build_view_from_store(
                ObservationStore(self.server.config.runs_dir),
                [result.record["observation_id"]],
            )
            validate_view(view)
            self._send_json(
                HTTPStatus.OK,
                {
                    "record": result.record,
                    "view": view,
                    "record_created": result.created,
                },
            )
        except RequestError as exc:
            self._send_error_json(exc.status, exc.message)
        except InputError as exc:
            self._send_error_json(HTTPStatus.BAD_REQUEST, str(exc))
        except InferenceConfigError as exc:
            self._send_error_json(HTTPStatus.SERVICE_UNAVAILABLE, str(exc))
        except (RecipeError, MethodError) as exc:
            self._send_error_json(HTTPStatus.BAD_REQUEST, str(exc))
        except (InferenceError, RecordError) as exc:
            self._send_error_json(HTTPStatus.BAD_GATEWAY, str(exc))
        except ViewError as exc:
            self._send_error_json(HTTPStatus.BAD_REQUEST, str(exc))
        except Exception as exc:  # keep the local server alive; log the cause
            self._send_error_json(HTTPStatus.INTERNAL_SERVER_ERROR, f"internal error: {exc}")


def create_server(config: WebConfig) -> FelineMuseServer:
    """Create a server bound to the configured address (use port 0 in tests)."""

    return FelineMuseServer((config.host, config.port), config)


def run_server(config: WebConfig) -> None:
    """Serve until interrupted; print the local URL first."""

    server = create_server(config)
    host, port = server.server_address
    print(f"Feline Muse web: http://{host}:{port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
