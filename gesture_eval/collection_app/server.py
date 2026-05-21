from __future__ import annotations

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlparse
import mimetypes
import os
import re
import urllib.error
import urllib.request

from gesture_eval.collection_app import templates
from gesture_eval.collection_package import build_session_zip, session_preview
from gesture_eval.web import db
from gesture_eval.web.server import UploadedFile, _required, _required_form, _safe_path_part


class CollectionHandler(BaseHTTPRequestHandler):
    db_path: Path
    media_root: Path
    mediapipe_assets: str = "cdn"
    admin_upload_url: str = ""
    admin_upload_token: str = ""
    lang: str = "zh"
    set_lang_cookie: bool = False

    def do_GET(self) -> None:  # noqa: N802
        self._dispatch("GET")

    def do_POST(self) -> None:  # noqa: N802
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
            if method == "GET" and path.startswith("/static/"):
                self._serve_static(path)
                return
            if method == "GET" and path.startswith("/assets/mediapipe/"):
                self._serve_mediapipe_asset(path)
                return
            if method == "GET" and path.startswith("/collect/media/screenshot/"):
                self._serve_collect_screenshot(path)
                return
            if method == "GET" and path.startswith("/collect/media/record/"):
                self._serve_record_video(path)
                return
            if method == "GET" and path.startswith("/collect/session/") and path.endswith("/package.zip"):
                parts = [part for part in path.split("/") if part]
                conn = db.connect(self.db_path)
                try:
                    db.init_db(conn)
                    self._send_package_zip(conn, parts[2])
                    return
                finally:
                    conn.close()
            if path == "/media":
                self._not_found()
                return
            conn = db.connect(self.db_path)
            try:
                db.init_db(conn)
                if method == "GET":
                    self._send_html(self._handle_get(conn, path, query))
                    return
                if method == "POST":
                    self._redirect(self._handle_post(conn, path))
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
        except Exception as exc:  # noqa: BLE001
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
        if path == "/" or path == "/collect":
            return templates.collect_start_page(len(db.list_collectable_screenshots(conn)), message, self.lang)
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
                if not db.questionnaire_exists(conn, session["user_id"]):
                    user = _required(db.get_user(conn, session["user_id"]), "User not found")
                    return templates.questionnaire_page(user, message, self.lang, next_session=session["session_id"])
                return templates.collect_review_page(
                    session_preview(conn, session["session_id"]),
                    bool(self.admin_upload_url and self.admin_upload_token),
                    message,
                    self.lang,
                )
            if not int(item.get("collection_enabled", 0)):
                raise FileNotFoundError(path)
            return templates.collect_session_page(session, item, message, self.lang, self.mediapipe_assets)
        if len(parts) == 4 and parts[0] == "collect" and parts[1] == "session" and parts[3] == "review":
            session = _required(db.get_collection_session(conn, parts[2]), "Collection session not found")
            if not db.questionnaire_exists(conn, session["user_id"]):
                user = _required(db.get_user(conn, session["user_id"]), "User not found")
                return templates.questionnaire_page(user, message, self.lang, next_session=session["session_id"])
            return templates.collect_review_page(
                session_preview(conn, session["session_id"]),
                bool(self.admin_upload_url and self.admin_upload_token),
                message,
                self.lang,
            )
        if len(parts) == 3 and parts[0] == "collect" and parts[1] == "questionnaire":
            user = _required(db.get_user(conn, parts[2]), "User not found")
            if db.questionnaire_exists(conn, parts[2]):
                return templates.collect_start_page(len(db.list_collectable_screenshots(conn)), "questionnaire_saved", self.lang)
            return templates.questionnaire_page(user, message, self.lang, next_session=query.get("next_session", [""])[0])
        raise FileNotFoundError(path)

    def _handle_post(self, conn: Any, path: str) -> str:
        parts = [part for part in path.split("/") if part]
        if path == "/collect/start":
            form = self._read_form()
            username = _required_form(form, "username")
            sampling_mode = form.get("sampling_mode", "random")
            target_count = form.get("target_count", "10")
            existing = db.find_user_by_display_name(conn, username)
            if existing:
                return f"/collect/confirm-user?user_id={quote(existing['user_id'])}&sampling_mode={quote(sampling_mode)}&target_count={quote(target_count)}"
            user_id = db.create_user(conn, username, "created_from_collection")
            session_id = db.create_collection_session(conn, user_id=user_id, sampling_mode=sampling_mode, target_count=target_count, published_only=True)
            return f"/collect/session/{quote(session_id)}"
        if path == "/collect/confirm-user":
            form = self._read_form()
            session_id = db.create_collection_session(
                conn,
                user_id=_required_form(form, "user_id"),
                sampling_mode=form.get("sampling_mode", "random"),
                target_count=form.get("target_count", "10"),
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
            if db.get_current_collection_item(conn, session_id) is None:
                if not db.questionnaire_exists(conn, session["user_id"]):
                    return f"/collect/questionnaire/{quote(session['user_id'])}?next_session={quote(session_id)}"
                return f"/collect/session/{quote(session_id)}/review"
            return f"/collect/session/{quote(session_id)}"
        if len(parts) == 3 and parts[0] == "collect" and parts[1] == "questionnaire":
            form = self._read_form()
            db.save_questionnaire(
                conn,
                user_id=parts[2],
                computer_use_frequency=_required_form(form, "computer_use_frequency"),
                vr_experience=_required_form(form, "vr_experience"),
                gesture_device_experience=_required_form(form, "gesture_device_experience"),
                dominant_hand=_required_form(form, "dominant_hand"),
                notes=form.get("notes", ""),
            )
            if form.get("next_session"):
                return f"/collect/session/{quote(form['next_session'])}/review"
            return "/collect?message=questionnaire_saved"
        if len(parts) == 4 and parts[0] == "collect" and parts[1] == "session" and parts[3] == "upload":
            if not self.admin_upload_url or not self.admin_upload_token:
                raise ValueError("admin upload URL/token is not configured")
            package_bytes = build_session_zip(conn, parts[2])
            self._upload_package(package_bytes)
            return f"/collect/session/{quote(parts[2])}/review?message=package_uploaded"
        raise FileNotFoundError(path)

    def _read_form(self) -> dict[str, str]:
        length = int(self.headers.get("Content-Length", "0"))
        parsed = parse_qs(self.rfile.read(length).decode("utf-8"), keep_blank_values=True)
        return {key: values[0] for key, values in parsed.items()}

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
                files.setdefault(name, []).append(
                    UploadedFile(
                        filename=filename_match.group(1) if filename_match else "",
                        content_type=content_type_match.group(1).strip() if content_type_match else "application/octet-stream",
                        content=content,
                    )
                )
            else:
                form[name] = content.decode("utf-8", errors="replace")
        return form, files

    def _save_collection_video(self, user_id: str, session_id: str, item_id: str, content: bytes) -> str:
        path = self.media_root / "videos" / _safe_path_part(user_id) / _safe_path_part(session_id) / f"{_safe_path_part(item_id)}.webm"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return str(path)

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
        self._send_file(Path(str(screenshot.get("screenshot_path", ""))), "Media file not found")

    def _serve_record_video(self, path: str) -> None:
        record_id = unquote(path.removeprefix("/collect/media/record/").strip("/"))
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            record = db.get_record(conn, record_id)
        finally:
            conn.close()
        if not record:
            self.send_error(HTTPStatus.NOT_FOUND, "Record not found")
            return
        self._send_file(Path(str(record.get("video_path", ""))), "Media file not found")

    def _send_package_zip(self, conn: Any, session_id: str) -> None:
        data = build_session_zip(conn, session_id)
        filename = f"{_safe_path_part(session_id)}.zip"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _upload_package(self, package_bytes: bytes) -> None:
        request = urllib.request.Request(
            self.admin_upload_url,
            data=package_bytes,
            headers={
                "Authorization": f"Bearer {self.admin_upload_token}",
                "Content-Type": "application/zip",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                if response.status >= 400:
                    raise ValueError(f"admin upload failed: HTTP {response.status}")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise ValueError(f"admin upload failed: HTTP {exc.code}: {detail}") from exc

    def _serve_static(self, path: str) -> None:
        relative = path.removeprefix("/static/").strip("/")
        if "/" in relative or "\\" in relative:
            self.send_error(HTTPStatus.NOT_FOUND, "Static file not found")
            return
        self._send_file(Path(__file__).parent / "static" / relative, "Static file not found")

    def _serve_mediapipe_asset(self, path: str) -> None:
        relative = path.removeprefix("/assets/mediapipe/").strip("/")
        self._send_file(Path("assets") / "mediapipe" / relative, "MediaPipe asset not found")

    def _send_file(self, path: Path, not_found: str) -> None:
        if not path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, not_found)
            return
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_html(self, body: bytes, status: HTTPStatus = HTTPStatus.OK) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        if self.set_lang_cookie:
            self.send_header("Set-Cookie", f"gesture_eval_lang={self.lang}; Path=/; SameSite=Lax")
        self.end_headers()
        self.wfile.write(body)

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
    host: str = "0.0.0.0",
    port: int = 8766,
    mediapipe_assets: str = "cdn",
    admin_upload_url: str = "",
    admin_upload_token: str = "",
) -> ThreadingHTTPServer:
    db_file = Path(db_path).expanduser().resolve()
    conn = db.connect(db_file)
    try:
        db.init_db(conn)
    finally:
        conn.close()
    handler = type(
        "ConfiguredCollectionHandler",
        (CollectionHandler,),
        {
            "db_path": db_file,
            "media_root": db_file.parent / "media",
            "mediapipe_assets": mediapipe_assets,
            "admin_upload_url": admin_upload_url or os.environ.get("GESTURE_ADMIN_UPLOAD_URL", ""),
            "admin_upload_token": admin_upload_token or os.environ.get("GESTURE_ADMIN_UPLOAD_TOKEN", ""),
        },
    )
    httpd = ThreadingHTTPServer((host, port), handler)
    print(f"Serving gesture collection app at http://{host}:{port}")
    print(f"Database: {os.fspath(db_file)}")
    return httpd
