from __future__ import annotations

from pathlib import Path
from typing import Any
import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
import uuid

from fastapi import BackgroundTasks, Cookie, Depends, FastAPI, File, Form, Header, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from gesture_eval.env import project_env_path, provider_api_settings, read_env_file, update_provider_api_keys
from gesture_eval.factory import RunConfig, build_judge, build_model_client
from gesture_eval.jsonl import JsonlWriter
from gesture_eval.providers import DEFAULT_EVALUATION_JUDGE, DEFAULT_EVALUATION_TARGETS, DEFAULT_OLLAMA_BASE_URL, list_provider_models, openrouter_model_for, provider_config_for_browser
from gesture_eval.models.base import TimedCallRecord
from gesture_eval.runner import build_detailed_report, normalize_modes, requests_openrouter_only, run_evaluation, summarize_results, write_paper_report
from gesture_eval.schema import load_dataset
from gesture_eval.collection_package import build_session_zip, inspect_package_bytes, merge_package_bytes
from gesture_eval.web import db


DEFAULT_DEEPSEEK_BASE_URL = "https://api.deepseek.com"
ADMIN_PASSWORD_ENV = "GESTURE_ADMIN_PASSWORD"
ADMIN_COOKIE_SECURE_ENV = "GESTURE_ADMIN_COOKIE_SECURE"
ADMIN_COOKIE_NAME = "gesture_admin_session"
MAX_COLLECTION_VIDEO_BYTES = 50 * 1024 * 1024
ALLOWED_COLLECTION_VIDEO_TYPES = {"video/webm"}
ALLOWED_SCREENSHOT_UPLOAD_TYPES = {"image/png", "image/jpeg", "image/webp"}


class TemplateCreate(BaseModel):
    name: str
    description: str = ""
    language: str = "zh"


class TemplateUpdate(TemplateCreate):
    pass


class QuestionPayload(BaseModel):
    key: str
    type: str
    label_zh: str
    label_en: str
    help_text: str = ""
    required: bool = True
    sort_order: int = 0
    is_active: bool = True
    included: bool = True
    options: list[dict[str, Any]] = Field(default_factory=list)


class CollectStartPayload(BaseModel):
    username: str
    sampling_mode: str = "coverage_gap"
    target_count: str = str(db.DEFAULT_COLLECTION_TARGET_COUNT)
    consent_accepted: bool = False


class CollectConfirmPayload(BaseModel):
    user_id: str
    sampling_mode: str = "coverage_gap"
    target_count: str = str(db.DEFAULT_COLLECTION_TARGET_COUNT)
    consent_accepted: bool = False


class QuestionnaireResponsePayload(BaseModel):
    user_id: str
    answers: dict[str, Any]
    session_id: str | None = None


class ProviderSettingsPayload(BaseModel):
    openai_api_key: str | None = None
    gemini_api_key: str | None = None
    google_gemini_api_key: str | None = None
    google_gemini_base_url: str | None = None
    openrouter_api_key: str | None = None
    openrouter_base_url: str | None = None
    qwen_api_key: str | None = None
    deepseek_api_key: str | None = None
    shared_api_key: str | None = None


class CollectionConfigPayload(BaseModel):
    sampling_mode: str | None = None
    target_count: int | None = None
    coverage_target_users: int | None = None
    consent_text_zh: str | None = None
    consent_text_en: str | None = None
    upload_timing: str | None = None
    allowed_representations: list[str] | None = None


class FinalSubmitRecordPayload(BaseModel):
    client_record_id: str
    item_id: str
    screenshot_id: str
    system_os: str = ""
    self_gesture_description: str
    self_intent_description: str
    target_bbox: dict[str, Any]
    video_metadata: dict[str, Any] = Field(default_factory=dict)
    hand_detected: bool = True
    upload_representation: str = "original_video"
    landmarks: list[Any] = Field(default_factory=list)


class CrossEvaluationSubmitPayload(BaseModel):
    gesture_description: str
    intent_guess: str
    client_metadata: dict[str, Any] = Field(default_factory=dict)


class CloudflareTunnelManager:
    _URL_PATTERN = re.compile(r"https://[-a-zA-Z0-9]+\.trycloudflare\.com")

    def __init__(self, *, local_url: str, log_dir: Path) -> None:
        self.local_url = local_url.rstrip("/")
        self.log_dir = log_dir
        self.log_path = log_dir / "cloudflared.log"
        self.process: subprocess.Popen[str] | None = None
        self.public_url = ""
        self.started_at = ""
        self.last_error = ""
        self.recent_logs: list[str] = []
        self._lock = threading.Lock()
        self._url_event = threading.Event()

    def status(self) -> dict[str, Any]:
        binary = shutil.which("cloudflared")
        managed_running = self._managed_running()
        external = None if managed_running else self._external_process(binary)
        public_url = self.public_url if managed_running else ""
        if external and external.get("public_url"):
            public_url = str(external["public_url"])
        return {
            "installed": bool(binary),
            "version": self._version(binary) if binary else "",
            "running": managed_running or external is not None,
            "managed": managed_running,
            "pid": self.process.pid if managed_running and self.process else (external.get("pid") if external else None),
            "public_url": public_url,
            "collect_url": f"{public_url}/collect" if public_url else "",
            "admin_url": f"{public_url}/admin" if public_url else "",
            "local_url": self.local_url,
            "started_at": self.started_at if managed_running else "",
            "log_path": str(self.log_path),
            "recent_logs": list(self.recent_logs[-20:]),
            "last_error": self.last_error,
            "can_stop": managed_running,
            "external": external,
        }

    def start(self) -> dict[str, Any]:
        binary = shutil.which("cloudflared")
        if not binary:
            self.last_error = "cloudflared is not installed"
            raise RuntimeError(self.last_error)
        if self._managed_running():
            return self.status()
        external = self._external_process(binary)
        if external is not None:
            self.last_error = "cloudflared is already running outside this admin session; stop it manually before using admin control"
            return self.status()
        self.log_dir.mkdir(parents=True, exist_ok=True)
        with self._lock:
            self.public_url = ""
            self.last_error = ""
            self.started_at = _iso_now(time.time())
            self.recent_logs = []
            self._url_event.clear()
            self.process = subprocess.Popen(
                [binary, "tunnel", "--url", self.local_url],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            threading.Thread(target=self._read_logs, args=(self.process,), daemon=True).start()
        self._url_event.wait(timeout=8)
        if not self.public_url and self.process and self.process.poll() is not None:
            self.last_error = "cloudflared exited before publishing a trycloudflare URL"
        return self.status()

    def stop(self) -> dict[str, Any]:
        process = self.process
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        return self.status()

    def _managed_running(self) -> bool:
        process = self.process
        return bool(process and process.poll() is None)

    def _read_logs(self, process: subprocess.Popen[str]) -> None:
        if process.stdout is None:
            return
        while True:
            line = process.stdout.readline()
            if not line:
                if process.poll() is not None:
                    break
                time.sleep(0.05)
                continue
            stripped = line.rstrip()
            self._append_log(stripped)
            match = self._URL_PATTERN.search(stripped)
            if match:
                self.public_url = match.group(0).rstrip("/")
                self._url_event.set()

    def _append_log(self, line: str) -> None:
        self.recent_logs.append(line)
        self.recent_logs = self.recent_logs[-40:]
        try:
            self.log_dir.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8") as handle:
                handle.write(line + "\n")
        except OSError as exc:
            self.last_error = f"failed to write cloudflared log: {exc}"

    def _version(self, binary: str | None) -> str:
        if not binary:
            return ""
        try:
            result = subprocess.run([binary, "--version"], check=False, capture_output=True, text=True, timeout=3)
        except (OSError, subprocess.TimeoutExpired) as exc:
            self.last_error = str(exc)
            return ""
        output = (result.stdout or result.stderr or "").strip()
        return output.splitlines()[0] if output else ""

    def _external_process(self, binary: str | None) -> dict[str, Any] | None:
        if not binary:
            return None
        try:
            result = subprocess.run(["pgrep", "-af", "cloudflared"], check=False, capture_output=True, text=True, timeout=3)
        except (OSError, subprocess.TimeoutExpired):
            return None
        for line in result.stdout.splitlines():
            if "tunnel" not in line or "--url" not in line or self.local_url not in line:
                continue
            parts = line.strip().split(maxsplit=1)
            if not parts:
                continue
            try:
                pid = int(parts[0])
            except ValueError:
                continue
            if self.process and pid == self.process.pid:
                continue
            match = self._URL_PATTERN.search(line)
            return {
                "pid": pid,
                "command": parts[1] if len(parts) > 1 else "",
                "public_url": match.group(0).rstrip("/") if match else "",
            }
        return None


class AdminLoginPayload(BaseModel):
    password: str


class EvaluationTargetPayload(BaseModel):
    provider: str
    model: str


class EvaluateRunPayload(BaseModel):
    provider: str = "mock"
    target_model: str | None = None
    target_models: list[str] = Field(default_factory=list)
    targets: list[EvaluationTargetPayload] = Field(default_factory=list)
    judge_provider: str = DEFAULT_EVALUATION_JUDGE["provider"]
    judge_model: str = DEFAULT_EVALUATION_JUDGE["model"]
    mode: str = "both"
    modes: list[str] = Field(default_factory=list)
    screenshot_ids: list[str] = Field(default_factory=list)
    record_ids: list[str] = Field(default_factory=list)
    api_base_url: str = "https://api.openai.com/v1"
    api_key_env: str = "MULTIMODAL_API_KEY"
    ollama_base_url: str = DEFAULT_OLLAMA_BASE_URL
    deepseek_base_url: str = DEFAULT_DEEPSEEK_BASE_URL
    deepseek_api_key_env: str = "DEEPSEEK_API_KEY"
    judge_api_key_env: str = "JUDGE_API_KEY"
    request_timeout: float = 120
    max_retries: int = 2


def create_app(
    db_path: str | Path = "data/gesture_data.sqlite",
    mediapipe_assets: str = "cdn",
    env_path: str | Path | None = None,
    cloudflare_local_url: str = "http://127.0.0.1:8765",
) -> FastAPI:
    db_file = Path(db_path).expanduser().resolve()
    env_file = Path(env_path).expanduser().resolve() if env_path is not None else project_env_path()
    _load_app_env(env_file)
    conn = db.connect(db_file)
    try:
        db.init_db(conn)
    finally:
        conn.close()

    app = FastAPI(title="Gesture Atlas", version="0.2.0")
    app.state.db_path = db_file
    app.state.mediapipe_assets = mediapipe_assets
    app.state.env_path = env_file
    app.state.admin_password = os.environ.get(ADMIN_PASSWORD_ENV, "").strip()
    app.state.admin_cookie_secure = _env_flag(ADMIN_COOKIE_SECURE_ENV)
    app.state.admin_session_token = secrets.token_urlsafe(32)
    app.state.cloudflare = CloudflareTunnelManager(
        local_url=os.environ.get("GESTURE_CLOUDFLARE_LOCAL_URL", cloudflare_local_url).strip() or cloudflare_local_url,
        log_dir=db_file.parent / "cloudflare",
    )

    frontend_dist = Path(__file__).resolve().parent / "static" / "app"
    asset_dir = frontend_dist / "assets"
    if asset_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=asset_dir), name="frontend-assets")
    mediapipe_asset_dir = Path("assets") / "mediapipe"
    if mediapipe_assets == "local" and mediapipe_asset_dir.is_dir():
        app.mount("/assets/mediapipe", StaticFiles(directory=mediapipe_asset_dir), name="mediapipe-assets")

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse("/admin")

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon() -> Response:
        return Response(status_code=204)

    def require_admin(
        gesture_admin_session: str | None = Cookie(None),
        x_admin_token: str = Header(""),
    ) -> None:
        if not _admin_password_configured(app):
            return
        if _is_admin_cookie_valid(app, gesture_admin_session) or _is_admin_cookie_valid(app, x_admin_token):
            return
        raise HTTPException(status_code=401, detail="Admin authentication required")

    admin_required = Depends(require_admin)

    @app.get("/admin", include_in_schema=False)
    @app.get("/admin/{path:path}", include_in_schema=False)
    def admin_spa(path: str = "", gesture_admin_session: str | None = Cookie(None)):
        if path == "login":
            return _admin_login_page()
        if _admin_password_configured(app) and not _is_admin_cookie_valid(app, gesture_admin_session):
            return RedirectResponse("/admin/login")
        return _spa_response(frontend_dist)

    @app.get("/collect", include_in_schema=False)
    @app.get("/collect/{path:path}", include_in_schema=False)
    def collect_spa(path: str = "") -> HTMLResponse:
        return _spa_response(frontend_dist)

    @app.post("/api/admin/login")
    def admin_login(payload: AdminLoginPayload, response: Response) -> dict[str, str]:
        if not _admin_password_configured(app):
            raise HTTPException(status_code=503, detail=f"{ADMIN_PASSWORD_ENV} is not configured")
        if not hmac.compare_digest(payload.password, app.state.admin_password):
            raise HTTPException(status_code=401, detail="Invalid admin password")
        response.set_cookie(
            ADMIN_COOKIE_NAME,
            app.state.admin_session_token,
            httponly=True,
            samesite="lax",
            secure=bool(app.state.admin_cookie_secure),
        )
        return {"status": "ok"}

    @app.post("/api/admin/logout", dependencies=[admin_required])
    def admin_logout(response: Response) -> dict[str, str]:
        response.delete_cookie(ADMIN_COOKIE_NAME)
        return {"status": "ok"}

    @app.get("/api/admin/session")
    def admin_session_status(gesture_admin_session: str | None = Cookie(None)) -> dict[str, bool]:
        configured = _admin_password_configured(app)
        authenticated = (not configured) or _is_admin_cookie_valid(app, gesture_admin_session)
        return {"configured": configured, "authenticated": authenticated}

    @app.get("/api/admin/dashboard", dependencies=[admin_required])
    def admin_dashboard() -> dict[str, Any]:
        with _connect(app) as conn:
            collection_config = db.get_collection_config(conn)
            collection = db.collection_analysis(conn, int(collection_config["coverage_target_users"]))["summary"]
            return {
                "users": len(db.list_user_summaries(conn)),
                "screenshots": len(db.list_screenshots(conn)),
                "records": db.count_gesture_records(conn),
                "responses": len(db.list_questionnaire_responses(conn)),
                "collection": collection,
            }

    @app.get("/api/admin/collection-analysis", dependencies=[admin_required])
    def admin_collection_analysis() -> dict[str, Any]:
        with _connect(app) as conn:
            collection_config = db.get_collection_config(conn)
            analysis = db.collection_analysis(conn, int(collection_config["coverage_target_users"]))
            return {
                "config": collection_config,
                "summary": analysis["summary"],
                "screenshots": [_serialize_screenshot(item) for item in analysis["screenshots"]],
            }

    @app.get("/api/admin/collection-analysis/export", dependencies=[admin_required])
    def admin_collection_analysis_export(format: str = "json") -> Response:
        with _connect(app) as conn:
            collection_config = db.get_collection_config(conn)
            coverage_target = int(collection_config["coverage_target_users"])
            if format == "csv":
                return PlainTextResponse(
                    db.collection_analysis_csv(conn, coverage_target),
                    media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=collection-analysis.csv"},
                )
            if format != "json":
                raise HTTPException(status_code=400, detail="format must be csv or json")
            analysis = db.collection_analysis(conn, coverage_target)
            payload = json.dumps(
                {
                    "config": collection_config,
                    "summary": analysis["summary"],
                    "screenshots": [_serialize_screenshot(item) for item in analysis["screenshots"]],
                },
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
            return Response(
                content=payload,
                media_type="application/json",
                headers={"Content-Disposition": "attachment; filename=collection-analysis.json"},
            )

    @app.get("/api/admin/collection-config", dependencies=[admin_required])
    def admin_collection_config() -> dict[str, Any]:
        with _connect(app) as conn:
            return db.get_collection_config(conn)

    @app.put("/api/admin/collection-config", dependencies=[admin_required])
    def admin_update_collection_config(payload: CollectionConfigPayload) -> dict[str, Any]:
        values = {key: value for key, value in payload.model_dump().items() if value is not None}
        with _connect(app) as conn:
            return db.update_collection_config(conn, values)

    @app.get("/api/admin/cloudflare/status", dependencies=[admin_required])
    def admin_cloudflare_status() -> dict[str, Any]:
        return app.state.cloudflare.status()

    @app.post("/api/admin/cloudflare/start", dependencies=[admin_required])
    def admin_cloudflare_start() -> dict[str, Any]:
        try:
            return app.state.cloudflare.start()
        except RuntimeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/admin/cloudflare/stop", dependencies=[admin_required])
    def admin_cloudflare_stop() -> dict[str, Any]:
        return app.state.cloudflare.stop()

    @app.post("/api/admin/collection-packages/preview", dependencies=[admin_required])
    async def admin_collection_package_preview(package_file: UploadFile = File(...)) -> dict[str, Any]:
        content = await _read_upload_limited(package_file, MAX_COLLECTION_VIDEO_BYTES * 20)
        with _connect(app) as conn:
            try:
                return inspect_package_bytes(conn, content)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/admin/collection-packages/import", dependencies=[admin_required])
    async def admin_collection_package_import(package_file: UploadFile = File(...)) -> dict[str, Any]:
        content = await _read_upload_limited(package_file, MAX_COLLECTION_VIDEO_BYTES * 20)
        with _connect(app) as conn:
            try:
                return merge_package_bytes(conn, content, app.state.db_path.parent / "media")
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/admin/provider-settings", dependencies=[admin_required])
    def get_provider_settings() -> dict[str, Any]:
        return {
            "env_path": str(app.state.env_path),
            "providers": provider_api_settings(app.state.env_path),
        }

    @app.put("/api/admin/provider-settings", dependencies=[admin_required])
    def save_provider_settings(payload: ProviderSettingsPayload) -> dict[str, Any]:
        return {
            "env_path": str(app.state.env_path),
            "providers": update_provider_api_keys(
                openai_api_key=payload.openai_api_key,
                gemini_api_key=payload.gemini_api_key,
                google_gemini_api_key=payload.google_gemini_api_key,
                google_gemini_base_url=payload.google_gemini_base_url,
                openrouter_api_key=payload.openrouter_api_key,
                openrouter_base_url=payload.openrouter_base_url,
                qwen_api_key=payload.qwen_api_key,
                deepseek_api_key=payload.deepseek_api_key,
                shared_api_key=payload.shared_api_key,
                env_path=app.state.env_path,
            ),
        }

    @app.get("/api/admin/questionnaire-templates", dependencies=[admin_required])
    def questionnaire_templates() -> list[dict[str, Any]]:
        with _connect(app) as conn:
            return db.list_questionnaire_templates(conn)

    @app.get("/api/admin/questionnaire", dependencies=[admin_required])
    def questionnaire() -> dict[str, Any]:
        with _connect(app) as conn:
            template = db.get_active_questionnaire_template(conn)
            if template is None:
                raise HTTPException(status_code=404, detail="No active questionnaire")
            questions = template.get("questions", [])
            template["included_questions"] = [question for question in questions if question.get("included")]
            template["candidate_questions"] = [question for question in questions if not question.get("included")]
            return template

    @app.post("/api/admin/questionnaire/questions", dependencies=[admin_required])
    def create_question(payload: QuestionPayload) -> dict[str, Any]:
        with _connect(app) as conn:
            template = db.get_active_questionnaire_template(conn)
            if template is None:
                raise HTTPException(status_code=404, detail="No active questionnaire")
            question_id = db.create_questionnaire_question(conn, template_id=template["template_id"], **payload.model_dump())
            return db.get_questionnaire_template(conn, template["template_id"]) or {}

    @app.put("/api/admin/questionnaire/questions/{question_id}", dependencies=[admin_required])
    def update_question(question_id: str, payload: QuestionPayload) -> dict[str, str]:
        with _connect(app) as conn:
            db.update_questionnaire_question(conn, question_id=question_id, **payload.model_dump())
            return {"status": "ok"}

    @app.post("/api/admin/questionnaire/questions/{question_id}/include", dependencies=[admin_required])
    def include_question(question_id: str) -> dict[str, str]:
        with _connect(app) as conn:
            db.set_question_included(conn, question_id, True)
            return {"status": "included"}

    @app.post("/api/admin/questionnaire/questions/{question_id}/remove", dependencies=[admin_required])
    def remove_question(question_id: str) -> dict[str, str]:
        with _connect(app) as conn:
            db.set_question_included(conn, question_id, False)
            return {"status": "removed"}

    @app.post("/api/admin/questionnaire/questions/{question_id}/toggle-active", dependencies=[admin_required])
    def toggle_question(question_id: str) -> dict[str, str]:
        with _connect(app) as conn:
            db.toggle_question_active(conn, question_id)
            return {"status": "ok"}

    @app.post("/api/admin/questionnaire-templates", dependencies=[admin_required])
    def create_template(payload: TemplateCreate) -> dict[str, Any]:
        with _connect(app) as conn:
            template_id = db.create_questionnaire_template(
                conn,
                name=payload.name,
                description=payload.description,
                language=payload.language,
            )
            return db.get_questionnaire_template(conn, template_id) or {}

    @app.put("/api/admin/questionnaire-templates/{template_id}", dependencies=[admin_required])
    def update_template(template_id: str, payload: TemplateUpdate) -> dict[str, Any]:
        with _connect(app) as conn:
            db.update_questionnaire_template(
                conn,
                template_id=template_id,
                name=payload.name,
                description=payload.description,
                language=payload.language,
            )
            return db.get_questionnaire_template(conn, template_id) or {}

    @app.post("/api/admin/questionnaire-templates/{template_id}/activate", dependencies=[admin_required])
    def activate_template(template_id: str) -> dict[str, Any]:
        with _connect(app) as conn:
            db.activate_questionnaire_template(conn, template_id)
            return db.get_questionnaire_template(conn, template_id) or {}

    @app.delete("/api/admin/questionnaire-templates/{template_id}", dependencies=[admin_required])
    def delete_template(template_id: str) -> dict[str, str]:
        with _connect(app) as conn:
            action = db.delete_questionnaire_template(conn, template_id)
            return {"action": action}

    @app.get("/api/admin/questionnaire-templates/{template_id}/questions", dependencies=[admin_required])
    def template_questions(template_id: str) -> list[dict[str, Any]]:
        with _connect(app) as conn:
            return db.list_questionnaire_questions(conn, template_id)

    @app.post("/api/admin/questionnaire-templates/{template_id}/questions", dependencies=[admin_required])
    def create_template_question(template_id: str, payload: QuestionPayload) -> dict[str, Any]:
        with _connect(app) as conn:
            question_id = db.create_questionnaire_question(conn, template_id=template_id, **payload.model_dump())
            return {"question_id": question_id}

    @app.put("/api/admin/questions/{question_id}", dependencies=[admin_required])
    def update_template_question(question_id: str, payload: QuestionPayload) -> dict[str, str]:
        with _connect(app) as conn:
            db.update_questionnaire_question(conn, question_id=question_id, **payload.model_dump())
            return {"status": "ok"}

    @app.delete("/api/admin/questions/{question_id}", dependencies=[admin_required])
    def delete_template_question(question_id: str) -> dict[str, str]:
        with _connect(app) as conn:
            db.delete_questionnaire_question(conn, question_id)
            return {"status": "deleted"}

    @app.get("/api/admin/questionnaire-responses", dependencies=[admin_required])
    def questionnaire_responses(user_id: str = "", template_id: str = "") -> list[dict[str, Any]]:
        with _connect(app) as conn:
            return db.list_questionnaire_responses(conn, user_id=user_id, template_id=template_id)

    @app.delete("/api/admin/questionnaire-responses/{response_id}", dependencies=[admin_required])
    def delete_response(response_id: str) -> dict[str, str]:
        with _connect(app) as conn:
            db.delete_questionnaire_response(conn, response_id)
            return {"status": "deleted"}

    @app.get("/api/admin/screenshots", dependencies=[admin_required])
    def admin_screenshots() -> list[dict[str, Any]]:
        with _connect(app) as conn:
            return [_serialize_screenshot(item) for item in db.list_screenshots(conn)]

    @app.get("/api/admin/screenshots/{screenshot_id}", dependencies=[admin_required])
    def admin_screenshot(screenshot_id: str) -> dict[str, Any]:
        with _connect(app) as conn:
            item = db.get_screenshot(conn, screenshot_id)
            if item is None:
                raise HTTPException(status_code=404, detail="Screenshot not found")
            payload = _serialize_screenshot(item)
            records = []
            for record in db.list_screenshot_records(conn, screenshot_id):
                serialized = _serialize_record(record)
                serialized["cross_evaluations"] = db.list_cross_evaluations_for_record(conn, str(record["record_id"]))
                records.append(serialized)
            payload["records"] = records
            payload["record_count"] = len(payload["records"])
            return payload

    @app.post("/api/admin/screenshots", dependencies=[admin_required])
    async def create_screenshot(
        screenshot_path: str = Form(""),
        ui_categories: str = Form(""),
        person_categories: str = Form(""),
        core_intent: str = Form(""),
        system_os: str = Form("windows"),
        collection_enabled: bool = Form(False),
        screen_source: str = Form("manual"),
        screen_generator_version: str = Form(""),
        notes: str = Form(""),
        screenshot_file: UploadFile | None = File(None),
    ) -> dict[str, Any]:
        with _connect(app) as conn:
            final_path = screenshot_path.strip()
            if screenshot_file is not None:
                final_path = _save_screenshot_upload(app, screenshot_file)
            if not final_path:
                raise HTTPException(status_code=400, detail="screenshot_path or screenshot_file is required")
            resolved_core_intent = core_intent.strip() or _workflow_core_intent_for_screenshot(final_path)
            screenshot_id = db.create_screenshot(
                conn,
                screenshot_path=final_path,
                ui_categories=db.parse_list_field(ui_categories),
                person_categories=db.parse_list_field(person_categories),
                core_intent=resolved_core_intent,
                system_os=system_os,
                collection_enabled=collection_enabled,
                screen_source=screen_source,
                screen_generator_version=screen_generator_version or None,
                notes=notes,
            )
            created = db.get_screenshot(conn, screenshot_id)
            return _serialize_screenshot(created) if created else {}

    @app.put("/api/admin/screenshots/{screenshot_id}", dependencies=[admin_required])
    def update_screenshot(
        screenshot_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        with _connect(app) as conn:
            current = db.get_screenshot(conn, screenshot_id)
            if current is None:
                raise HTTPException(status_code=404, detail="Screenshot not found")
            db.update_screenshot(
                conn,
                screenshot_id=screenshot_id,
                screenshot_path=str(payload.get("screenshot_path", current["screenshot_path"])),
                ui_categories=list(payload.get("ui_categories", current.get("ui_categories", []))),
                person_categories=list(payload.get("person_categories", current.get("person_categories", []))),
                core_intent=str(payload.get("core_intent", current.get("core_intent", ""))),
                system_os=str(payload.get("system_os", current.get("system_os", "windows"))),
                collection_enabled=bool(payload.get("collection_enabled", current.get("collection_enabled", False))),
                screen_source=str(payload.get("screen_source", current.get("screen_source", "manual"))),
                screen_generator_version=payload.get("screen_generator_version", current.get("screen_generator_version")),
                notes=str(payload.get("notes", current.get("notes", ""))),
            )
            updated = db.get_screenshot(conn, screenshot_id)
            return _serialize_screenshot(updated) if updated else {}

    @app.delete("/api/admin/screenshots/{screenshot_id}", dependencies=[admin_required])
    def delete_screenshot(screenshot_id: str) -> dict[str, str]:
        with _connect(app) as conn:
            db.delete_screenshot(conn, screenshot_id)
            return {"status": "deleted"}

    @app.get("/api/admin/records", dependencies=[admin_required])
    def admin_records(user_id: str = "", screenshot_id: str = "", query: str = "", system_os: str = "") -> list[dict[str, Any]]:
        with _connect(app) as conn:
            return [_serialize_record(item) for item in db.list_records(conn, user_id=user_id, screenshot_id=screenshot_id, query=query, system_os=system_os)]

    @app.get("/api/admin/records/{record_id}", dependencies=[admin_required])
    def admin_record(record_id: str) -> dict[str, Any]:
        with _connect(app) as conn:
            item = db.get_record(conn, record_id)
            if item is None:
                raise HTTPException(status_code=404, detail="Record not found")
            payload = _serialize_record(item)
            payload["cross_evaluations"] = db.list_cross_evaluations_for_record(conn, record_id)
            return payload

    @app.delete("/api/admin/records/{record_id}", dependencies=[admin_required])
    def delete_record(record_id: str) -> dict[str, str]:
        with _connect(app) as conn:
            db.delete_gesture_record(conn, record_id)
            return {"status": "deleted"}

    @app.get("/api/admin/users", dependencies=[admin_required])
    def admin_users() -> list[dict[str, Any]]:
        with _connect(app) as conn:
            return db.list_user_summaries(conn)

    @app.get("/api/admin/users/{user_id}", dependencies=[admin_required])
    def admin_user(user_id: str) -> dict[str, Any]:
        with _connect(app) as conn:
            user = db.get_user(conn, user_id)
            if user is None:
                raise HTTPException(status_code=404, detail="User not found")
            user["records"] = [_serialize_record_group(group) for group in db.list_user_records_grouped(conn, user_id)]
            user["questionnaire"] = db.get_questionnaire(conn, user_id)
            user["questionnaire_responses"] = db.list_questionnaire_responses(conn, user_id=user_id)
            return user

    @app.delete("/api/admin/users/{user_id}", dependencies=[admin_required])
    def delete_user(user_id: str) -> dict[str, str]:
        with _connect(app) as conn:
            user = db.get_user(conn, user_id)
            if user is None:
                raise HTTPException(status_code=404, detail="User not found")
            db.delete_user(conn, user_id)
            return {"status": "deleted"}

    @app.get("/api/admin/media/screenshots/{screenshot_id}", dependencies=[admin_required])
    def admin_screenshot_media(screenshot_id: str) -> FileResponse:
        with _connect(app) as conn:
            screenshot = db.get_screenshot(conn, screenshot_id)
            if screenshot is None:
                raise HTTPException(status_code=404, detail="Screenshot not found")
            return _media_file_response(str(screenshot["screenshot_path"]), _storage_root(app))

    @app.get("/api/admin/media/records/{record_id}", dependencies=[admin_required])
    def admin_record_media(record_id: str) -> FileResponse:
        with _connect(app) as conn:
            record = db.get_record(conn, record_id)
            if record is None:
                raise HTTPException(status_code=404, detail="Record not found")
            return _media_file_response(str(record["video_path"]), _storage_root(app))

    @app.get("/api/collect/config")
    def collect_config() -> dict[str, Any]:
        with _connect(app) as conn:
            return db.get_collection_config(conn)

    @app.post("/api/collect/start")
    def collect_start(payload: CollectStartPayload) -> dict[str, Any]:
        if not payload.consent_accepted:
            raise HTTPException(status_code=400, detail="consent_accepted=true is required")
        with _connect(app) as conn:
            existing = db.find_user_by_display_name(conn, payload.username)
            if existing:
                return {"confirm_user": True, "user_id": existing["user_id"], "display_name": existing["display_name"]}
            user_id = db.create_user(conn, payload.username, "created_from_collection")
            try:
                session_id = db.create_collection_session(
                    conn,
                    user_id=user_id,
                    sampling_mode=payload.sampling_mode or "coverage_gap",
                    target_count=payload.target_count or db.DEFAULT_COLLECTION_TARGET_COUNT,
                    published_only=True,
                    consent_version=db.CONSENT_VERSION,
                    consent_accepted=payload.consent_accepted,
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            session = db.get_collection_session(conn, session_id)
            return {"session_id": session_id, "user_id": user_id, "access_token": session["access_token"] if session else ""}

    @app.post("/api/collect/confirm-user")
    def collect_confirm_user(payload: CollectConfirmPayload) -> dict[str, Any]:
        if not payload.consent_accepted:
            raise HTTPException(status_code=400, detail="consent_accepted=true is required")
        with _connect(app) as conn:
            try:
                session_id = db.create_collection_session(
                    conn,
                    user_id=payload.user_id,
                    sampling_mode=payload.sampling_mode or "coverage_gap",
                    target_count=payload.target_count or db.DEFAULT_COLLECTION_TARGET_COUNT,
                    published_only=True,
                    consent_version=db.CONSENT_VERSION,
                    consent_accepted=payload.consent_accepted,
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            session = db.get_collection_session(conn, session_id)
            return {"session_id": session_id, "user_id": payload.user_id, "access_token": session["access_token"] if session else ""}

    @app.get("/api/collect/sessions/{session_id}")
    def collect_session(session_id: str, x_collect_token: str = Header("")) -> dict[str, Any]:
        with _connect(app) as conn:
            session = db.get_collection_session(conn, session_id)
            if session is None:
                raise HTTPException(status_code=404, detail="Session not found")
            _require_collect_token(session, x_collect_token)
            item = db.get_current_collection_item(conn, session_id)
            return _collect_session_payload(conn, session, item)

    @app.get("/api/collect/sessions/{session_id}/items/{item_id}")
    def collect_item(session_id: str, item_id: str, x_collect_token: str = Header("")) -> dict[str, Any]:
        with _connect(app) as conn:
            session = db.get_collection_session(conn, session_id)
            if session is None:
                raise HTTPException(status_code=404, detail="Session not found")
            _require_collect_token(session, x_collect_token)
            item = db.get_collection_item(conn, session_id, item_id)
            if item is None or not int(item.get("collection_enabled", 0)):
                raise HTTPException(status_code=404, detail="Collection item not found")
            return {"session": _serialize_collection_session(session), "item": _serialize_collect_item(item)}

    @app.post("/api/collect/sessions/{session_id}/items/{item_id}/submit")
    async def collect_submit(
        session_id: str,
        item_id: str,
        hand_detected: str = Form(...),
        self_gesture_description: str = Form(...),
        self_intent_description: str = Form(...),
        target_bbox: str = Form(...),
        video_metadata: str = Form("{}"),
        client_record_id: str = Form(""),
        video_file: UploadFile = File(...),
        x_collect_token: str = Header(""),
    ) -> dict[str, Any]:
        if hand_detected != "true":
            raise HTTPException(status_code=400, detail="hand_detected=true is required")
        if not self_gesture_description.strip() or not self_intent_description.strip():
            raise HTTPException(status_code=400, detail="gesture and intent descriptions are required")
        if video_file.content_type not in ALLOWED_COLLECTION_VIDEO_TYPES:
            raise HTTPException(status_code=400, detail="video_file must be video/webm")
        bbox = _parse_bbox(target_bbox)
        metadata = _parse_json_object(video_metadata, "video_metadata")
        with _connect(app) as conn:
            session = db.get_collection_session(conn, session_id)
            if session is None:
                raise HTTPException(status_code=404, detail="Collection item not found")
            _require_collect_token(session, x_collect_token)
            item = db.get_collection_item(conn, session_id, item_id)
            if item is None or not int(item.get("collection_enabled", 0)):
                raise HTTPException(status_code=404, detail="Collection item not found")
            existing = db.get_collection_record_by_client_record_id(
                conn,
                session_id=session_id,
                item_id=item_id,
                client_record_id=client_record_id,
            )
            if existing is not None:
                return _collect_submit_response(conn, session, session_id, str(existing["record_id"]))
            current = db.get_current_collection_item(conn, session_id)
            if current is None or current["item_id"] != item_id:
                raise HTTPException(status_code=404, detail="Collection item not found")
            content = await _read_upload_limited(video_file, MAX_COLLECTION_VIDEO_BYTES)
            metadata.setdefault("file_size", len(content))
            video_path = _save_collection_video(app, session["user_id"], session_id, item_id, content, client_record_id)
            record_id = db.complete_collection_item(
                conn,
                session_id=session_id,
                item_id=item_id,
                video_path=video_path,
                self_gesture_description=self_gesture_description,
                self_intent_description=self_intent_description,
                target_bbox=bbox,
                video_metadata=metadata,
                hand_detected=True,
                client_record_id=client_record_id,
            )
            return _collect_submit_response(conn, session, session_id, record_id)

    @app.post("/api/collect/sessions/{session_id}/items/{item_id}/skip")
    def collect_skip(session_id: str, item_id: str, x_collect_token: str = Header("")) -> dict[str, Any]:
        with _connect(app) as conn:
            session = db.get_collection_session(conn, session_id)
            if session is None:
                raise HTTPException(status_code=404, detail="Session not found")
            _require_collect_token(session, x_collect_token)
            current = db.get_current_collection_item(conn, session_id)
            if current is None or current["item_id"] != item_id or not int(current.get("collection_enabled", 0)):
                raise HTTPException(status_code=404, detail="Collection item not found")
            try:
                result = db.skip_collection_item(conn, session_id=session_id, item_id=item_id)
            except ValueError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            next_item = result.get("next_item") or db.get_current_collection_item(conn, session_id)
            if next_item is None:
                if not db.questionnaire_exists(conn, session["user_id"]):
                    return _with_next_task(conn, session, {"next": "questionnaire", "user_id": session["user_id"], "skipped_item_id": item_id, "progress": result["progress"]})
                return _with_next_task(conn, session, {"next": "review", "session_id": session_id, "skipped_item_id": item_id, "progress": result["progress"]})
            return {"next": "session", "session_id": session_id, "skipped_item_id": item_id, "progress": result["progress"]}

    @app.post("/api/collect/sessions/{session_id}/items/{item_id}/defer")
    def collect_defer(session_id: str, item_id: str, x_collect_token: str = Header("")) -> dict[str, Any]:
        with _connect(app) as conn:
            session = db.get_collection_session(conn, session_id)
            if session is None:
                raise HTTPException(status_code=404, detail="Session not found")
            _require_collect_token(session, x_collect_token)
            current = db.get_current_collection_item(conn, session_id)
            if current is None or current["item_id"] != item_id or not int(current.get("collection_enabled", 0)):
                raise HTTPException(status_code=404, detail="Collection item not found")
            try:
                result = db.defer_collection_item(conn, session_id=session_id, item_id=item_id)
            except ValueError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            next_item = db.get_current_collection_item(conn, session_id)
            if next_item is None:
                if not db.questionnaire_exists(conn, session["user_id"]):
                    return _with_next_task(conn, session, {"next": "questionnaire", "user_id": session["user_id"], "deferred_item_id": item_id, "progress": result["progress"]})
                return _with_next_task(conn, session, {"next": "review", "session_id": session_id, "deferred_item_id": item_id, "progress": result["progress"]})
            return {"next": "session", "session_id": session_id, "deferred_item_id": item_id, "progress": result["progress"]}

    @app.post("/api/collect/sessions/{session_id}/stop")
    def collect_stop(session_id: str, x_collect_token: str = Header("")) -> dict[str, Any]:
        with _connect(app) as conn:
            session = db.get_collection_session(conn, session_id)
            if session is None:
                raise HTTPException(status_code=404, detail="Session not found")
            _require_collect_token(session, x_collect_token)
            try:
                result = db.stop_collection_session(conn, session_id=session_id)
            except ValueError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            if not db.questionnaire_exists(conn, session["user_id"]):
                return _with_next_task(conn, session, {"next": "questionnaire", "user_id": session["user_id"], "progress": result["progress"]})
            return _with_next_task(conn, session, {"next": "review", "session_id": session_id, "progress": result["progress"]})

    @app.post("/api/collect/sessions/{session_id}/final-submit")
    async def collect_final_submit(
        session_id: str,
        records_json: str = Form(...),
        video_files: list[UploadFile] = File(default_factory=list),
        x_collect_token: str = Header(""),
    ) -> dict[str, Any]:
        with _connect(app) as conn:
            session = db.get_collection_session(conn, session_id)
            if session is None:
                raise HTTPException(status_code=404, detail="Session not found")
            _require_collect_token(session, x_collect_token)
            records = _parse_final_submit_records(records_json)
            uploads = {Path(upload.filename or "").stem: upload for upload in video_files}
            imported = 0
            skipped = 0
            record_ids: list[str] = []
            for record in records:
                try:
                    record_id = await _store_final_submit_record(app, conn, session, record, uploads)
                except ValueError as exc:
                    raise HTTPException(status_code=400, detail=str(exc)) from exc
                if record_id:
                    imported += 1
                    record_ids.append(record_id)
                else:
                    skipped += 1
            return {"imported": imported, "skipped": skipped, "record_ids": record_ids, "next": "review", "session_id": session_id}

    @app.get("/api/collect/sessions/{session_id}/cross-evaluations/{task_id}")
    def collect_cross_evaluation(session_id: str, task_id: str, x_collect_token: str = Header("")) -> dict[str, Any]:
        with _connect(app) as conn:
            session = db.get_collection_session(conn, session_id)
            if session is None:
                raise HTTPException(status_code=404, detail="Session not found")
            _require_collect_token(session, x_collect_token)
            task = db.get_cross_evaluation_task(conn, session_id=session_id, task_id=task_id)
            if task is None:
                raise HTTPException(status_code=404, detail="Cross evaluation task not found")
            return _serialize_cross_evaluation_task(task, db.get_collection_progress(conn, session_id))

    @app.post("/api/collect/sessions/{session_id}/cross-evaluations/{task_id}/submit")
    def collect_cross_evaluation_submit(
        session_id: str,
        task_id: str,
        payload: CrossEvaluationSubmitPayload,
        x_collect_token: str = Header(""),
    ) -> dict[str, Any]:
        if not payload.gesture_description.strip() or not payload.intent_guess.strip():
            raise HTTPException(status_code=400, detail="gesture_description and intent_guess are required")
        with _connect(app) as conn:
            session = db.get_collection_session(conn, session_id)
            if session is None:
                raise HTTPException(status_code=404, detail="Session not found")
            _require_collect_token(session, x_collect_token)
            task = db.get_cross_evaluation_task(conn, session_id=session_id, task_id=task_id)
            if task is None:
                raise HTTPException(status_code=404, detail="Cross evaluation task not found")
            response = db.submit_cross_evaluation_response(
                conn,
                task_id=task_id,
                gesture_description=payload.gesture_description,
                intent_guess=payload.intent_guess,
                client_metadata=payload.client_metadata,
            )
            return _cross_evaluation_next_response(conn, session, response)

    @app.post("/api/collect/sessions/{session_id}/cross-evaluations/{task_id}/skip")
    def collect_cross_evaluation_skip(session_id: str, task_id: str, x_collect_token: str = Header("")) -> dict[str, Any]:
        with _connect(app) as conn:
            session = db.get_collection_session(conn, session_id)
            if session is None:
                raise HTTPException(status_code=404, detail="Session not found")
            _require_collect_token(session, x_collect_token)
            task = db.get_cross_evaluation_task(conn, session_id=session_id, task_id=task_id)
            if task is None:
                raise HTTPException(status_code=404, detail="Cross evaluation task not found")
            response = db.skip_cross_evaluation_task(conn, task_id=task_id)
            return _cross_evaluation_next_response(conn, session, response)

    @app.post("/api/collect/sessions/{session_id}/items/{item_id}/retake")
    async def collect_retake(
        session_id: str,
        item_id: str,
        hand_detected: str = Form(...),
        self_gesture_description: str = Form(...),
        self_intent_description: str = Form(...),
        target_bbox: str = Form(...),
        video_metadata: str = Form("{}"),
        client_record_id: str = Form(""),
        video_file: UploadFile = File(...),
        x_collect_token: str = Header(""),
    ) -> dict[str, Any]:
        if hand_detected != "true":
            raise HTTPException(status_code=400, detail="hand_detected=true is required")
        if not self_gesture_description.strip() or not self_intent_description.strip():
            raise HTTPException(status_code=400, detail="gesture and intent descriptions are required")
        if video_file.content_type not in ALLOWED_COLLECTION_VIDEO_TYPES:
            raise HTTPException(status_code=400, detail="video_file must be video/webm")
        bbox = _parse_bbox(target_bbox)
        metadata = _parse_json_object(video_metadata, "video_metadata")
        with _connect(app) as conn:
            session = db.get_collection_session(conn, session_id)
            if session is None:
                raise HTTPException(status_code=404, detail="Session not found")
            _require_collect_token(session, x_collect_token)
            item = db.get_collection_item(conn, session_id, item_id)
            if item is None or not int(item.get("collection_enabled", 0)):
                raise HTTPException(status_code=404, detail="Collection item not found")
            existing = db.get_collection_record_by_client_record_id(
                conn,
                session_id=session_id,
                item_id=item_id,
                client_record_id=client_record_id,
            )
            if existing is not None:
                return {"next": "review", "session_id": session_id, "record_id": str(existing["record_id"])}
            content = await _read_upload_limited(video_file, MAX_COLLECTION_VIDEO_BYTES)
            metadata.setdefault("file_size", len(content))
            video_path = _save_collection_video(app, session["user_id"], session_id, item_id, content, client_record_id)
            record_id = db.retake_collection_item(
                conn,
                session_id=session_id,
                item_id=item_id,
                video_path=video_path,
                self_gesture_description=self_gesture_description,
                self_intent_description=self_intent_description,
                target_bbox=bbox,
                video_metadata=metadata,
                hand_detected=True,
                client_record_id=client_record_id,
            )
            return {"next": "review", "session_id": session_id, "record_id": record_id}

    @app.post("/api/collect/sessions/{session_id}/items/{item_id}/delete-record")
    def collect_delete_record(session_id: str, item_id: str, x_collect_token: str = Header("")) -> dict[str, Any]:
        with _connect(app) as conn:
            session = db.get_collection_session(conn, session_id)
            if session is None:
                raise HTTPException(status_code=404, detail="Session not found")
            _require_collect_token(session, x_collect_token)
            item = db.get_collection_item(conn, session_id, item_id)
            if item is None or str(item.get("session_id")) != session_id:
                raise HTTPException(status_code=404, detail="Collection item not found")
            try:
                result = db.delete_collection_item_record(conn, session_id=session_id, item_id=item_id)
            except ValueError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            return {
                "next": "review",
                "session_id": session_id,
                "item_id": item_id,
                "deleted_record_id": result["deleted_record_id"],
                "already_deleted": result["already_deleted"],
                "progress": result["progress"],
            }

    @app.get("/api/collect/questionnaire/active")
    def collect_active_questionnaire() -> dict[str, Any]:
        with _connect(app) as conn:
            template = db.get_active_questionnaire_template(conn)
            if template is None:
                raise HTTPException(status_code=404, detail="No active questionnaire template")
            template["questions"] = [question for question in template["questions"] if question.get("included") and question["is_active"]]
            return template

    @app.get("/api/collect/mediapipe-config")
    def collect_mediapipe_config() -> dict[str, str]:
        return _mediapipe_config(str(app.state.mediapipe_assets))

    @app.post("/api/collect/questionnaire/responses")
    async def collect_questionnaire_response(request: Request, x_collect_token: str = Header("")) -> dict[str, Any]:
        payload = await _read_questionnaire_response_payload(request)
        with _connect(app) as conn:
            template = db.get_active_questionnaire_template(conn)
            if template is None:
                raise HTTPException(status_code=404, detail="No active questionnaire template")
            if not payload.session_id:
                raise HTTPException(status_code=400, detail="session_id is required")
            if payload.session_id:
                session = db.get_collection_session(conn, payload.session_id)
                if session is None or session["user_id"] != payload.user_id:
                    raise HTTPException(status_code=404, detail="Session not found")
                _require_collect_token(session, x_collect_token)
            missing_required = _missing_required_questionnaire_keys(template, payload.answers)
            if missing_required:
                raise HTTPException(status_code=400, detail=f"Missing required questionnaire answers: {', '.join(missing_required)}")
            response_id = db.save_questionnaire_response(conn, user_id=payload.user_id, template_id=template["template_id"], answers=payload.answers)
            return {"response_id": response_id, "next": "review" if payload.session_id else "home"}

    @app.get("/api/collect/sessions/{session_id}/review")
    def collect_review(session_id: str, x_collect_token: str = Header("")) -> dict[str, Any]:
        with _connect(app) as conn:
            session = db.get_collection_session(conn, session_id)
            if session is None:
                raise HTTPException(status_code=404, detail="Session not found")
            _require_collect_token(session, x_collect_token)
            preview = _session_preview(conn, session_id)
            return preview

    @app.get("/api/collect/sessions/{session_id}/package.zip")
    def collect_session_package(session_id: str, x_collect_token: str = Header("")) -> StreamingResponse:
        with _connect(app) as conn:
            session = db.get_collection_session(conn, session_id)
            if session is None:
                raise HTTPException(status_code=404, detail="Session not found")
            _require_collect_token(session, x_collect_token)
            package_bytes = build_session_zip(conn, session_id)
        filename = f"collection-{_safe_part(session_id)}.zip"
        return StreamingResponse(
            iter([package_bytes]),
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.get("/api/collect/media/screenshots/{screenshot_id}")
    def collect_screenshot_media(screenshot_id: str) -> FileResponse:
        with _connect(app) as conn:
            screenshot = db.get_screenshot(conn, screenshot_id)
            if screenshot is None or not int(screenshot.get("collection_enabled", 0)):
                raise HTTPException(status_code=404, detail="Screenshot not found")
            return _media_file_response(str(screenshot["screenshot_path"]), _storage_root(app))

    @app.get("/api/collect/media/records/{record_id}")
    def collect_record_media(record_id: str, session_id: str, token: str = "", x_collect_token: str = Header("")) -> FileResponse:
        with _connect(app) as conn:
            session = db.get_collection_session(conn, session_id)
            if session is None:
                raise HTTPException(status_code=404, detail="Session not found")
            _require_collect_token(session, x_collect_token or token)
            if not _record_belongs_to_session(conn, session_id, record_id) and not db.cross_evaluation_record_assigned_to_session(conn, session_id=session_id, record_id=record_id):
                raise HTTPException(status_code=404, detail="Record not found")
            record = db.get_record(conn, record_id)
            if record is None:
                raise HTTPException(status_code=404, detail="Record not found")
            return _media_file_response(str(record["video_path"]), _storage_root(app))

    @app.get("/api/evaluate/models", dependencies=[admin_required])
    def evaluate_models(provider: str, ollama_base_url: str = DEFAULT_OLLAMA_BASE_URL) -> dict[str, Any]:
        return {"models": list_provider_models(provider=provider, ollama_base_url=ollama_base_url)}

    @app.get("/api/evaluate/provider-config", dependencies=[admin_required])
    def evaluate_provider_config() -> dict[str, Any]:
        return provider_config_for_browser()

    @app.get("/api/evaluate/runs", dependencies=[admin_required])
    def evaluate_runs() -> list[dict[str, Any]]:
        with _connect(app) as conn:
            return db.list_evaluation_runs(conn)

    @app.get("/api/evaluate/runs/{run_id}", dependencies=[admin_required])
    def evaluate_run(run_id: str) -> dict[str, Any]:
        with _connect(app) as conn:
            run = db.get_evaluation_run(conn, run_id)
            if run is None:
                raise HTTPException(status_code=404, detail="Run not found")
            return run

    @app.get("/api/evaluate/runs/{run_id}/status", dependencies=[admin_required])
    def evaluate_run_status(run_id: str) -> dict[str, Any]:
        with _connect(app) as conn:
            run = db.get_evaluation_run(conn, run_id)
            if run is None:
                raise HTTPException(status_code=404, detail="Run not found")
            return {"run_id": run["run_id"], "status": run["status"], "summary": run.get("summary")}

    @app.get("/api/evaluate/runs/{run_id}/progress", dependencies=[admin_required])
    def evaluate_run_progress(run_id: str) -> dict[str, Any]:
        with _connect(app) as conn:
            run = db.get_evaluation_run(conn, run_id)
            if run is None:
                raise HTTPException(status_code=404, detail="Run not found")
        return _build_evaluation_progress(run)

    @app.get("/api/evaluate/runs/{run_id}/detail", dependencies=[admin_required])
    def evaluate_run_detail(run_id: str) -> dict[str, Any]:
        with _connect(app) as conn:
            run = db.get_evaluation_run(conn, run_id)
            if run is None:
                raise HTTPException(status_code=404, detail="Run not found")
        return _build_run_detail(run)

    @app.get("/api/evaluate/runs/{run_id}/targets/{target_id}", dependencies=[admin_required])
    def evaluate_run_target(run_id: str, target_id: str) -> dict[str, Any]:
        with _connect(app) as conn:
            run = db.get_evaluation_run(conn, run_id)
            if run is None:
                raise HTTPException(status_code=404, detail="Run not found")
        output_dir = _resolved_run_output_dir(run)
        report_path = output_dir / "targets" / target_id / "detailed_report.json"
        if not report_path.is_file():
            raise HTTPException(status_code=404, detail="Target report not found")
        return {
            "target_id": target_id,
            "report": _load_json_file(report_path),
        }

    @app.get("/api/evaluate/runs/{run_id}/export/core-results", dependencies=[admin_required])
    def evaluate_export_core_results(run_id: str) -> FileResponse:
        with _connect(app) as conn:
            run = db.get_evaluation_run(conn, run_id)
            if run is None:
                raise HTTPException(status_code=404, detail="Run not found")
        return _file_response(_resolved_run_output_dir(run) / "core_results.json", _storage_root(app))

    @app.get("/api/evaluate/runs/{run_id}/export/paper-report", dependencies=[admin_required])
    def evaluate_export_paper_report(run_id: str) -> FileResponse:
        with _connect(app) as conn:
            run = db.get_evaluation_run(conn, run_id)
            if run is None:
                raise HTTPException(status_code=404, detail="Run not found")
        return _file_response(_resolved_run_output_dir(run) / "paper_report.md", _storage_root(app))

    @app.get("/api/evaluate/runs/{run_id}/export/analysis", dependencies=[admin_required])
    def evaluate_export_analysis(run_id: str, format: str = "json") -> Response:
        with _connect(app) as conn:
            run = db.get_evaluation_run(conn, run_id)
            if run is None:
                raise HTTPException(status_code=404, detail="Run not found")
        detail = _build_run_detail(run)
        rows = list((detail.get("core_results") or {}).get("results_by_target_mode", {}).values())
        if format == "csv":
            return PlainTextResponse(
                _evaluation_analysis_csv(rows),
                media_type="text/csv",
                headers={"Content-Disposition": f"attachment; filename={run_id}-evaluation-analysis.csv"},
            )
        if format != "json":
            raise HTTPException(status_code=400, detail="format must be csv or json")
        return Response(
            content=json.dumps(rows, ensure_ascii=False, indent=2, sort_keys=True),
            media_type="application/json",
            headers={"Content-Disposition": f"attachment; filename={run_id}-evaluation-analysis.json"},
        )

    @app.post("/api/evaluate/runs", dependencies=[admin_required])
    def evaluate_create(payload: EvaluateRunPayload, background_tasks: BackgroundTasks) -> dict[str, Any]:
        requested_record_ids = [record_id for record_id in payload.record_ids if record_id]
        with _connect(app) as conn:
            if payload.screenshot_ids:
                record_ids = db.list_record_ids_for_screenshots(conn, payload.screenshot_ids)
                if not record_ids:
                    raise HTTPException(status_code=400, detail="Selected screenshots have no gesture records")
                requested_record_ids = record_ids
            config = _normalize_evaluation_request(payload, requested_record_ids)
            run_id = f"eval_{uuid.uuid4().hex[:12]}"
            run_id = db.create_evaluation_run(
                conn,
                run_id=run_id,
                config=config,
                output_dir=_run_output_dir(app, "web_eval") / run_id,
            )
        background_tasks.add_task(_run_evaluation_task, app.state.db_path, run_id, config)
        return {"run_id": run_id, "status": "queued"}

    return app


def _connect(app: FastAPI):
    class _Conn:
        def __enter__(self_inner):
            self_inner.conn = db.connect(app.state.db_path)
            db.init_db(self_inner.conn)
            return self_inner.conn

        def __exit__(self_inner, exc_type, exc, tb):
            self_inner.conn.close()

    return _Conn()


def _spa_response(frontend_dist: Path) -> HTMLResponse:
    index = frontend_dist / "index.html"
    if index.is_file():
        return HTMLResponse(index.read_text(encoding="utf-8"))
    return HTMLResponse(
        """
        <!doctype html>
        <html lang="zh-CN">
          <head><meta charset="utf-8"><title>Gesture Atlas</title></head>
          <body style="font-family: sans-serif; padding: 24px;">
            <h1>Gesture Atlas</h1>
            <p>Frontend bundle is not built yet. Run <code>npm install</code> and <code>npm run build</code> in <code>frontend/</code>.</p>
          </body>
        </html>
        """
    )


def _admin_password_configured(app: FastAPI) -> bool:
    return bool(str(getattr(app.state, "admin_password", "") or "").strip())


def _load_app_env(env_file: Path) -> None:
    for key, value in read_env_file(env_file).items():
        os.environ.setdefault(key, value)


def _env_flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _is_admin_cookie_valid(app: FastAPI, token: str | None) -> bool:
    expected = str(getattr(app.state, "admin_session_token", "") or "")
    return bool(token and expected and hmac.compare_digest(token, expected))


def _admin_login_page() -> HTMLResponse:
    return HTMLResponse(
        """
        <!doctype html>
        <html lang="zh-CN">
          <head><meta charset="utf-8"><title>Gesture Atlas Admin</title></head>
          <body style="font-family: sans-serif; max-width: 420px; margin: 12vh auto; padding: 24px;">
            <h1>Gesture Atlas Admin</h1>
            <form id="login-form">
              <label for="password">管理员密码</label>
              <input id="password" name="password" type="password" autofocus required style="display:block;width:100%;box-sizing:border-box;margin:8px 0 16px;padding:10px;">
              <button type="submit">登录</button>
              <p id="error" style="color:#b00020;"></p>
            </form>
            <script>
              document.getElementById("login-form").addEventListener("submit", async (event) => {
                event.preventDefault();
                const password = document.getElementById("password").value;
                const response = await fetch("/api/admin/login", {
                  method: "POST",
                  headers: {"Content-Type": "application/json"},
                  body: JSON.stringify({password})
                });
                if (response.ok) {
                  window.location.href = "/admin";
                } else {
                  document.getElementById("error").textContent = "登录失败";
                }
              });
            </script>
          </body>
        </html>
        """
    )


def _mediapipe_config(asset_mode: str) -> dict[str, str]:
    if asset_mode == "local":
        return {
            "module_url": "/assets/mediapipe/tasks-vision.esm.js",
            "wasmRoot": "/assets/mediapipe/wasm",
            "modelPath": "/assets/mediapipe/hand_landmarker.task",
        }
    return {
        "module_url": "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@latest",
        "wasmRoot": "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@latest/wasm",
        "modelPath": "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task",
    }


def _storage_root(app: FastAPI) -> Path:
    return app.state.db_path.parent.resolve()


def _file_response(path: Path, root: Path, *, allow_outside_root: bool = False) -> FileResponse:
    resolved = path.expanduser().resolve()
    if not allow_outside_root and not _is_relative_to(resolved, root.resolve()):
        raise HTTPException(status_code=404, detail="File not found")
    if not resolved.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(resolved)


def _media_file_response(path_value: str, root: Path) -> FileResponse:
    return _file_response(_resolve_media_path(path_value, root), root)


def _resolve_media_path(path_value: str, root: Path) -> Path:
    root = root.resolve()
    original = Path(path_value.strip()).expanduser()
    candidates = [original]
    media_relative = _media_relative_path(path_value)
    if media_relative is not None:
        candidates.append(root / media_relative)
    for candidate in candidates:
        resolved = candidate.resolve()
        if _is_relative_to(resolved, root) and resolved.is_file():
            return resolved
    return original


def _media_relative_path(path_value: str) -> Path | None:
    normalized = path_value.replace("\\", "/")
    parts = [part for part in normalized.split("/") if part and part not in {".", ".."}]
    if "media" not in parts:
        return None
    media_index = parts.index("media")
    relative_parts = parts[media_index:]
    return Path(*relative_parts) if relative_parts else None


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


async def _read_upload_limited(upload: UploadFile, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(status_code=413, detail="Uploaded video is too large")
        chunks.append(chunk)
    return b"".join(chunks)


async def _read_questionnaire_response_payload(request: Request) -> QuestionnaireResponsePayload:
    try:
        raw_payload = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="questionnaire response must be valid JSON") from exc
    if isinstance(raw_payload, str):
        try:
            raw_payload = json.loads(raw_payload)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail="questionnaire response must be a JSON object") from exc
    try:
        return QuestionnaireResponsePayload.model_validate(raw_payload)
    except Exception as exc:
        raise HTTPException(status_code=422, detail="questionnaire response is invalid") from exc


def _missing_required_questionnaire_keys(template: dict[str, Any], answers: dict[str, Any]) -> list[str]:
    missing: list[str] = []
    for question in template.get("questions") or []:
        if not question.get("included") or not question.get("is_active") or not question.get("required"):
            continue
        key = str(question.get("key") or "")
        if not key or _has_questionnaire_answer(answers.get(key)):
            continue
        missing.append(key)
    return missing


def _has_questionnaire_answer(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list):
        return len(value) > 0
    return True


def _parse_json_object(value: str, field_name: str) -> dict[str, Any]:
    try:
        parsed = json.loads(value or "{}")
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"{field_name} must be valid JSON") from exc
    if not isinstance(parsed, dict):
        raise HTTPException(status_code=400, detail=f"{field_name} must be a JSON object")
    return parsed


def _parse_bbox(value: str) -> dict[str, float]:
    payload = _parse_json_object(value, "target_bbox")
    bbox: dict[str, float] = {}
    for key in ("x", "y", "width", "height"):
        try:
            number = float(payload.get(key))
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail="target_bbox must include numeric x, y, width, height") from exc
        if number < 0 or number > 1:
            raise HTTPException(status_code=400, detail="target_bbox values must be between 0 and 1")
        bbox[key] = number
    if bbox["width"] <= 0 or bbox["height"] <= 0:
        raise HTTPException(status_code=400, detail="target_bbox width and height must be positive")
    return bbox


def _parse_bbox_object(value: dict[str, Any]) -> dict[str, float]:
    return _parse_bbox(json.dumps(value))


def _parse_final_submit_records(value: str) -> list[FinalSubmitRecordPayload]:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="records_json must be valid JSON") from exc
    if not isinstance(parsed, list):
        raise HTTPException(status_code=400, detail="records_json must be a list")
    records = []
    for item in parsed:
        if not isinstance(item, dict):
            raise HTTPException(status_code=400, detail="records_json entries must be objects")
        records.append(FinalSubmitRecordPayload(**item))
    return records


def _require_collect_token(session: dict[str, Any], token: str) -> None:
    expected = str(session.get("access_token") or "")
    if not expected or not token or not hmac.compare_digest(expected, token):
        raise HTTPException(status_code=404, detail="Session not found")


def _collect_submit_response(conn: Any, session: dict[str, Any], session_id: str, record_id: str) -> dict[str, Any]:
    next_item = db.get_current_collection_item(conn, session_id)
    if next_item is None:
        if not db.questionnaire_exists(conn, str(session["user_id"])):
            return _with_next_task(conn, session, {"next": "questionnaire", "user_id": session["user_id"], "record_id": record_id})
        return _with_next_task(conn, session, {"next": "review", "session_id": session_id, "record_id": record_id})
    return {"next": "session", "session_id": session_id, "record_id": record_id}


def _collect_session_payload(conn: Any, session: dict[str, Any], item: dict[str, Any] | None) -> dict[str, Any]:
    next_task = _ensure_next_task(conn, session, item)
    session_payload = _serialize_collection_session(session)
    session_payload["allowed_representations"] = db.get_collection_config(conn).get("allowed_representations", list(db.COLLECTION_REPRESENTATIONS))
    return {
        "session": session_payload,
        "item": _serialize_collect_item(item) if item else None,
        "next_task": next_task,
        "progress": db.get_collection_progress(conn, str(session["session_id"])),
    }


def _with_next_task(conn: Any, session: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    payload["next_task"] = _ensure_next_task(conn, session, db.get_current_collection_item(conn, str(session["session_id"])))
    payload["progress"] = db.get_collection_progress(conn, str(session["session_id"]))
    if payload["next_task"].get("type") == "cross_evaluation":
        payload["next"] = "session"
        payload["session_id"] = str(session["session_id"])
        payload.pop("user_id", None)
    return payload


def _ensure_next_task(conn: Any, session: dict[str, Any], item: dict[str, Any] | None) -> dict[str, Any]:
    if item is not None:
        return {"type": "record", "item_id": str(item.get("item_id") or "")}
    pending = db.get_current_cross_evaluation_task(conn, str(session["session_id"]))
    if pending is None:
        config = db.get_collection_config(conn)
        if bool(config.get("cross_evaluation_enabled")):
            pending = db.maybe_create_cross_evaluation_task(
                conn,
                session_id=str(session["session_id"]),
                interval=int(config.get("cross_evaluation_interval") or 3),
                max_per_session=int(config.get("cross_evaluation_max_per_session") or 3),
            )
    if pending is not None:
        return {
            "type": "cross_evaluation",
            "task_id": str(pending["task_id"]),
            "source_record_id": str(pending["source_record_id"]),
            "source_screenshot_id": str(pending["source_screenshot_id"]),
        }
    return {"type": "none"}


def _cross_evaluation_next_response(conn: Any, session: dict[str, Any], response: dict[str, Any]) -> dict[str, Any]:
    session_id = str(session["session_id"])
    next_item = db.get_current_collection_item(conn, session_id)
    if next_item is not None:
        return {"next": "session", "session_id": session_id, "response": response, "next_task": {"type": "record", "item_id": str(next_item["item_id"])}, "progress": db.get_collection_progress(conn, session_id)}
    if not db.questionnaire_exists(conn, str(session["user_id"])):
        return {"next": "questionnaire", "user_id": session["user_id"], "response": response, "next_task": {"type": "none"}, "progress": db.get_collection_progress(conn, session_id)}
    return {"next": "review", "session_id": session_id, "response": response, "next_task": {"type": "none"}, "progress": db.get_collection_progress(conn, session_id)}


def _record_belongs_to_session(conn: Any, session_id: str, record_id: str) -> bool:
    row = conn.execute(
        """
        SELECT 1
        FROM gesture_records
        WHERE collection_session_id = ? AND record_id = ?
        """,
        (session_id, record_id),
    ).fetchone()
    return row is not None


def _serialize_cross_evaluation_task(task: dict[str, Any], progress: dict[str, Any]) -> dict[str, Any]:
    return {
        "task_id": task["task_id"],
        "session_id": task["session_id"],
        "source_record_id": task["source_record_id"],
        "source_screenshot_id": task["source_screenshot_id"],
        "status": task["status"],
        "task_order": task["task_order"],
        "created_at": task.get("created_at", ""),
        "completed_at": task.get("completed_at", ""),
        "progress": progress,
    }


def _save_collection_video(app: FastAPI, user_id: str, session_id: str, item_id: str, content: bytes, name_hint: str = "") -> str:
    media_dir = app.state.db_path.parent / "media" / "videos" / _safe_part(user_id) / _safe_part(session_id)
    media_dir.mkdir(parents=True, exist_ok=True)
    stem = _safe_part(name_hint or item_id)
    path = media_dir / f"{stem}_{uuid.uuid4().hex[:8]}.webm"
    path.write_bytes(content)
    return str(path)


def _save_collection_landmarks(app: FastAPI, user_id: str, session_id: str, record_id: str, payload: list[Any]) -> str:
    media_dir = app.state.db_path.parent / "media" / "landmarks" / _safe_part(user_id) / _safe_part(session_id)
    media_dir.mkdir(parents=True, exist_ok=True)
    path = media_dir / f"{_safe_part(record_id)}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    return str(path)


async def _store_final_submit_record(
    app: FastAPI,
    conn: Any,
    session: dict[str, Any],
    record: FinalSubmitRecordPayload,
    uploads: dict[str, UploadFile],
) -> str:
    representation = record.upload_representation
    if representation not in db.COLLECTION_REPRESENTATIONS:
        raise ValueError("upload_representation is not supported")
    item = db.get_collection_item(conn, str(session["session_id"]), record.item_id)
    if item is None or str(item.get("session_id")) != str(session["session_id"]):
        raise ValueError("collection item not found")
    if str(item.get("status")) not in {"deferred", "pending", "completed"}:
        raise ValueError("collection item cannot be submitted")
    existing = db.get_collection_record_by_client_record_id(
        conn,
        session_id=str(session["session_id"]),
        item_id=record.item_id,
        client_record_id=record.client_record_id,
    )
    if existing:
        if not str(item.get("record_id") or ""):
            db._mark_collection_item_completed(conn, session_id=str(session["session_id"]), item_id=record.item_id, record_id=str(existing["record_id"]))
        return str(existing["record_id"])
    metadata = dict(record.video_metadata or {})
    metadata["representation"] = representation
    bbox = _parse_bbox_object(record.target_bbox)
    if representation == "landmarks_json":
        if not record.landmarks:
            raise ValueError("landmarks are required for landmarks_json")
        video_path = _save_collection_landmarks(app, str(session["user_id"]), str(session["session_id"]), record.client_record_id, record.landmarks)
        metadata.setdefault("file_size", Path(video_path).stat().st_size)
    else:
        upload = uploads.get(record.client_record_id)
        if upload is None:
            raise ValueError(f"video file missing for {record.client_record_id}")
        if upload.content_type not in ALLOWED_COLLECTION_VIDEO_TYPES:
            raise ValueError("video_file must be video/webm")
        content = await _read_upload_limited(upload, MAX_COLLECTION_VIDEO_BYTES)
        metadata.setdefault("file_size", len(content))
        video_path = _save_collection_video(app, str(session["user_id"]), str(session["session_id"]), record.item_id, content, record.client_record_id)
    record_id = db.create_gesture_record(
        conn,
        user_id=str(session["user_id"]),
        screenshot_id=record.screenshot_id,
        video_path=video_path,
        self_gesture_description=record.self_gesture_description,
        self_intent_description=record.self_intent_description,
        target_bbox=bbox,
        video_metadata=metadata,
        hand_detected=record.hand_detected,
        collection_session_id=str(session["session_id"]),
        collection_item_id=record.item_id,
        client_record_id=record.client_record_id,
        notes=f"collection_session={session['session_id']}; item_id={record.item_id}; representation={representation}",
    )
    db._mark_collection_item_completed(conn, session_id=str(session["session_id"]), item_id=record.item_id, record_id=record_id)
    return record_id


def _save_screenshot_upload(app: FastAPI, upload: UploadFile) -> str:
    if upload.content_type not in ALLOWED_SCREENSHOT_UPLOAD_TYPES:
        raise HTTPException(status_code=400, detail="screenshot_file must be PNG, JPEG, or WebP")
    suffix = Path(upload.filename or "upload.bin").suffix or ".bin"
    media_dir = app.state.db_path.parent / "media" / "screenshots" / "manual"
    media_dir.mkdir(parents=True, exist_ok=True)
    path = media_dir / f"upload_{threading.get_ident()}_{uuid.uuid4().hex[:8]}{suffix}"
    with path.open("wb") as handle:
        shutil.copyfileobj(upload.file, handle)
    return str(path)


def _workflow_core_intent_for_screenshot(screenshot_path: str) -> str:
    if not screenshot_path.strip():
        return ""
    manifest_path = Path(screenshot_path).with_suffix(".json")
    if not manifest_path.is_file():
        return ""
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return ""
    if payload.get("workflow_version") != "screenshot-workflow-v1":
        return ""
    core_intent = payload.get("core_intent")
    return core_intent.strip() if isinstance(core_intent, str) else ""


def _safe_part(value: str) -> str:
    return "".join(char if char.isalnum() or char in {"_", "-"} else "_" for char in value)


def _session_preview(conn: Any, session_id: str) -> dict[str, Any]:
    session = db.get_collection_session(conn, session_id)
    rows = conn.execute(
        """
        SELECT r.*, i.item_id, i.item_order
        FROM collection_session_items i
        JOIN gesture_records r ON r.record_id = i.record_id
        WHERE i.session_id = ? AND i.record_id IS NOT NULL AND r.is_active = 1
        ORDER BY i.item_order ASC
        """,
        (session_id,),
    ).fetchall()
    records = [_serialize_record(row) for row in rows]
    session_payload = _serialize_collection_session(session)
    session_payload["allowed_representations"] = db.get_collection_config(conn).get("allowed_representations", list(db.COLLECTION_REPRESENTATIONS))
    return {
        "session": session_payload,
        "records": records,
        "cross_evaluations": db.list_cross_evaluations_for_session(conn, session_id),
        "questionnaire": db.get_questionnaire(conn, str(session["user_id"])) if session else None,
    }


def _run_output_dir(app: FastAPI, name: str) -> Path:
    path = app.state.db_path.parent / "runs" / name
    path.mkdir(parents=True, exist_ok=True)
    return path


def _normalize_evaluation_request(payload: EvaluateRunPayload, record_ids: list[str]) -> dict[str, Any]:
    targets: list[dict[str, str]] = []
    seen_targets: set[tuple[str, str]] = set()

    for item in payload.targets:
        provider = item.provider.strip() or payload.provider.strip() or "mock"
        model = item.model.strip()
        if not model:
            continue
        key = (provider, model)
        if key in seen_targets:
            continue
        seen_targets.add(key)
        targets.append({"target_id": _target_id(provider, model), "provider": provider, "model": model})

    if not targets and payload.target_models:
        provider = payload.provider.strip() or "mock"
        for model in payload.target_models:
            stripped = model.strip()
            if not stripped:
                continue
            key = (provider, stripped)
            if key in seen_targets:
                continue
            seen_targets.add(key)
            targets.append({"target_id": _target_id(provider, stripped), "provider": provider, "model": stripped})

    if not targets:
        provider = payload.provider.strip() or "mock"
        model = (payload.target_model or "").strip() or "mock-vlm"
        targets.append({"target_id": _target_id(provider, model), "provider": provider, "model": model})

    openrouter_only = requests_openrouter_only(mode=payload.mode, modes=payload.modes or None)
    if openrouter_only:
        targets = [
            {"target_id": _target_id(item["provider"], item["model"]), "provider": item["provider"], "model": item["model"]}
            for item in DEFAULT_EVALUATION_TARGETS
        ]
        targets = _route_targets_through_openrouter(targets)
    modes = normalize_modes(mode=payload.mode, modes=payload.modes or None)
    judge_provider = payload.judge_provider
    judge_model = payload.judge_model
    config: dict[str, Any] = {
        "targets": targets,
        "target_models": [item["model"] for item in targets],
        "modes": modes,
        "judge": {
            "provider": judge_provider,
            "model": judge_model,
        },
        "judge_provider": judge_provider,
        "judge_model": judge_model,
        "mode_preset": "openrouter_only" if openrouter_only else "",
        "original_judge_provider": "",
        "original_judge_model": "",
        "screenshot_ids": [item for item in payload.screenshot_ids if item],
        "record_ids": record_ids,
        "data_scope": {
            "screenshot_count": len([item for item in payload.screenshot_ids if item]),
            "record_count": len(record_ids),
        },
        "ollama_base_url": payload.ollama_base_url,
        "api_base_url": payload.api_base_url,
        "deepseek_base_url": payload.deepseek_base_url or DEFAULT_DEEPSEEK_BASE_URL,
        "request_timeout": float(payload.request_timeout),
        "max_retries": int(payload.max_retries),
    }
    if len(targets) == 1:
        config["provider"] = targets[0]["provider"]
        config["target_model"] = targets[0]["model"]
    if len(modes) == 1:
        config["mode"] = modes[0]
    return config


def _route_targets_through_openrouter(targets: list[dict[str, str]]) -> list[dict[str, str]]:
    routed: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for target in targets:
        original_provider = str(target.get("provider") or "").strip()
        original_model = str(target.get("model") or "").strip()
        model = openrouter_model_for(original_provider, original_model)
        if not model:
            continue
        key = ("openrouter", model)
        if key in seen:
            continue
        seen.add(key)
        routed_target = {
            "target_id": _target_id("openrouter", model),
            "provider": "openrouter",
            "model": model,
            "original_provider": original_provider,
        }
        if original_model != model:
            routed_target["original_model"] = original_model
        routed.append(routed_target)
    return routed


def _run_evaluation_task(db_path: Path, run_id: str, payload: dict[str, Any]) -> None:
    conn = db.connect(db_path)
    db.init_db(conn)
    started_epoch = time.time()
    started_at = _iso_now(started_epoch)
    try:
        db.update_evaluation_run(conn, run_id=run_id, status="running", summary={"started_at": started_at})
        output_dir = db_path.parent / "runs" / "web_eval" / run_id
        output_dir.mkdir(parents=True, exist_ok=True)
        dataset_path = output_dir / "dataset.jsonl"
        record_ids = payload.get("record_ids")
        exported_count = db.export_jsonl(conn, dataset_path, record_ids=record_ids if isinstance(record_ids, list) else None)
        if exported_count == 0:
            raise RuntimeError("No records available for evaluation")

        samples = load_dataset(dataset_path)
        details_by_record = db.evaluation_sample_details(conn)
        sample_details = {sample.sample_id: details_by_record.get(sample.sample_id, {}) for sample in samples}
        user_ids = [
            str(sample.metadata.get("user_id"))
            for sample in samples
            if sample.metadata.get("user_id")
        ]
        questionnaires = db.snapshot_questionnaires(conn, user_ids, output_dir / "questionnaires")

        targets = payload.get("targets") or []
        modes = payload.get("modes") or normalize_modes(mode=str(payload.get("mode", "both")))
        judge_provider = str(payload.get("judge_provider") or (payload.get("judge") or {}).get("provider") or DEFAULT_EVALUATION_JUDGE["provider"])
        judge_model = str(payload.get("judge_model") or (payload.get("judge") or {}).get("model") or DEFAULT_EVALUATION_JUDGE["model"])
        target_summaries: list[dict[str, Any]] = []
        results_by_target_mode: dict[str, dict[str, Any]] = {}
        total_results = 0
        total_call_count = 0
        total_skipped_results = 0
        history_index = _build_completed_evaluation_index(conn, exclude_run_id=run_id)
        db.update_evaluation_run(
            conn,
            run_id=run_id,
            status="running",
            summary=_evaluation_progress_summary(
                run_id=run_id,
                status="running",
                started_at=started_at,
                sample_count=len(samples),
                modes=list(modes),
                targets=targets,
                target_summaries=[],
                current_target=None,
                total_results=0,
                total_call_count=0,
                total_skipped_results=0,
            ),
        )

        for target in targets:
            provider = str(target.get("provider") or "mock")
            model = str(target.get("model") or "mock-vlm")
            target_id = str(target.get("target_id") or _target_id(provider, model))
            target_output_dir = output_dir / "targets" / target_id
            current_target = {"target_id": target_id, "provider": provider, "model": model, "status": "running"}
            db.update_evaluation_run(
                conn,
                run_id=run_id,
                status="running",
                summary=_evaluation_progress_summary(
                    run_id=run_id,
                    status="running",
                    started_at=started_at,
                    sample_count=len(samples),
                    modes=list(modes),
                    targets=targets,
                    target_summaries=target_summaries,
                    current_target=current_target,
                    total_results=total_results,
                    total_call_count=total_call_count,
                    total_skipped_results=total_skipped_results,
                ),
            )
            pending_samples, skipped_entries = _split_cached_evaluation_samples(
                samples=samples,
                provider=provider,
                model=model,
                modes=list(modes),
                history_index=history_index,
            )
            skipped_result_count = len(skipped_entries)
            config = RunConfig(
                provider=provider,
                target_model=model,
                judge_provider=judge_provider,
                judge_model=judge_model,
                api_base_url=str(payload.get("api_base_url", "https://api.openai.com/v1")),
                ollama_base_url=str(payload.get("ollama_base_url", DEFAULT_OLLAMA_BASE_URL)),
                deepseek_base_url=str(payload.get("deepseek_base_url", DEFAULT_DEEPSEEK_BASE_URL)),
                request_timeout=float(payload.get("request_timeout", 120)),
                max_retries=int(payload.get("max_retries", 2)),
            )
            target_config = {
                "target_id": target_id,
                "provider": provider,
                "target_model": model,
                "judge_provider": judge_provider,
                "judge_model": judge_model,
                "modes": list(modes),
                "skipped_results": skipped_result_count,
            }
            try:
                if pending_samples:
                    summary = run_evaluation(
                        samples=pending_samples,
                        model_client=build_model_client(config),
                        judge=build_judge(config),
                        modes=list(modes),
                        output_dir=target_output_dir,
                        run_id=run_id,
                        config=target_config,
                        sample_details=sample_details,
                        questionnaires=questionnaires,
                    )
                    if skipped_entries:
                        summary = _merge_skipped_entries_into_target_report(
                            target_output_dir=target_output_dir,
                            run_id=run_id,
                            target_config=target_config,
                            skipped_entries=skipped_entries,
                            all_samples=samples,
                            modes=list(modes),
                            sample_details=sample_details,
                            questionnaires=questionnaires,
                        )
                else:
                    summary = _write_skipped_only_target_report(
                        target_output_dir=target_output_dir,
                        run_id=run_id,
                        target_config=target_config,
                        skipped_entries=skipped_entries,
                        all_samples=samples,
                        modes=list(modes),
                        sample_details=sample_details,
                        questionnaires=questionnaires,
                    )
            except Exception as target_exc:  # noqa: BLE001 - keep batch aggregates available when one target fails.
                summary = _write_failed_target_report(
                    target_output_dir=target_output_dir,
                    run_id=run_id,
                    target_config=target_config,
                    all_samples=samples,
                    modes=list(modes),
                    sample_details=sample_details,
                    questionnaires=questionnaires,
                    error=f"{type(target_exc).__name__}: {target_exc}",
                )
                if skipped_entries:
                    summary["skipped_results"] = len(skipped_entries)
            target_summary = {
                "target_id": target_id,
                "provider": provider,
                "model": model,
                "started_at": summary.get("started_at"),
                "ended_at": summary.get("ended_at"),
                "total_latency_ms": summary.get("total_latency_ms"),
                "skipped_results": skipped_result_count,
                "status": "failed" if summary.get("target_status") == "failed" else "completed",
                "error": summary.get("target_error", ""),
                "summary": summary,
            }
            target_summaries.append(target_summary)
            total_results += int(summary.get("total_results", 0) or 0)
            total_call_count += int(summary.get("call_count", 0) or 0)
            total_skipped_results += int(summary.get("skipped_results", skipped_result_count) or 0)
            for mode_name, mode_summary in (summary.get("by_mode") or {}).items():
                results_by_target_mode[f"{target_id}:{mode_name}"] = {
                    "target_id": target_id,
                    "target_status": target_summary["status"],
                    "target_error": target_summary["error"],
                    "provider": provider,
                    "model": model,
                    "mode": mode_name,
                    "judge_provider": judge_provider,
                    "judge_model": judge_model,
                    "sample_count": int(mode_summary.get("total", 0) or 0),
                    "correct": int(mode_summary.get("correct", 0) or 0),
                    "partial": int(mode_summary.get("partial", 0) or 0),
                    "wrong": int(mode_summary.get("wrong", 0) or 0),
                    "accuracy": mode_summary.get("accuracy"),
                    "partial_rate": mode_summary.get("partial_rate"),
                    "failed_target_calls": int(mode_summary.get("failed_target_calls", 0) or 0),
                    "skipped_results": int(mode_summary.get("skipped_results", 0) or 0),
                    "started_at": summary.get("started_at"),
                    "ended_at": summary.get("ended_at"),
                    "total_latency_ms": summary.get("total_latency_ms"),
                    "latency_ms": {
                        "average_result_latency_ms": summary.get("average_result_latency_ms"),
                        **(summary.get("latency_ms") or {}),
                    },
                }
            db.update_evaluation_run(
                conn,
                run_id=run_id,
                status="running",
                summary=_evaluation_progress_summary(
                    run_id=run_id,
                    status="running",
                    started_at=started_at,
                    sample_count=len(samples),
                    modes=list(modes),
                    targets=targets,
                    target_summaries=target_summaries,
                    current_target=None,
                    total_results=total_results,
                    total_call_count=total_call_count,
                    total_skipped_results=total_skipped_results,
                ),
            )

        ended_epoch = time.time()
        ended_at = _iso_now(ended_epoch)
        total_latency_ms = round((ended_epoch - started_epoch) * 1000, 3)
        core_results = {
            "run_id": run_id,
            "started_at": started_at,
            "ended_at": ended_at,
            "total_latency_ms": total_latency_ms,
            "judge": {"provider": judge_provider, "model": judge_model},
            "modes": list(modes),
            "data_scope": payload.get("data_scope", {}),
            "sample_count": len(samples),
            "target_count": len(target_summaries),
            "call_count": total_call_count,
            "skipped_results": total_skipped_results,
            "results_by_target_mode": results_by_target_mode,
            "targets": target_summaries,
        }
        (output_dir / "core_results.json").write_text(json.dumps(core_results, ensure_ascii=False, indent=2), encoding="utf-8")
        _write_batch_paper_report(core_results, output_dir / "paper_report.md")
        summary = {
            "total_results": total_results,
            "sample_count": len(samples),
            "target_count": len(target_summaries),
            "failed_target_count": len([item for item in target_summaries if item.get("status") == "failed"]),
            "mode_count": len(modes),
            "call_count": total_call_count,
            "skipped_results": total_skipped_results,
            "started_at": started_at,
            "ended_at": ended_at,
            "total_latency_ms": total_latency_ms,
            "progress": _evaluation_progress_summary(
                run_id=run_id,
                status="completed",
                started_at=started_at,
                sample_count=len(samples),
                modes=list(modes),
                targets=targets,
                target_summaries=target_summaries,
                current_target=None,
                total_results=total_results,
                total_call_count=total_call_count,
                total_skipped_results=total_skipped_results,
                ended_at=ended_at,
                total_latency_ms=total_latency_ms,
            ),
        }
        db.update_evaluation_run(conn, run_id=run_id, status="completed", summary=summary)
    except Exception as exc:  # noqa: BLE001
        ended_epoch = time.time()
        ended_at = _iso_now(ended_epoch)
        db.update_evaluation_run(
            conn,
            run_id=run_id,
            status="failed",
            summary={
                "started_at": started_at,
                "ended_at": ended_at,
                "total_latency_ms": round((ended_epoch - started_epoch) * 1000, 3),
                "progress": _evaluation_progress_summary(
                    run_id=run_id,
                    status="failed",
                    started_at=started_at,
                    sample_count=0,
                    modes=list(payload.get("modes") or normalize_modes(mode=str(payload.get("mode", "both")))),
                    targets=payload.get("targets") or [],
                    target_summaries=[],
                    current_target=None,
                    total_results=0,
                    total_call_count=0,
                    total_skipped_results=0,
                    ended_at=ended_at,
                    total_latency_ms=round((ended_epoch - started_epoch) * 1000, 3),
                    error=f"{type(exc).__name__}: {exc}",
                ),
            },
            error=f"{type(exc).__name__}: {exc}",
        )
    finally:
        conn.close()


def _target_id(provider: str, model: str) -> str:
    return f"{_safe_part(provider)}__{_safe_part(model)}"


def _evaluation_progress_summary(
    *,
    run_id: str,
    status: str,
    started_at: str,
    sample_count: int,
    modes: list[str],
    targets: list[dict[str, Any]],
    target_summaries: list[dict[str, Any]],
    current_target: dict[str, Any] | None,
    total_results: int,
    total_call_count: int,
    total_skipped_results: int,
    ended_at: str | None = None,
    total_latency_ms: float | None = None,
    error: str = "",
) -> dict[str, Any]:
    target_count = len(targets)
    completed_targets = len(target_summaries)
    failed_targets = len([item for item in target_summaries if item.get("status") == "failed"])
    target_progress = [
        {
            "target_id": str(item.get("target_id") or _target_id(str(item.get("provider") or ""), str(item.get("model") or ""))),
            "provider": str(item.get("provider") or ""),
            "model": str(item.get("model") or ""),
            "status": str(item.get("status") or "completed"),
            "error": str(item.get("error") or ""),
            "skipped_results": int(item.get("skipped_results", 0) or 0),
            "total_results": int((item.get("summary") or {}).get("total_results", 0) or 0),
            "call_count": int((item.get("summary") or {}).get("call_count", 0) or 0),
        }
        for item in target_summaries
    ]
    if current_target:
        target_progress.append(
            {
                "target_id": str(current_target.get("target_id") or ""),
                "provider": str(current_target.get("provider") or ""),
                "model": str(current_target.get("model") or ""),
                "status": "running",
                "error": "",
                "skipped_results": 0,
                "total_results": 0,
                "call_count": 0,
            }
        )
    return {
        "run_id": run_id,
        "status": status,
        "started_at": started_at,
        "ended_at": ended_at or "",
        "total_latency_ms": total_latency_ms,
        "sample_count": sample_count,
        "mode_count": len(modes),
        "modes": list(modes),
        "target_count": target_count,
        "completed_targets": completed_targets,
        "failed_targets": failed_targets,
        "current_target": current_target or {},
        "targets": target_progress,
        "total_results": total_results,
        "call_count": total_call_count,
        "skipped_results": total_skipped_results,
        "error": error,
    }


def _build_evaluation_progress(run: dict[str, Any]) -> dict[str, Any]:
    summary = run.get("summary") or {}
    progress = summary.get("progress") if isinstance(summary.get("progress"), dict) else None
    if progress:
        payload = dict(progress)
        payload["status"] = run.get("status") or payload.get("status") or ""
        return payload
    config = run.get("config") or {}
    targets = config.get("targets") if isinstance(config.get("targets"), list) else []
    modes = config.get("modes") if isinstance(config.get("modes"), list) else normalize_modes(mode=str(config.get("mode", "both")))
    return {
        "run_id": run.get("run_id", ""),
        "status": run.get("status", ""),
        "started_at": summary.get("started_at") or run.get("started_at") or "",
        "ended_at": summary.get("ended_at") or run.get("completed_at") or "",
        "total_latency_ms": summary.get("total_latency_ms"),
        "sample_count": int(summary.get("sample_count", 0) or 0),
        "mode_count": len(modes),
        "modes": list(modes),
        "target_count": int(summary.get("target_count", len(targets)) or 0),
        "completed_targets": int(summary.get("target_count", 0) or 0) if run.get("status") == "completed" else 0,
        "failed_targets": int(summary.get("failed_target_count", 0) or 0),
        "current_target": {},
        "targets": [],
        "total_results": int(summary.get("total_results", 0) or 0),
        "call_count": int(summary.get("call_count", 0) or 0),
        "skipped_results": int(summary.get("skipped_results", 0) or 0),
        "error": run.get("error", ""),
    }


def _build_completed_evaluation_index(conn: Any, *, exclude_run_id: str = "") -> dict[tuple[str, str, str, str, str], dict[str, Any]]:
    index: dict[tuple[str, str, str, str, str], dict[str, Any]] = {}
    for run in db.list_evaluation_runs(conn):
        if run.get("status") != "completed" or run.get("run_id") == exclude_run_id:
            continue
        run_output_dir = _resolved_run_output_dir(run)
        for target in (run.get("config") or {}).get("targets", []):
            provider = str(target.get("provider") or "")
            model = str(target.get("model") or "")
            target_id = str(target.get("target_id") or _target_id(provider, model))
            report_path = run_output_dir / "targets" / target_id / "detailed_report.json"
            if not report_path.is_file():
                continue
            try:
                report = _load_json_file(report_path)
            except (OSError, json.JSONDecodeError):
                continue
            for sample in report.get("samples", []):
                metadata = sample.get("metadata") if isinstance(sample, dict) else {}
                if not isinstance(metadata, dict):
                    continue
                screenshot_id = str(metadata.get("screenshot_id") or (sample.get("screenshot") or {}).get("screenshot_id") or "")
                record_id = str(metadata.get("record_id") or sample.get("sample_id") or "")
                video_identity = str(sample.get("video_path") or "")
                if not screenshot_id or (not record_id and not video_identity):
                    continue
                results = sample.get("results") if isinstance(sample.get("results"), dict) else {}
                for mode, result in results.items():
                    if not isinstance(result, dict):
                        continue
                    if result.get("skipped"):
                        continue
                    if not result.get("prediction") and not result.get("judge"):
                        continue
                    entry = {
                        "run_id": run.get("run_id"),
                        "target_id": target_id,
                        "provider": provider,
                        "model": model,
                        "mode": str(mode),
                        "sample": sample,
                        "result": result,
                    }
                    for key in _evaluation_cache_keys(
                        provider=provider,
                        model=model,
                        mode=str(mode),
                        screenshot_id=screenshot_id,
                        record_id=record_id,
                        video_path=video_identity,
                    ):
                        index.setdefault(key, entry)
    return index


def _split_cached_evaluation_samples(
    *,
    samples: list[Any],
    provider: str,
    model: str,
    modes: list[str],
    history_index: dict[tuple[str, str, str, str, str], dict[str, Any]],
) -> tuple[list[Any], list[dict[str, Any]]]:
    pending = []
    skipped: list[dict[str, Any]] = []
    for sample in samples:
        sample_skipped = []
        for mode in modes:
            cached = _cached_evaluation_entry(
                provider=provider,
                model=model,
                mode=mode,
                sample=sample,
                history_index=history_index,
            )
            if cached is not None:
                sample_skipped.append(cached)
        if len(sample_skipped) == len(modes):
            skipped.extend(sample_skipped)
        else:
            pending.append(sample)
    return pending, skipped


def _cached_evaluation_entry(
    *,
    provider: str,
    model: str,
    mode: str,
    sample: Any,
    history_index: dict[tuple[str, str, str, str, str], dict[str, Any]],
) -> dict[str, Any] | None:
    for key in _evaluation_cache_keys(
        provider=provider,
        model=model,
        mode=mode,
        screenshot_id=str(sample.metadata.get("screenshot_id") or ""),
        record_id=str(sample.metadata.get("record_id") or sample.sample_id),
        video_path=str(sample.video_path),
    ):
        cached = history_index.get(key)
        if cached is not None:
            return cached
    return None


def _evaluation_cache_keys(
    *,
    provider: str,
    model: str,
    mode: str,
    screenshot_id: str,
    record_id: str,
    video_path: str,
) -> list[tuple[str, str, str, str, str]]:
    identities = []
    if record_id:
        identities.append(f"record:{record_id}")
    if video_path:
        identities.append(f"video:{str(Path(video_path).expanduser().resolve())}")
    return [(provider, model, mode, screenshot_id, identity) for identity in identities]


def _merge_skipped_entries_into_target_report(
    *,
    target_output_dir: Path,
    run_id: str,
    target_config: dict[str, Any],
    skipped_entries: list[dict[str, Any]],
    all_samples: list[Any],
    modes: list[str],
    sample_details: dict[str, dict[str, Any]],
    questionnaires: dict[str, dict[str, Any] | None],
) -> dict[str, Any]:
    report_path = target_output_dir / "detailed_report.json"
    report = _load_json_file(report_path)
    report = _append_skipped_entries_to_report(report, skipped_entries)
    summary = _summary_from_report(report)
    report["run_id"] = run_id
    report["config"] = target_config
    report["sample_count"] = len(all_samples)
    report["modes"] = modes
    report["summary"] = summary
    _ensure_report_has_all_samples(
        report=report,
        samples=all_samples,
        sample_details=sample_details,
        questionnaires=questionnaires,
    )
    _write_target_report_files(target_output_dir, report, summary, skipped_entries)
    return summary


def _write_skipped_only_target_report(
    *,
    target_output_dir: Path,
    run_id: str,
    target_config: dict[str, Any],
    skipped_entries: list[dict[str, Any]],
    all_samples: list[Any],
    modes: list[str],
    sample_details: dict[str, dict[str, Any]],
    questionnaires: dict[str, dict[str, Any] | None],
) -> dict[str, Any]:
    started_epoch = time.time()
    started_at = _iso_now(started_epoch)
    ended_at = _iso_now(time.time())
    total_latency_ms = 0.0
    summary = summarize_results([], [], started_at, ended_at, total_latency_ms)
    summary["skipped_results"] = len(skipped_entries)
    summary["total_results"] = len(skipped_entries)
    for mode in modes:
        mode_skips = [entry for entry in skipped_entries if entry.get("mode") == mode]
        total = len(mode_skips)
        summary.setdefault("by_mode", {})[mode] = {
            "total": total,
            "correct": 0,
            "partial": 0,
            "wrong": 0,
            "failed_target_calls": 0,
            "skipped_results": total,
            "accuracy": None,
            "partial_rate": None,
        }
    report = build_detailed_report(
        run_id=run_id,
        config=target_config,
        started_at=started_at,
        ended_at=ended_at,
        total_latency_ms=total_latency_ms,
        samples=all_samples,
        modes=modes,
        results=[],
        calls=[],
        summary=summary,
        sample_details=sample_details,
        questionnaires=questionnaires,
    )
    report = _append_skipped_entries_to_report(report, skipped_entries)
    _write_target_report_files(target_output_dir, report, summary, skipped_entries)
    return summary


def _write_failed_target_report(
    *,
    target_output_dir: Path,
    run_id: str,
    target_config: dict[str, Any],
    all_samples: list[Any],
    modes: list[str],
    sample_details: dict[str, dict[str, Any]],
    questionnaires: dict[str, dict[str, Any] | None],
    error: str,
) -> dict[str, Any]:
    started_epoch = time.time()
    started_at = _iso_now(started_epoch)
    ended_epoch = time.time()
    ended_at = _iso_now(ended_epoch)
    total_latency_ms = round((ended_epoch - started_epoch) * 1000, 3)
    calls: list[TimedCallRecord] = []
    report = build_detailed_report(
        run_id=run_id,
        config={**target_config, "target_status": "failed", "target_error": error},
        started_at=started_at,
        ended_at=ended_at,
        total_latency_ms=total_latency_ms,
        samples=all_samples,
        modes=modes,
        results=[],
        calls=[],
        summary={},
        sample_details=sample_details,
        questionnaires=questionnaires,
    )
    for sample in report.get("samples", []):
        if not isinstance(sample, dict):
            continue
        for mode in modes:
            call = TimedCallRecord(
                request_id=str(uuid.uuid4()),
                role="target_setup",
                provider=str(target_config.get("provider") or ""),
                model=str(target_config.get("target_model") or ""),
                prompt_version="target_setup",
                started_at=started_at,
                ended_at=ended_at,
                latency_ms=0.0,
                retry_count=0,
                raw_response=None,
                parsed_response=None,
                error=error,
                metadata={
                    "sample_id": sample.get("sample_id"),
                    "mode": mode,
                    "video_path": sample.get("video_path"),
                    "screenshot_path": sample.get("screenshot_path"),
                },
            )
            calls.append(call)
            call_json = call.to_json()
            sample.setdefault("results", {})[mode] = {
                "sample_id": sample.get("sample_id"),
                "mode": mode,
                "prediction": None,
                "judge": {
                    "score": "wrong",
                    "reason": "Target setup failed before model evaluation.",
                    "raw_response": "",
                },
                "target_call_request_ids": [call.request_id],
                "judge_call_request_id": "",
                "target_calls": [
                    {
                        **call_json,
                        "input": {
                            "prompt": None,
                            "video_path": call.metadata.get("video_path"),
                            "screenshot_path": call.metadata.get("screenshot_path"),
                            "sample_id": call.metadata.get("sample_id"),
                            "mode": call.metadata.get("mode"),
                            "stage": None,
                        },
                        "output": {"raw_response": None, "parsed_response": None, "error": error},
                    }
                ],
                "judge_call": None,
                "error": error,
            }
    call_reports = []
    for call in calls:
        payload = call.to_json()
        call_reports.append(
            {
                **payload,
                "input": {
                    "prompt": None,
                    "video_path": call.metadata.get("video_path"),
                    "screenshot_path": call.metadata.get("screenshot_path"),
                    "sample_id": call.metadata.get("sample_id"),
                    "mode": call.metadata.get("mode"),
                    "stage": None,
                },
                "output": {"raw_response": None, "parsed_response": None, "error": error},
            }
        )
    total = len(all_samples)
    summary = {
        "total_results": total * len(modes),
        "started_at": started_at,
        "ended_at": ended_at,
        "total_latency_ms": total_latency_ms,
        "average_result_latency_ms": round(total_latency_ms / max(total * len(modes), 1), 3),
        "target_status": "failed",
        "target_error": error,
        "by_mode": {
            mode: {
                "total": total,
                "correct": 0,
                "partial": 0,
                "wrong": total,
                "failed_target_calls": total,
                "skipped_results": 0,
                "accuracy": 0.0,
                "partial_rate": 0.0,
            }
            for mode in modes
        },
        "latency_ms": {"target_avg": None, "target_p95": None, "judge_avg": None, "judge_p95": None},
        "call_count": len(calls),
        "skipped_results": 0,
    }
    report["summary"] = summary
    report["calls"] = call_reports
    report["config"] = {**target_config, "target_status": "failed", "target_error": error}
    _write_target_report_files(target_output_dir, report, summary, [])
    (target_output_dir / "error.json").write_text(
        json.dumps(
            {
                "target_id": target_config.get("target_id"),
                "provider": target_config.get("provider"),
                "model": target_config.get("target_model"),
                "error": error,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return summary


def _append_skipped_entries_to_report(report: dict[str, Any], skipped_entries: list[dict[str, Any]]) -> dict[str, Any]:
    samples_by_id = {str(item.get("sample_id")): item for item in report.get("samples", []) if isinstance(item, dict)}
    for entry in skipped_entries:
        source_sample = entry.get("sample") or {}
        sample_id = str(source_sample.get("sample_id") or (source_sample.get("metadata") or {}).get("record_id") or "")
        if not sample_id:
            continue
        target_sample = samples_by_id.get(sample_id)
        if target_sample is None:
            target_sample = json.loads(json.dumps(source_sample, ensure_ascii=False))
            target_sample["results"] = {}
            report.setdefault("samples", []).append(target_sample)
            samples_by_id[sample_id] = target_sample
        result = json.loads(json.dumps(entry.get("result") or {}, ensure_ascii=False))
        result["skipped"] = True
        result["skip_reason"] = "duplicate_completed_evaluation"
        result["source_run_id"] = entry.get("run_id")
        result["source_target_id"] = entry.get("target_id")
        result["target_calls"] = []
        result.pop("judge_call", None)
        target_sample.setdefault("results", {})[str(entry.get("mode"))] = result
    return report


def _ensure_report_has_all_samples(
    *,
    report: dict[str, Any],
    samples: list[Any],
    sample_details: dict[str, dict[str, Any]],
    questionnaires: dict[str, dict[str, Any] | None],
) -> None:
    existing = {str(item.get("sample_id")) for item in report.get("samples", []) if isinstance(item, dict)}
    for sample in samples:
        if sample.sample_id in existing:
            continue
        detail = sample_details.get(sample.sample_id, {})
        user_id = sample.metadata.get("user_id")
        report.setdefault("samples", []).append(
            {
                "sample_id": sample.sample_id,
                "video_path": str(sample.video_path),
                "screenshot_path": str(sample.screenshot_path),
                "system_os": sample.metadata.get("system_os"),
                "ui_categories": [],
                "person_categories": [],
                "screen_source": sample.screen_source,
                "screen_generator_version": sample.screen_generator_version,
                "ground_truth_gesture_description": sample.ground_truth_gesture_description,
                "ground_truth_intent": sample.ground_truth_intent,
                "metadata": sample.metadata,
                "user": detail.get("user"),
                "screenshot": detail.get("screenshot"),
                "record": detail.get("record"),
                "questionnaire": questionnaires.get(str(user_id)) if user_id else None,
                "results": {},
            }
        )


def _summary_from_report(report: dict[str, Any]) -> dict[str, Any]:
    summary = dict(report.get("summary") or {})
    by_mode = {mode: dict(item) for mode, item in (summary.get("by_mode") or {}).items()}
    skipped_by_mode: dict[str, int] = {}
    skipped_total = 0
    for sample in report.get("samples", []):
        results = sample.get("results") if isinstance(sample, dict) else {}
        if not isinstance(results, dict):
            continue
        for mode, result in results.items():
            if isinstance(result, dict) and result.get("skipped"):
                skipped_total += 1
                skipped_by_mode[str(mode)] = skipped_by_mode.get(str(mode), 0) + 1
    summary["skipped_results"] = skipped_total
    summary["total_results"] = int(summary.get("total_results", 0) or 0) + skipped_total
    for mode, count in skipped_by_mode.items():
        mode_summary = by_mode.setdefault(
            mode,
            {
                "total": 0,
                "correct": 0,
                "partial": 0,
                "wrong": 0,
                "failed_target_calls": 0,
                "accuracy": None,
                "partial_rate": None,
            },
        )
        mode_summary["total"] = int(mode_summary.get("total", 0) or 0) + count
        mode_summary["skipped_results"] = int(mode_summary.get("skipped_results", 0) or 0) + count
    for item in by_mode.values():
        item.setdefault("skipped_results", 0)
    summary["by_mode"] = by_mode
    return summary


def _write_target_report_files(
    target_output_dir: Path,
    report: dict[str, Any],
    summary: dict[str, Any],
    skipped_entries: list[dict[str, Any]],
) -> None:
    target_output_dir.mkdir(parents=True, exist_ok=True)
    (target_output_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (target_output_dir / "detailed_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_paper_report(report, target_output_dir / "paper_report.md")
    with JsonlWriter(target_output_dir / "results.jsonl") as result_writer:
        for sample in report.get("samples", []):
            for mode, result in (sample.get("results") or {}).items():
                if isinstance(result, dict):
                    result_writer.write({"sample_id": sample.get("sample_id"), "mode": mode, **result})
    with JsonlWriter(target_output_dir / "call_logs.jsonl") as call_writer:
        for call in report.get("calls", []):
            if isinstance(call, dict):
                call_writer.write(call)
    if skipped_entries:
        (target_output_dir / "skipped_results.json").write_text(json.dumps(skipped_entries, ensure_ascii=False, indent=2), encoding="utf-8")


def _iso_now(epoch_seconds: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch_seconds))


def _resolved_run_output_dir(run: dict[str, Any]) -> Path:
    output_dir = Path(str(run.get("output_dir", "")))
    legacy_output_dir = output_dir / str(run.get("run_id", ""))
    if (output_dir / "core_results.json").is_file() or (output_dir / "targets").is_dir():
        return output_dir
    if legacy_output_dir.exists():
        return legacy_output_dir
    return output_dir


def _load_json_file(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _build_run_detail(run: dict[str, Any]) -> dict[str, Any]:
    output_dir = _resolved_run_output_dir(run)
    core_results_path = output_dir / "core_results.json"
    core_results = _load_json_file(core_results_path) if core_results_path.is_file() else {}
    targets = core_results.get("targets") or [
        {
            "target_id": item.get("target_id"),
            "provider": item.get("provider"),
            "model": item.get("model"),
        }
        for item in run.get("config", {}).get("targets", [])
    ]
    return {
        "run": run,
        "core_results": core_results,
        "targets": targets,
        "artifacts": {
            "core_results_url": f"/api/evaluate/runs/{run['run_id']}/export/core-results",
            "paper_report_url": f"/api/evaluate/runs/{run['run_id']}/export/paper-report",
        },
    }


def _write_batch_paper_report(core_results: dict[str, Any], output_path: Path) -> None:
    rows = [
        "| Status | Provider | Model | Mode | Samples | Correct | Partial | Wrong | Failed Calls | Accuracy | Partial Rate |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for item in core_results.get("results_by_target_mode", {}).values():
        rows.append(
            f"| {item.get('target_status') or 'completed'} | {item.get('provider')} | {item.get('model')} | {item.get('mode')} | "
            f"{item.get('sample_count', 0)} | {item.get('correct', 0)} | {item.get('partial', 0)} | "
            f"{item.get('wrong', 0)} | {item.get('failed_target_calls', 0)} | {item.get('accuracy', 0)} | {item.get('partial_rate', 0)} |"
        )
    lines = [
        "# Gesture Intention Batch Evaluation Report",
        "",
        "## Setup",
        f"- Run ID: {core_results.get('run_id')}",
        f"- Started: {core_results.get('started_at')}",
        f"- Ended: {core_results.get('ended_at')}",
        f"- Total latency ms: {core_results.get('total_latency_ms')}",
        f"- Judge: {(core_results.get('judge') or {}).get('provider')} / {(core_results.get('judge') or {}).get('model')}",
        f"- Targets: {core_results.get('target_count', 0)}",
        f"- Samples: {core_results.get('sample_count', 0)}",
        f"- Modes: {', '.join(core_results.get('modes', []))}",
        "",
        "## Results",
        *rows,
        "",
        "## Notes",
        "Each target model has its own detailed_report.json and paper_report.md under the target subdirectory.",
        "",
    ]
    output_path.write_text("\n".join(lines), encoding="utf-8")


def _evaluation_analysis_csv(rows: list[dict[str, Any]]) -> str:
    columns = [
        "target_status",
        "target_error",
        "provider",
        "model",
        "mode",
        "sample_count",
        "correct",
        "partial",
        "wrong",
        "accuracy",
        "partial_rate",
        "failed_target_calls",
        "skipped_results",
        "started_at",
        "ended_at",
        "total_latency_ms",
    ]
    lines = [",".join(columns)]
    for row in rows:
        lines.append(",".join(_csv_cell(row.get(column, "")) for column in columns))
    return "\n".join(lines) + "\n"


def _csv_cell(value: Any) -> str:
    text = str(value)
    if any(char in text for char in {",", "\"", "\n"}):
        return '"' + text.replace('"', '""') + '"'
    return text


def _serialize_screenshot(item: dict[str, Any] | None) -> dict[str, Any]:
    if item is None:
        return {}
    payload = dict(item)
    if not str(payload.get("core_intent") or "").strip():
        payload["core_intent"] = _workflow_core_intent_for_screenshot(str(payload.get("screenshot_path") or ""))
    payload.pop("screenshot_path", None)
    return payload


def _serialize_record(item: dict[str, Any] | None) -> dict[str, Any]:
    if item is None:
        return {}
    payload = _decode_record_payload(item)
    payload.pop("video_path", None)
    payload.pop("screenshot_path", None)
    return payload


def _serialize_record_group(group: dict[str, Any]) -> dict[str, Any]:
    payload = dict(group)
    payload.pop("screenshot_path", None)
    payload["records"] = [_serialize_record(record) for record in group.get("records", [])]
    return payload


def _serialize_collect_item(item: dict[str, Any] | None) -> dict[str, Any]:
    if item is None:
        return {}
    payload = dict(item)
    payload.pop("screenshot_path", None)
    return payload


def _serialize_collection_session(item: dict[str, Any] | None) -> dict[str, Any]:
    if item is None:
        return {}
    payload = dict(item)
    payload.pop("access_token", None)
    return payload


def _decode_record_payload(item: dict[str, Any]) -> dict[str, Any]:
    payload = dict(item)
    if "target_bbox_json" in payload:
        payload["target_bbox"] = _loads_object(str(payload.pop("target_bbox_json") or "{}"))
    if "video_metadata_json" in payload:
        payload["video_metadata"] = _loads_object(str(payload.pop("video_metadata_json") or "{}"))
    if "quality_flags_json" in payload:
        payload["quality_flags"] = _loads_list(str(payload.pop("quality_flags_json") or "[]"))
    if "hand_detected" in payload:
        payload["hand_detected"] = bool(payload["hand_detected"])
    if "is_active" in payload:
        payload["is_active"] = bool(payload["is_active"])
    return payload


def _loads_object(value: str) -> dict[str, Any]:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _loads_list(value: str) -> list[str]:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return []
    return [str(item) for item in parsed] if isinstance(parsed, list) else []
