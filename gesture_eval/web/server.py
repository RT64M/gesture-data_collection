from __future__ import annotations

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlparse
from dataclasses import dataclass
import json
import mimetypes
import os
import re
import shutil
import threading
import uuid

from gesture_eval.judge import DeepSeekJudge, MockJudge, OllamaJudge, OpenAICompatibleJudge
from gesture_eval.models.ollama import OllamaMultimodalClient
from gesture_eval.models.openai_api import OpenAICompatibleMultimodalClient
from gesture_eval.models.mock import MockMultimodalClient
from gesture_eval.providers import DEFAULT_OLLAMA_BASE_URL, HOSTED_PROVIDERS, MOCK_PROVIDER, base_url_for, base_url_for_model, is_hosted_provider, list_provider_models
from gesture_eval.runner import ACTUAL_MODES, RUN_MODES, normalize_modes, run_evaluation
from gesture_eval.schema import load_dataset
from gesture_eval.collection_package import inspect_package_bytes, merge_package_bytes
from gesture_eval.web import db
from gesture_eval.web import templates


@dataclass(frozen=True)
class UploadedFile:
    filename: str
    content_type: str
    content: bytes


class GestureDatasetHandler(BaseHTTPRequestHandler):
    db_path: Path
    media_root: Path
    default_export_path: Path
    mediapipe_assets: str = "cdn"
    service_mode: str = "admin"
    collection_upload_token: str = ""
    lang: str = "zh"
    set_lang_cookie: bool = False

    def do_GET(self) -> None:  # noqa: N802 - http.server hook name.
        self._dispatch("GET")

    def do_POST(self) -> None:  # noqa: N802 - http.server hook name.
        self._dispatch("POST")

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"{self.address_string()} - {fmt % args}")

    def _dispatch(self, method: str) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)
        self.lang = self._resolve_lang(query)
        self.set_lang_cookie = "lang" in query
        try:
            if method == "GET" and path == "/media":
                if self.service_mode != "admin":
                    self._not_found()
                    return
                self._serve_media(query)
                return
            if method == "GET" and path.startswith("/collect/media/screenshot/"):
                if self.service_mode != "collect":
                    self._not_found()
                    return
                self._serve_collect_screenshot(path)
                return
            if method == "GET" and path.startswith("/assets/mediapipe/"):
                self._serve_mediapipe_asset(path)
                return
            if method == "GET" and path == "/evaluate/models":
                if self.service_mode != "admin":
                    self._not_found()
                    return
                self._send_json(self._models_response(query))
                return
            if method == "GET" and path.startswith("/evaluate/runs/") and path.endswith("/status"):
                if self.service_mode != "admin":
                    self._not_found()
                    return
                conn = db.connect(self.db_path)
                try:
                    db.init_db(conn)
                    run_id = path.split("/")[3]
                    run = _required(db.get_evaluation_run(conn, run_id), "Evaluation run not found")
                    self._send_json(_run_status_payload(run))
                    return
                finally:
                    conn.close()
            if method == "POST" and path == "/api/collection-packages":
                if self.service_mode != "admin":
                    self._not_found()
                    return
                self._handle_collection_package_api()
                return
            conn = db.connect(self.db_path)
            try:
                db.init_db(conn)
                if method == "GET":
                    body = self._handle_get(conn, path, query)
                    self._send_html(body)
                    return
                if method == "POST":
                    redirect_to = self._handle_post(conn, path)
                    self._redirect(redirect_to)
                    return
            finally:
                conn.close()
            self._not_found()
        except ValueError as exc:
            self._send_html(
                templates.page(
                    templates.tr(self.lang, "error.bad_request"),
                    f"<h1>{templates.h(templates.tr(self.lang, 'error.bad_request'))}</h1><p>{templates.h(exc)}</p>",
                    lang=self.lang,
                ),
                HTTPStatus.BAD_REQUEST,
            )
        except FileNotFoundError:
            self._not_found()
        except Exception as exc:  # noqa: BLE001 - local web UI should show actionable errors.
            self._send_html(
                templates.page(
                    templates.tr(self.lang, "error.server"),
                    f"<h1>{templates.h(templates.tr(self.lang, 'error.server'))}</h1><p>{templates.h(type(exc).__name__)}: {templates.h(exc)}</p>",
                    lang=self.lang,
                ),
                HTTPStatus.INTERNAL_SERVER_ERROR,
            )

    def _handle_get(self, conn: Any, path: str, query: dict[str, list[str]]) -> bytes:
        message = query.get("message", [""])[0]
        parts = [part for part in path.split("/") if part]
        if self.service_mode == "collect":
            return self._handle_collect_get(conn, path, query, message, parts)
        if path.startswith("/collect"):
            raise FileNotFoundError(path)
        if path == "/":
            return templates.home(db.list_user_summaries(conn), message, self.lang)
        if path == "/collect":
            return templates.collect_start_page(
                len(db.list_screenshots(conn)),
                db.list_user_summaries(conn),
                message,
                self.lang,
            )
        if path == "/collect/confirm-user":
            user_id = query.get("user_id", [""])[0]
            user = _required(db.get_user(conn, user_id), "User not found")
            summary = db.find_user_by_display_name(conn, user["display_name"]) or user
            return templates.collect_confirm_user_page(
                summary,
                query.get("sampling_mode", ["random"])[0],
                query.get("target_count", ["10"])[0],
                message,
                self.lang,
            )
        if len(parts) == 3 and parts[0] == "collect" and parts[1] == "session":
            session = _required(db.get_collection_session(conn, parts[2]), "Collection session not found")
            item = db.get_current_collection_item(conn, parts[2])
            if item is None:
                return templates.collect_finished_page(session, not db.questionnaire_exists(conn, session["user_id"]), message, self.lang)
            return templates.collect_session_page(session, item, message, self.lang, self.mediapipe_assets)
        if len(parts) == 3 and parts[0] == "collect" and parts[1] == "questionnaire":
            user = _required(db.get_user(conn, parts[2]), "User not found")
            if db.questionnaire_exists(conn, parts[2]):
                return templates.collect_start_page(
                    len(db.list_screenshots(conn)),
                    db.list_user_summaries(conn),
                    "questionnaire_saved",
                    self.lang,
                )
            return templates.questionnaire_page(user, message, self.lang)
        if path == "/screenshots":
            return templates.screenshots_page(db.list_screenshots(conn), message, self.lang)
        if len(parts) == 2 and parts[0] == "screenshots":
            screenshot = _required(db.get_screenshot(conn, parts[1]), "Screenshot not found")
            return templates.screenshot_detail(
                screenshot,
                db.list_screenshot_records(conn, parts[1]),
                db.list_user_summaries(conn),
                message,
                self.lang,
            )
        if len(parts) == 2 and parts[0] == "users":
            user = _required(db.get_user(conn, parts[1]), "User not found")
            return templates.user_detail(user, db.list_user_records_grouped(conn, parts[1]), db.list_screenshots(conn), message, self.lang)
        if path == "/records":
            filters = {
                "user_id": query.get("user_id", [""])[0],
                "screenshot_id": query.get("screenshot_id", [""])[0],
                "system_os": query.get("system_os", [""])[0],
                "q": query.get("q", [""])[0],
                "judged": query.get("judged", [""])[0],
                "success": query.get("success", [""])[0],
            }
            has_filters = any(value for value in filters.values())
            eval_status = _record_evaluation_status(db.list_evaluation_runs(conn))
            records = db.list_records(
                conn,
                user_id=filters["user_id"],
                screenshot_id=filters["screenshot_id"],
                system_os=filters["system_os"],
                query=filters["q"],
                limit=None if has_filters else 10,
            )
            records = _attach_record_evaluation_status(records, eval_status)
            records = _filter_records_by_evaluation(records, filters["judged"], filters["success"])
            return templates.records_page(
                records,
                db.list_user_summaries(conn),
                db.list_screenshots(conn),
                filters,
                message,
                self.lang,
            )
        if path == "/records/new":
            return templates.record_new_page(db.list_user_summaries(conn), db.list_screenshots(conn), message, self.lang)
        if len(parts) == 2 and parts[0] == "records":
            record = _required(db.get_record(conn, parts[1]), "Gesture data record not found")
            return templates.record_edit_page(record, db.list_user_summaries(conn), db.list_screenshots(conn), message, self.lang)
        if path == "/export":
            return templates.export_page(str(self.default_export_path), message, self.lang)
        if path == "/imports":
            import_id = query.get("import_id", [""])[0]
            inspection = None
            if import_id:
                stage_path = self._import_stage_dir() / f"{_safe_path_part(import_id)}.zip"
                if stage_path.is_file():
                    inspection = inspect_package_bytes(conn, stage_path.read_bytes())
            return templates.imports_page(import_id=import_id, inspection=inspection, message=message, lang=self.lang)
        if path == "/evaluate":
            return templates.evaluate_page(db.list_evaluation_runs(conn), db.count_gesture_records(conn), message, self.lang)
        if len(parts) == 3 and parts[0] == "evaluate" and parts[1] == "runs":
            run = _required(db.get_evaluation_run(conn, parts[2]), "Evaluation run not found")
            return templates.evaluate_run_detail(run, message, self.lang)
        if len(parts) == 4 and parts[0] == "evaluate" and parts[1] == "runs" and parts[3] == "data":
            run = _required(db.get_evaluation_run(conn, parts[2]), "Evaluation run not found")
            return templates.evaluate_run_data(run, _load_run_report(run), message, self.lang)
        raise FileNotFoundError(path)

    def _handle_collect_get(self, conn: Any, path: str, query: dict[str, list[str]], message: str, parts: list[str]) -> bytes:
        if path == "/" or path == "/collect":
            return templates.collect_start_page(
                len(db.list_collectable_screenshots(conn)),
                [],
                message,
                self.lang,
                service_mode="collect",
            )
        if path == "/collect/confirm-user":
            user_id = query.get("user_id", [""])[0]
            user = _required(db.get_user(conn, user_id), "User not found")
            summary = db.find_user_by_display_name(conn, user["display_name"]) or user
            return templates.collect_confirm_user_page(
                summary,
                query.get("sampling_mode", ["random"])[0],
                query.get("target_count", ["10"])[0],
                message,
                self.lang,
            )
        if len(parts) == 3 and parts[0] == "collect" and parts[1] == "session":
            session = _required(db.get_collection_session(conn, parts[2]), "Collection session not found")
            item = db.get_current_collection_item(conn, parts[2])
            if item is None:
                return templates.collect_finished_page(session, not db.questionnaire_exists(conn, session["user_id"]), message, self.lang)
            if not int(item.get("collection_enabled", 0)):
                raise FileNotFoundError(path)
            screenshot_url = f"/collect/media/screenshot/{quote(str(item['screenshot_id']))}"
            return templates.collect_session_page(session, item, message, self.lang, self.mediapipe_assets, screenshot_url=screenshot_url)
        if len(parts) == 3 and parts[0] == "collect" and parts[1] == "questionnaire":
            user = _required(db.get_user(conn, parts[2]), "User not found")
            if db.questionnaire_exists(conn, parts[2]):
                return templates.collect_start_page(
                    len(db.list_collectable_screenshots(conn)),
                    [],
                    "questionnaire_saved",
                    self.lang,
                    service_mode="collect",
                )
            return templates.questionnaire_page(user, message, self.lang)
        raise FileNotFoundError(path)

    def _handle_post(self, conn: Any, path: str) -> str:
        parts = [part for part in path.split("/") if part]
        if self.service_mode == "collect":
            return self._handle_collect_post(conn, path, parts)
        if path.startswith("/collect"):
            raise FileNotFoundError(path)
        if path == "/collect/start":
            form = self._read_form()
            username = _required_form(form, "username")
            sampling_mode = form.get("sampling_mode", "random")
            target_count = form.get("target_count", "10")
            existing = db.find_user_by_display_name(conn, username)
            if existing:
                return f"/collect/confirm-user?user_id={quote(existing['user_id'])}&sampling_mode={quote(sampling_mode)}&target_count={quote(target_count)}"
            user_id = db.create_user(conn, username, "created_from_collection")
            session_id = db.create_collection_session(conn, user_id=user_id, sampling_mode=sampling_mode, target_count=target_count)
            return f"/collect/session/{quote(session_id)}"
        if path == "/collect/confirm-user":
            form = self._read_form()
            user_id = _required_form(form, "user_id")
            sampling_mode = form.get("sampling_mode", "random")
            target_count = form.get("target_count", "10")
            session_id = db.create_collection_session(conn, user_id=user_id, sampling_mode=sampling_mode, target_count=target_count)
            return f"/collect/session/{quote(session_id)}"
        if len(parts) == 6 and parts[0] == "collect" and parts[1] == "session" and parts[3] == "items" and parts[5] == "submit":
            form, files = self._read_multipart_form()
            video_list = files.get("video_file", [])
            video = video_list[0] if video_list else None
            if not video:
                raise ValueError("video_file is required")
            if form.get("hand_detected") != "true":
                raise ValueError("hand_detected=true is required")
            session_id = parts[2]
            item_id = parts[4]
            session = _required(db.get_collection_session(conn, session_id), "Collection session not found")
            video_path = self._save_collection_video(session["user_id"], session_id, item_id, video.content)
            db.complete_collection_item(
                conn,
                session_id=session_id,
                item_id=item_id,
                video_path=video_path,
                self_gesture_description=_required_form(form, "self_gesture_description"),
                self_intent_description=_required_form(form, "self_intent_description"),
            )
            return f"/collect/session/{quote(session_id)}"
        if len(parts) == 3 and parts[0] == "collect" and parts[1] == "questionnaire":
            form = self._read_form()
            user_id = parts[2]
            db.save_questionnaire(
                conn,
                user_id=user_id,
                computer_use_frequency=_required_form(form, "computer_use_frequency"),
                vr_experience=_required_form(form, "vr_experience"),
                gesture_device_experience=_required_form(form, "gesture_device_experience"),
                dominant_hand=_required_form(form, "dominant_hand"),
                notes=form.get("notes", ""),
            )
            return "/collect?message=questionnaire_saved"
        if path == "/users/create":
            form = self._read_form()
            db.create_user(conn, _required_form(form, "display_name"), form.get("source_note", ""))
            return "/?message=user_created"
        if len(parts) == 3 and parts[0] == "users" and parts[2] == "update":
            form = self._read_form()
            db.update_user(conn, parts[1], _required_form(form, "display_name"), form.get("source_note", ""))
            return f"/users/{quote(parts[1])}?message=user_updated"
        if len(parts) == 3 and parts[0] == "users" and parts[2] == "delete":
            db.delete_user(conn, parts[1])
            return "/?message=user_deleted"
        if path == "/screenshots/create":
            form, files = self._read_form_with_files()
            uploads = files.get("screenshot_files") or files.get("screenshot_file") or []
            if uploads:
                for upload in uploads:
                    self._save_screenshot(conn, form, upload)
                return "/screenshots?message=screenshot_created"
            screenshot_id = self._save_screenshot(conn, form, None)
            return f"/screenshots/{quote(screenshot_id)}?message=screenshot_created"
        if len(parts) == 3 and parts[0] == "screenshots" and parts[2] == "update":
            form, files = self._read_form_with_files()
            uploads = files.get("screenshot_files") or files.get("screenshot_file") or []
            upload = uploads[0] if uploads else None
            self._save_screenshot(conn, form, upload, screenshot_id=parts[1])
            return f"/screenshots/{quote(parts[1])}?message=screenshot_updated"
        if len(parts) == 3 and parts[0] == "screenshots" and parts[2] == "toggle-collection":
            screenshot = _required(db.get_screenshot(conn, parts[1]), "Screenshot not found")
            form = self._read_form()
            enabled = form.get("collection_enabled") == "1"
            db.update_screenshot(
                conn,
                screenshot_id=parts[1],
                screenshot_path=str(screenshot.get("screenshot_path", "")),
                ui_categories=screenshot.get("ui_categories", []),
                person_categories=screenshot.get("person_categories", []),
                core_intent=str(screenshot.get("core_intent", "")),
                system_os=str(screenshot.get("system_os", "windows")),
                collection_enabled=enabled,
                screen_source=str(screenshot.get("screen_source", "real_upload")),
                screen_generator_version=screenshot.get("screen_generator_version"),
                notes=str(screenshot.get("notes", "")),
            )
            return "/screenshots?message=screenshot_updated"
        if len(parts) == 3 and parts[0] == "screenshots" and parts[2] == "delete":
            db.delete_screenshot(conn, parts[1])
            return "/screenshots?message=screenshot_deleted"
        if path == "/records/create":
            form = self._read_form()
            record_id = self._save_record(conn, form)
            return f"/records/{quote(record_id)}?message=expression_created"
        if len(parts) == 3 and parts[0] == "records" and parts[2] == "update":
            form = self._read_form()
            self._save_record(conn, form, record_id=parts[1])
            return f"/records/{quote(parts[1])}?message=expression_updated"
        if len(parts) == 3 and parts[0] == "records" and parts[2] == "delete":
            db.delete_gesture_record(conn, parts[1])
            return "/records?message=expression_deleted"
        if path == "/export":
            form = self._read_form()
            output_path = Path(_required_form(form, "output_path"))
            count = db.export_jsonl(conn, output_path)
            return f"/export?message=exported:{count}"
        if path == "/imports/preview":
            form, files = self._read_form_with_files()
            uploads = files.get("package_file", [])
            upload = uploads[0] if uploads else None
            if not upload or not upload.content:
                raise ValueError("package_file is required")
            inspection = inspect_package_bytes(conn, upload.content)
            import_id = uuid.uuid4().hex[:12]
            stage_path = self._import_stage_dir() / f"{import_id}.zip"
            stage_path.parent.mkdir(parents=True, exist_ok=True)
            stage_path.write_bytes(upload.content)
            return f"/imports?import_id={quote(import_id)}"
        if path == "/imports/merge":
            form = self._read_form()
            import_id = _safe_path_part(_required_form(form, "import_id"))
            stage_path = self._import_stage_dir() / f"{import_id}.zip"
            if not stage_path.is_file():
                raise ValueError("import package is missing or expired")
            result = merge_package_bytes(conn, stage_path.read_bytes(), self.media_root)
            return f"/imports?message=imported:{result['imported']}:{result['skipped']}"
        if path == "/evaluate/start":
            form_values = self._read_form_values()
            form = {key: values[0] for key, values in form_values.items() if values}
            if db.count_gesture_records(conn) <= 0:
                raise ValueError(templates.tr(self.lang, "evaluate.no_records"))
            config = _evaluation_config(form, form_values)
            run_id = f"eval_{uuid.uuid4().hex[:12]}"
            output_dir = Path("runs") / "web_eval" / run_id
            db.create_evaluation_run(conn, config=config, output_dir=output_dir, run_id=run_id)
            _start_evaluation_thread(self.db_path, run_id, output_dir, config)
            return f"/evaluate/runs/{quote(run_id)}?message=evaluation_started"
        raise FileNotFoundError(path)

    def _handle_collect_post(self, conn: Any, path: str, parts: list[str]) -> str:
        if path == "/collect/start":
            form = self._read_form()
            username = _required_form(form, "username")
            sampling_mode = form.get("sampling_mode", "random")
            target_count = form.get("target_count", "10")
            existing = db.find_user_by_display_name(conn, username)
            if existing:
                return f"/collect/confirm-user?user_id={quote(existing['user_id'])}&sampling_mode={quote(sampling_mode)}&target_count={quote(target_count)}"
            user_id = db.create_user(conn, username, "created_from_collection")
            session_id = db.create_collection_session(
                conn,
                user_id=user_id,
                sampling_mode=sampling_mode,
                target_count=target_count,
                published_only=True,
            )
            return f"/collect/session/{quote(session_id)}"
        if path == "/collect/confirm-user":
            form = self._read_form()
            user_id = _required_form(form, "user_id")
            sampling_mode = form.get("sampling_mode", "random")
            target_count = form.get("target_count", "10")
            session_id = db.create_collection_session(
                conn,
                user_id=user_id,
                sampling_mode=sampling_mode,
                target_count=target_count,
                published_only=True,
            )
            return f"/collect/session/{quote(session_id)}"
        if len(parts) == 6 and parts[0] == "collect" and parts[1] == "session" and parts[3] == "items" and parts[5] == "submit":
            form, files = self._read_multipart_form()
            video_list = files.get("video_file", [])
            video = video_list[0] if video_list else None
            if not video:
                raise ValueError("video_file is required")
            if form.get("hand_detected") != "true":
                raise ValueError("hand_detected=true is required")
            session_id = parts[2]
            item_id = parts[4]
            session = _required(db.get_collection_session(conn, session_id), "Collection session not found")
            current = _required(db.get_current_collection_item(conn, session_id), "Collection item not found")
            if current["item_id"] != item_id or not int(current.get("collection_enabled", 0)):
                raise FileNotFoundError(path)
            video_path = self._save_collection_video(session["user_id"], session_id, item_id, video.content)
            db.complete_collection_item(
                conn,
                session_id=session_id,
                item_id=item_id,
                video_path=video_path,
                self_gesture_description=_required_form(form, "self_gesture_description"),
                self_intent_description=_required_form(form, "self_intent_description"),
            )
            return f"/collect/session/{quote(session_id)}"
        if len(parts) == 3 and parts[0] == "collect" and parts[1] == "questionnaire":
            form = self._read_form()
            user_id = parts[2]
            db.save_questionnaire(
                conn,
                user_id=user_id,
                computer_use_frequency=_required_form(form, "computer_use_frequency"),
                vr_experience=_required_form(form, "vr_experience"),
                gesture_device_experience=_required_form(form, "gesture_device_experience"),
                dominant_hand=_required_form(form, "dominant_hand"),
                notes=form.get("notes", ""),
            )
            return "/collect?message=questionnaire_saved"
        raise FileNotFoundError(path)

    def _save_screenshot(self, conn: Any, form: dict[str, str], upload: UploadedFile | None = None, screenshot_id: str | None = None) -> str:
        existing = db.get_screenshot(conn, screenshot_id) if screenshot_id else None
        uploaded_path = self._save_uploaded_screenshot(upload) if upload and upload.filename else None
        screenshot_path = uploaded_path or form.get("screenshot_path", "").strip()
        if not screenshot_path and screenshot_id:
            if existing:
                screenshot_path = str(existing.get("screenshot_path", "")).strip()
        if not screenshot_path:
            raise ValueError("screenshot_path or screenshot_file is required")
        screen_source = form.get("screen_source", "real_upload").strip() or "real_upload"
        if screen_source in {"manual", "manual_upload", "static_fixture"}:
            screen_source = "real_upload"
        if screen_source not in {"real_upload", "ai_generated"}:
            raise ValueError("screen_source must be real_upload or ai_generated")
        screen_generator_version = form.get("screen_generator_version", "").strip()
        if screen_source == "ai_generated":
            if screen_generator_version not in {"gemini", "gpt_image"}:
                raise ValueError("screen_generator_version must be gemini or gpt_image for AI generated screenshots")
        else:
            screen_generator_version = ""
        core_intent = form.get("core_intent", "").strip()
        if not core_intent and existing:
            core_intent = str(existing.get("core_intent", "")).strip()
        values = {
            "screenshot_path": screenshot_path,
            "ui_categories": [],
            "person_categories": [],
            "core_intent": core_intent,
            "system_os": form.get("system_os", "windows") or "windows",
            "collection_enabled": form.get("collection_enabled") == "1",
            "screen_source": screen_source,
            "screen_generator_version": screen_generator_version or None,
            "notes": form.get("notes", ""),
        }
        if screenshot_id:
            db.update_screenshot(conn, screenshot_id=screenshot_id, **values)
            return screenshot_id
        return db.create_screenshot(conn, **values)

    def _save_record(self, conn: Any, form: dict[str, str], record_id: str | None = None) -> str:
        video_path = form.get("video_path", "").strip()
        if not video_path and record_id:
            existing = db.get_record(conn, record_id)
            if existing:
                video_path = str(existing.get("video_path", "")).strip()
        values = {
            "user_id": _required_form(form, "user_id"),
            "screenshot_id": _required_form(form, "screenshot_id"),
            "video_path": video_path or _required_form(form, "video_path"),
            "self_gesture_description": _required_form(form, "self_gesture_description"),
            "self_intent_description": _required_form(form, "self_intent_description"),
            "notes": form.get("notes", ""),
        }
        if record_id:
            db.update_gesture_record(conn, record_id=record_id, **values)
            return record_id
        return db.create_gesture_record(conn, **values)

    def _read_form(self) -> dict[str, str]:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8")
        parsed = parse_qs(raw, keep_blank_values=True)
        return {key: values[0] for key, values in parsed.items()}

    def _read_form_values(self) -> dict[str, list[str]]:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8")
        return parse_qs(raw, keep_blank_values=True)

    def _read_form_with_files(self) -> tuple[dict[str, str], dict[str, list[UploadedFile]]]:
        content_type = self.headers.get("Content-Type", "")
        if content_type.startswith("multipart/form-data"):
            return self._read_multipart_form()
        return self._read_form(), {}

    def _read_multipart_form(self) -> tuple[dict[str, str], dict[str, list[UploadedFile]]]:
        content_type = self.headers.get("Content-Type", "")
        match = re.search(r"boundary=(?P<boundary>[^;]+)", content_type)
        if not match:
            raise ValueError("multipart boundary is required")
        boundary = match.group("boundary").strip().strip('"').encode("utf-8")
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        form: dict[str, str] = {}
        files: dict[str, list[UploadedFile]] = {}
        delimiter = b"--" + boundary
        for part in body.split(delimiter):
            part = part.strip()
            if not part or part == b"--":
                continue
            if part.endswith(b"--"):
                part = part[:-2].rstrip()
            header_blob, separator, content = part.partition(b"\r\n\r\n")
            if not separator:
                continue
            headers = header_blob.decode("utf-8", errors="replace")
            name_match = re.search(r'name="([^"]+)"', headers)
            if not name_match:
                continue
            name = name_match.group(1)
            if content.endswith(b"\r\n"):
                content = content[:-2]
            if "filename=" in headers:
                filename_match = re.search(r'filename="([^"]*)"', headers)
                content_type_match = re.search(r"Content-Type:\s*([^\r\n]+)", headers, re.IGNORECASE)
                entry = UploadedFile(
                    filename=filename_match.group(1) if filename_match else "",
                    content_type=content_type_match.group(1).strip() if content_type_match else "application/octet-stream",
                    content=content,
                )
                files.setdefault(name, []).append(entry)
            else:
                form[name] = content.decode("utf-8", errors="replace")
        return form, files

    def _read_raw_body(self) -> bytes:
        length = int(self.headers.get("Content-Length", "0"))
        return self.rfile.read(length)

    def _import_stage_dir(self) -> Path:
        return self.db_path.parent / "imports" / "staged"

    def _handle_collection_package_api(self) -> None:
        token = self.collection_upload_token or os.environ.get("GESTURE_COLLECTION_UPLOAD_TOKEN", "")
        if not token:
            self._send_json({"ok": False, "error": "collection upload token is not configured"}, HTTPStatus.FORBIDDEN)
            return
        expected = f"Bearer {token}"
        if self.headers.get("Authorization", "") != expected:
            self._send_json({"ok": False, "error": "invalid token"}, HTTPStatus.UNAUTHORIZED)
            return
        content_type = self.headers.get("Content-Type", "")
        if content_type.startswith("multipart/form-data"):
            _form, files = self._read_multipart_form()
            uploads = files.get("package_file", [])
            package_bytes = uploads[0].content if uploads else b""
        else:
            package_bytes = self._read_raw_body()
        if not package_bytes:
            self._send_json({"ok": False, "error": "package body is required"}, HTTPStatus.BAD_REQUEST)
            return
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            result = merge_package_bytes(conn, package_bytes, self.media_root)
        except ValueError as exc:
            self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        finally:
            conn.close()
        self._send_json({"ok": True, **result})

    def _save_collection_video(self, user_id: str, session_id: str, item_id: str, content: bytes) -> str:
        safe_user = _safe_path_part(user_id)
        safe_session = _safe_path_part(session_id)
        safe_item = _safe_path_part(item_id)
        path = self.media_root / "videos" / safe_user / safe_session / f"{safe_item}.webm"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return str(path)

    def _save_uploaded_screenshot(self, upload: UploadedFile) -> str:
        if not upload.content:
            raise ValueError("screenshot_file is empty")
        original = Path(upload.filename or "screenshot.png").name
        suffix = Path(original).suffix.lower()
        if suffix not in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}:
            raise ValueError("screenshot_file must be png, jpg, jpeg, webp, bmp, or gif")
        safe_name = _safe_path_part(Path(original).stem)
        path = self.media_root / "screenshots" / "manual" / f"{uuid.uuid4().hex[:12]}_{safe_name}{suffix}"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(upload.content)
        return str(path)

    def _serve_media(self, query: dict[str, list[str]]) -> None:
        raw_path = query.get("path", [""])[0]
        media_path = Path(unquote(raw_path))
        if not media_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Media file not found")
            return
        content_type = mimetypes.guess_type(media_path.name)[0] or "application/octet-stream"
        data = media_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _serve_collect_screenshot(self, path: str) -> None:
        screenshot_id = unquote(path.removeprefix("/collect/media/screenshot/").strip("/"))
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            screenshot = db.get_screenshot(conn, screenshot_id)
        finally:
            conn.close()
        if not screenshot or not int(screenshot.get("collection_enabled", 0)):
            self.send_error(HTTPStatus.NOT_FOUND, "Screenshot not found")
            return
        media_path = Path(str(screenshot.get("screenshot_path", "")))
        if not media_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Media file not found")
            return
        content_type = mimetypes.guess_type(media_path.name)[0] or "application/octet-stream"
        data = media_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _serve_mediapipe_asset(self, path: str) -> None:
        relative = path.removeprefix("/assets/mediapipe/").strip("/")
        asset_path = Path("assets") / "mediapipe" / relative
        if not asset_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "MediaPipe asset not found")
            return
        content_type = mimetypes.guess_type(asset_path.name)[0] or "application/octet-stream"
        data = asset_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _models_response(self, query: dict[str, list[str]]) -> dict[str, Any]:
        provider = query.get("provider", [""])[0]
        api_key = query.get("api_key", [""])[0]
        ollama_base_url = query.get("ollama_base_url", [DEFAULT_OLLAMA_BASE_URL])[0] or DEFAULT_OLLAMA_BASE_URL
        try:
            models = list_provider_models(provider=provider, api_key=api_key, ollama_base_url=ollama_base_url)
            return {"ok": True, "models": models}
        except Exception as exc:  # noqa: BLE001 - returned to local UI.
            return {"ok": False, "models": [], "error": f"{type(exc).__name__}: {exc}"}

    def _send_html(self, body: bytes, status: HTTPStatus = HTTPStatus.OK) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        if self.set_lang_cookie:
            self.send_header("Set-Cookie", f"gesture_eval_lang={self.lang}; Path=/; SameSite=Lax")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _redirect(self, location: str) -> None:
        self.send_response(HTTPStatus.SEE_OTHER)
        self.send_header("Location", location)
        self.end_headers()

    def _not_found(self) -> None:
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def _resolve_lang(self, query: dict[str, list[str]]) -> str:
        if "lang" in query:
            return templates.normalize_lang(query["lang"][0])
        cookie_header = self.headers.get("Cookie", "")
        for cookie in cookie_header.split(";"):
            name, _, value = cookie.strip().partition("=")
            if name == "gesture_eval_lang":
                return templates.normalize_lang(value)
        return "zh"


def serve(
    db_path: str | Path,
    host: str = "127.0.0.1",
    port: int = 8765,
    mediapipe_assets: str = "cdn",
    service_mode: str = "admin",
    collection_upload_token: str = "",
) -> ThreadingHTTPServer:
    if service_mode not in {"admin", "collect"}:
        raise ValueError("service_mode must be admin or collect")
    if service_mode == "collect":
        from gesture_eval.collection_app.server import serve as serve_collection

        return serve_collection(db_path, host=host, port=port, mediapipe_assets=mediapipe_assets)
    db_file = Path(db_path).expanduser().resolve()
    conn = db.connect(db_file)
    try:
        db.init_db(conn)
    finally:
        conn.close()
    handler = type(
        "ConfiguredGestureDatasetHandler",
        (GestureDatasetHandler,),
        {
            "db_path": db_file,
            "media_root": db_file.parent / "media",
            "default_export_path": db_file.parent / "exported_dataset.jsonl",
            "mediapipe_assets": mediapipe_assets,
            "service_mode": service_mode,
            "collection_upload_token": collection_upload_token or os.environ.get("GESTURE_COLLECTION_UPLOAD_TOKEN", ""),
        },
    )
    httpd = ThreadingHTTPServer((host, port), handler)
    print(f"Serving gesture {service_mode} service at http://{host}:{port}")
    print(f"Database: {os.fspath(db_file)}")
    return httpd


def _record_evaluation_status(runs: list[dict[str, Any]]) -> dict[str, dict[str, bool]]:
    status: dict[str, dict[str, bool]] = {}
    for run in runs:
        if run.get("status") != "completed":
            continue
        _collect_record_evaluation_status(_load_run_report(run), status)
    return status


def _collect_record_evaluation_status(report: dict[str, Any], status: dict[str, dict[str, bool]]) -> None:
    if not isinstance(report, dict):
        return
    model_reports = report.get("model_reports")
    if isinstance(model_reports, dict):
        for model_report in model_reports.values():
            if isinstance(model_report, dict):
                _collect_record_evaluation_status(model_report, status)
        return
    for sample in report.get("samples", []):
        if not isinstance(sample, dict):
            continue
        record_id = _record_id_from_report_sample(sample)
        if not record_id:
            continue
        entry = status.setdefault(record_id, {"judged": False, "success": False})
        for result in (sample.get("results") or {}).values():
            if not isinstance(result, dict):
                continue
            judge = result.get("judge")
            if not isinstance(judge, dict):
                continue
            score = str(judge.get("score", "")).strip()
            if not score:
                continue
            entry["judged"] = True
            if score == "correct":
                entry["success"] = True


def _record_id_from_report_sample(sample: dict[str, Any]) -> str:
    record = sample.get("record")
    if isinstance(record, dict) and record.get("record_id"):
        return str(record["record_id"])
    metadata = sample.get("metadata")
    if isinstance(metadata, dict) and metadata.get("record_id"):
        return str(metadata["record_id"])
    return str(sample.get("sample_id") or "")


def _attach_record_evaluation_status(records: list[dict[str, Any]], status: dict[str, dict[str, bool]]) -> list[dict[str, Any]]:
    for record in records:
        item = status.get(str(record.get("record_id", "")), {})
        record["evaluation_judged"] = bool(item.get("judged"))
        record["evaluation_success"] = bool(item.get("success"))
    return records


def _filter_records_by_evaluation(records: list[dict[str, Any]], judged: str, success: str) -> list[dict[str, Any]]:
    def matches_flag(value: str, actual: bool) -> bool:
        return not value or (value == "yes" and actual) or (value == "no" and not actual)

    return [
        record
        for record in records
        if matches_flag(judged, bool(record.get("evaluation_judged")))
        and matches_flag(success, bool(record.get("evaluation_success")))
    ]


def _evaluation_config(form: dict[str, str], form_values: dict[str, list[str]] | None = None) -> dict[str, Any]:
    provider = form.get("provider", "gpt")
    if provider not in {*HOSTED_PROVIDERS, "ollama", MOCK_PROVIDER}:
        raise ValueError("provider must be gpt, gemini, qwen, deepseek, ollama, or mock")
    judge_provider = form.get("judge_provider", "deepseek")
    if judge_provider not in {*HOSTED_PROVIDERS, "ollama", MOCK_PROVIDER}:
        raise ValueError("judge_provider must be gpt, gemini, qwen, deepseek, ollama, or mock")
    requested_modes = [value for value in (form_values or {}).get("modes", []) if value] or [form.get("mode", "all")]
    modes = normalize_modes(mode=requested_modes[0], modes=requested_modes)
    mode = _mode_label(modes)
    target_values = [value for value in (form_values or {}).get("target_models", []) if value]
    if target_values:
        target_models = []
        for value in target_values:
            target_models.extend(_model_list(value))
        target_models = list(dict.fromkeys(target_models))
    else:
        target_models = _model_list(form.get("target_models", "") or form.get("target_model", ""))
    if not target_models:
        raise ValueError("target_models is required")
    judge_model = form.get("judge_model", "").strip()
    if not judge_model:
        raise ValueError("judge_model is required")
    return {
        "provider": provider,
        "target_model": target_models[0],
        "target_models": target_models,
        "mode": mode,
        "modes": modes,
        "target_api_key": form.get("target_api_key", "").strip(),
        "ollama_base_url": form.get("ollama_base_url", DEFAULT_OLLAMA_BASE_URL).strip() or DEFAULT_OLLAMA_BASE_URL,
        "judge_provider": judge_provider,
        "judge_model": judge_model,
        "judge_api_key": form.get("judge_api_key", "").strip(),
        "judge_ollama_base_url": form.get("judge_ollama_base_url", DEFAULT_OLLAMA_BASE_URL).strip() or DEFAULT_OLLAMA_BASE_URL,
    }


def _start_evaluation_thread(db_path: Path, run_id: str, output_dir: Path, config: dict[str, str]) -> None:
    thread = threading.Thread(target=_run_evaluation_job, args=(db_path, run_id, output_dir, config), daemon=True)
    thread.start()


def _run_evaluation_job(db_path: Path, run_id: str, output_dir: Path, config: dict[str, str]) -> None:
    conn = db.connect(db_path)
    try:
        db.init_db(conn)
        output_dir.mkdir(parents=True, exist_ok=True)
        manifest_path = output_dir / "dataset.jsonl"
        count = db.export_jsonl(conn, manifest_path)
        if count <= 0:
            raise ValueError("no gesture records available for evaluation")
        samples = load_dataset(manifest_path)
        sample_details = db.evaluation_sample_details(conn)
        user_ids = [str(sample.metadata.get("user_id", "")) for sample in samples if sample.metadata.get("user_id")]
        questionnaires = db.snapshot_questionnaires(conn, user_ids, output_dir / "questionnaires")
        target_models = list(config.get("target_models") or [config.get("target_model", "")])
        target_models = [str(model).strip() for model in target_models if str(model).strip()]
        if not target_models:
            raise ValueError("no target models configured")
        progress = _initial_progress(config, target_models, len(samples))
        db.update_evaluation_run(conn, run_id=run_id, status="running", summary=progress)

        lock = threading.Lock()
        model_summaries: dict[str, dict[str, Any]] = {}
        model_reports: dict[str, dict[str, Any]] = {}
        errors: dict[str, str] = {}

        def persist_progress() -> None:
            with lock:
                payload = json.loads(json.dumps(progress, ensure_ascii=False))
            progress_conn = db.connect(db_path)
            try:
                db.update_evaluation_run(progress_conn, run_id=run_id, status="running", summary=payload)
            finally:
                progress_conn.close()

        def run_model(model_name: str) -> None:
            model_config = {**config, "target_model": model_name}
            model_key = _model_progress_key(config["provider"], model_name)
            model_output_dir = output_dir if len(target_models) == 1 else output_dir / _safe_path_part(model_key)
            if len(target_models) > 1:
                model_output_dir.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(manifest_path, model_output_dir / "dataset.jsonl")
                questionnaire_dir = model_output_dir / "questionnaires"
                questionnaire_dir.mkdir(parents=True, exist_ok=True)
                for questionnaire_file in (output_dir / "questionnaires").glob("*.json"):
                    shutil.copyfile(questionnaire_file, questionnaire_dir / questionnaire_file.name)
            with lock:
                progress["progress"]["models"][model_key]["status"] = "running"
                progress["progress"]["models"][model_key]["output_dir"] = str(model_output_dir)
            persist_progress()

            def on_progress(update: dict[str, Any]) -> None:
                completed = int(update.get("completed", 0))
                total = int(update.get("total", 0))
                with lock:
                    entry = progress["progress"]["models"][model_key]
                    entry["completed"] = completed
                    entry["total"] = total
                    entry["percent"] = _percent(completed, total)
                    entry["current_sample_id"] = update.get("current_sample_id")
                    entry["current_mode"] = update.get("current_mode")
                persist_progress()

            try:
                summary = run_evaluation(
                    samples=samples,
                    model_client=_build_model_client(model_config),
                    judge=_build_judge(model_config),
                    output_dir=model_output_dir,
                    mode=model_config.get("mode", "both"),
                    modes=model_config.get("modes"),
                    run_id=run_id,
                    config=model_config,
                    sample_details=sample_details,
                    questionnaires=questionnaires,
                    progress_callback=on_progress,
                )
                report = _load_report_file(model_output_dir / "detailed_report.json")
                with lock:
                    model_summaries[model_key] = summary
                    model_reports[model_key] = report
                    entry = progress["progress"]["models"][model_key]
                    entry["status"] = "completed"
                    entry["completed"] = entry["total"]
                    entry["percent"] = 100
                    entry["current_sample_id"] = None
                    entry["current_mode"] = None
            except Exception as exc:  # noqa: BLE001 - persist per-model diagnostics.
                with lock:
                    error = f"{type(exc).__name__}: {exc}"
                    errors[model_key] = error
                    entry = progress["progress"]["models"][model_key]
                    entry["status"] = "failed"
                    entry["error"] = error
            persist_progress()

        threads = [threading.Thread(target=run_model, args=(model_name,), daemon=True) for model_name in target_models]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        final_summary = _final_multi_model_summary(progress, model_summaries, model_reports, errors)
        (output_dir / "summary.json").write_text(json.dumps(final_summary, ensure_ascii=False, indent=2), encoding="utf-8")
        if len(target_models) > 1:
            (output_dir / "detailed_report.json").write_text(
                json.dumps(
                    {
                        "run_id": run_id,
                        "config": config,
                        "sample_count": len(samples),
                        "modes": config.get("modes", []),
                        "summary": final_summary,
                        "model_reports": model_reports,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        db.update_evaluation_run(conn, run_id=run_id, status="failed" if errors else "completed", summary=final_summary, error="; ".join(errors.values()))
    except Exception as exc:  # noqa: BLE001 - persisted for local web diagnostics.
        db.update_evaluation_run(conn, run_id=run_id, status="failed", error=f"{type(exc).__name__}: {exc}")
    finally:
        conn.close()


def _build_model_client(config: dict[str, str]):
    provider = config["provider"]
    if is_hosted_provider(provider):
        return OpenAICompatibleMultimodalClient(
            model=config["target_model"],
            base_url=base_url_for_model(provider, config["target_model"]),
            api_key=config.get("target_api_key", ""),
            provider=provider,
        )
    if provider == "ollama":
        return OllamaMultimodalClient(model=config["target_model"], base_url=config["ollama_base_url"])
    if provider == MOCK_PROVIDER:
        return MockMultimodalClient(model=config.get("target_model", "mock-vlm"))
    raise ValueError(f"unsupported provider: {provider}")


def _build_judge(config: dict[str, str]):
    if config["judge_provider"] == "ollama":
        return OllamaJudge(model=config["judge_model"], base_url=config["judge_ollama_base_url"])
    if is_hosted_provider(config["judge_provider"]):
        return OpenAICompatibleJudge(
            provider=config["judge_provider"],
            model=config["judge_model"],
            base_url=base_url_for(config["judge_provider"]),
            api_key=config.get("judge_api_key", ""),
        )
    if config["judge_provider"] == MOCK_PROVIDER:
        return MockJudge(model=config.get("judge_model", "mock-judge"))
    raise ValueError(f"unsupported judge provider: {config['judge_provider']}")


def _mode_label(modes: list[str]) -> str:
    if modes == list(ACTUAL_MODES):
        return "all"
    if modes == ["single", "two_stage"]:
        return "both"
    if len(modes) == 1:
        return modes[0]
    return "custom"


def _load_run_report(run: dict[str, Any]) -> dict[str, Any]:
    path = Path(str(run.get("output_dir", ""))) / "detailed_report.json"
    if not path.is_file():
        return {}
    return _load_report_file(path)


def _load_report_file(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _model_list(value: str) -> list[str]:
    seen = set()
    models = []
    for part in re.split(r"[\n,;]+", value):
        model = part.strip()
        if model and model not in seen:
            seen.add(model)
            models.append(model)
    return models


def _model_progress_key(provider: str, model: str) -> str:
    return f"{provider}/{model}"


def _initial_progress(config: dict[str, Any], target_models: list[str], sample_count: int) -> dict[str, Any]:
    modes = list(config.get("modes") or [])
    total = sample_count * len(modes)
    return {
        "progress": {
            "status": "running",
            "models": {
                _model_progress_key(str(config["provider"]), model): {
                    "provider": config["provider"],
                    "model": model,
                    "status": "queued",
                    "completed": 0,
                    "total": total,
                    "percent": 0,
                    "current_sample_id": None,
                    "current_mode": None,
                    "output_dir": "",
                    "error": "",
                }
                for model in target_models
            },
        }
    }


def _percent(completed: int, total: int) -> int:
    if total <= 0:
        return 100
    return max(0, min(100, int(round((completed / total) * 100))))


def _final_multi_model_summary(
    progress: dict[str, Any],
    model_summaries: dict[str, dict[str, Any]],
    model_reports: dict[str, dict[str, Any]],
    errors: dict[str, str],
) -> dict[str, Any]:
    final_progress = json.loads(json.dumps(progress.get("progress", {}), ensure_ascii=False))
    final_progress["status"] = "failed" if errors else "completed"
    return {
        "progress": final_progress,
        "models": model_summaries,
        "model_reports_available": sorted(model_reports),
        "errors": errors,
    }


def _run_status_payload(run: dict[str, Any]) -> dict[str, Any]:
    return {
        "run_id": run.get("run_id"),
        "status": run.get("status"),
        "summary": run.get("summary") or {},
        "error": run.get("error", ""),
    }


def _required(value: Any, message: str) -> Any:
    if value is None:
        raise ValueError(message)
    return value


def _required_form(form: dict[str, str], key: str) -> str:
    value = form.get(key, "").strip()
    if not value:
        raise ValueError(f"{key} is required")
    return value


def _safe_path_part(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", value)
    return cleaned.strip("._") or "item"
