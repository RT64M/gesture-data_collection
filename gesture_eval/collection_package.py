from __future__ import annotations

from pathlib import Path
from typing import Any
import io
import json
import shutil
import sqlite3
import uuid
import zipfile

from gesture_eval.web import db


PACKAGE_VERSION = 3
SUPPORTED_PACKAGE_VERSIONS = {1, 2, 3}
MANIFEST_NAME = "collection_package.json"


def session_preview(conn: sqlite3.Connection, session_id: str) -> dict[str, Any]:
    session = _require(db.get_collection_session(conn, session_id), "collection session not found")
    rows = conn.execute(
        """
        SELECT
            i.item_id, i.item_order, i.status AS item_status, i.record_id,
            r.video_path, r.self_gesture_description, r.self_intent_description,
            r.target_bbox_json, r.video_metadata_json, r.quality_flags_json,
            r.hand_detected, r.is_active, r.replaced_by_record_id, r.client_record_id,
            r.notes AS record_notes,
            r.created_at AS record_created_at, r.updated_at AS record_updated_at,
            s.screenshot_id, s.screenshot_path, s.system_os
        FROM collection_session_items i
        JOIN screenshots s ON s.screenshot_id = i.screenshot_id
        LEFT JOIN gesture_records r ON r.record_id = i.record_id
        WHERE i.session_id = ?
        ORDER BY i.item_order ASC
        """,
        (session_id,),
    ).fetchall()
    records = []
    for row in rows:
        item = _row_dict(row)
        if item.get("record_id"):
            if not bool(item.get("is_active")):
                continue
            records.append(
                {
                    "item_id": item["item_id"],
                    "item_order": item["item_order"],
                    "record_id": item["record_id"],
                    "screenshot_id": item["screenshot_id"],
                    "screenshot_path": item["screenshot_path"],
                    "system_os": item["system_os"],
                    "video_path": item["video_path"],
                    "self_gesture_description": item["self_gesture_description"],
                    "self_intent_description": item["self_intent_description"],
                    "target_bbox": _load_object(item["target_bbox_json"]),
                    "video_metadata": _load_object(item["video_metadata_json"]),
                    "quality_flags": _load_list(item["quality_flags_json"]),
                    "hand_detected": bool(item["hand_detected"]),
                    "is_active": bool(item["is_active"]),
                    "replaced_by_record_id": item["replaced_by_record_id"],
                    "client_record_id": item["client_record_id"],
                    "notes": item["record_notes"],
                    "created_at": item["record_created_at"],
                    "updated_at": item["record_updated_at"],
                }
            )
    return {
        "session": session,
        "user": {
            "user_id": session["user_id"],
            "display_name": session.get("display_name", session["user_id"]),
            "source_note": "created_from_collection",
        },
        "records": records,
        "cross_evaluations": db.list_cross_evaluations_for_session(conn, session_id),
        "questionnaire": db.get_questionnaire(conn, session["user_id"]),
    }


def build_session_manifest(conn: sqlite3.Connection, session_id: str) -> dict[str, Any]:
    preview = session_preview(conn, session_id)
    records = []
    for record in preview["records"]:
        metadata = record.get("video_metadata") or {}
        representation = str(metadata.get("representation") or record.get("upload_representation") or "original_video")
        media_path = (
            f"media/landmarks/{record['record_id']}.json"
            if representation == "landmarks_json"
            else f"media/videos/{record['record_id']}.webm"
        )
        records.append(
            {
                "record_id": record["record_id"],
                "item_id": record["item_id"],
                "item_order": record["item_order"],
                "screenshot_id": record["screenshot_id"],
                "system_os": record["system_os"],
                "video_path": media_path,
                "self_gesture_description": record["self_gesture_description"],
                "self_intent_description": record["self_intent_description"],
                "target_bbox": record.get("target_bbox") or {},
                "video_metadata": metadata,
                "upload_representation": representation,
                "quality_flags": record.get("quality_flags") or [],
                "hand_detected": bool(record.get("hand_detected")),
                "is_active": bool(record.get("is_active", True)),
                "replaced_by_record_id": record.get("replaced_by_record_id") or "",
                "client_record_id": record.get("client_record_id") or "",
                "notes": record.get("notes", ""),
                "created_at": record.get("created_at", ""),
                "updated_at": record.get("updated_at", ""),
            }
        )
    return {
        "collection_package_version": PACKAGE_VERSION,
        "package_id": f"pkg_{uuid.uuid4().hex[:12]}",
        "session": {
            "session_id": preview["session"]["session_id"],
            "sampling_mode": preview["session"].get("sampling_mode", ""),
            "target_count": preview["session"].get("target_count", 0),
            "status": preview["session"].get("status", ""),
            "created_at": preview["session"].get("created_at", ""),
            "completed_at": preview["session"].get("completed_at", ""),
            "consent": {
                "version": preview["session"].get("consent_version", ""),
                "accepted": bool(preview["session"].get("consent_accepted")),
                "accepted_at": preview["session"].get("consent_accepted_at", ""),
            },
        },
        "user": preview["user"],
        "records": records,
        "cross_evaluations": [
            {
                "task_id": item.get("task_id", ""),
                "session_id": item.get("session_id", ""),
                "evaluator_user_id": item.get("evaluator_user_id", ""),
                "source_record_id": item.get("source_record_id", ""),
                "source_screenshot_id": item.get("source_screenshot_id", ""),
                "task_order": item.get("task_order", 0),
                "status": item.get("status", ""),
                "gesture_description": item.get("gesture_description", ""),
                "intent_guess": item.get("intent_guess", ""),
                "skipped": bool(item.get("skipped")),
                "client_metadata": item.get("client_metadata", {}),
                "created_at": item.get("created_at", ""),
                "completed_at": item.get("completed_at", ""),
            }
            for item in preview.get("cross_evaluations", [])
        ],
        "questionnaire": preview["questionnaire"],
        "screenshot_ids": sorted({record["screenshot_id"] for record in records}),
    }


def build_session_zip(conn: sqlite3.Connection, session_id: str) -> bytes:
    manifest = build_session_manifest(conn, session_id)
    preview = session_preview(conn, session_id)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(MANIFEST_NAME, json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True))
        for record in preview["records"]:
            media_path = Path(str(record.get("video_path") or ""))
            if not media_path.is_file():
                continue
            representation = str((record.get("video_metadata") or {}).get("representation") or "original_video")
            archive_name = (
                f"media/landmarks/{record['record_id']}.json"
                if representation == "landmarks_json"
                else f"media/videos/{record['record_id']}.webm"
            )
            archive.write(media_path, archive_name)
        questionnaire = preview.get("questionnaire")
        if questionnaire:
            archive.writestr(
                f"questionnaires/{preview['session']['user_id']}.json",
                json.dumps(questionnaire, ensure_ascii=False, indent=2, sort_keys=True),
            )
    return buffer.getvalue()


def inspect_package_bytes(conn: sqlite3.Connection, package_bytes: bytes) -> dict[str, Any]:
    try:
        with zipfile.ZipFile(io.BytesIO(package_bytes), "r") as archive:
            manifest = _read_manifest(archive)
            names = set(archive.namelist())
    except zipfile.BadZipFile as exc:
        raise ValueError("invalid collection package zip") from exc
    return inspect_manifest(conn, manifest, names)


def inspect_manifest(conn: sqlite3.Connection, manifest: dict[str, Any], names: set[str]) -> dict[str, Any]:
    version = int(manifest.get("collection_package_version") or 0)
    if version not in SUPPORTED_PACKAGE_VERSIONS:
        raise ValueError("unsupported collection package version")
    records = [record for record in manifest.get("records", []) if isinstance(record, dict)]
    cross_evaluations = [item for item in manifest.get("cross_evaluations", []) if isinstance(item, dict)]
    screenshot_ids = sorted({str(record.get("screenshot_id", "")) for record in records if record.get("screenshot_id")})
    missing_screenshots = [screenshot_id for screenshot_id in screenshot_ids if db.get_screenshot(conn, screenshot_id) is None]
    duplicate_records = []
    missing_videos = []
    warnings = []
    for record in records:
        record_id = str(record.get("record_id", ""))
        if record_id and db.get_record(conn, record_id):
            duplicate_records.append(record_id)
        video_path = str(record.get("video_path", ""))
        representation = _record_representation(record)
        if representation != "landmarks_json" and video_path and video_path not in names:
            missing_videos.append(record_id)
        if representation == "landmarks_json" and video_path and video_path not in names:
            warnings.append(f"missing landmarks json for record: {record_id}")
        if not isinstance(record.get("target_bbox"), dict) or not record.get("target_bbox"):
            warnings.append(f"missing bbox for record: {record_id}")
        if not str(record.get("self_gesture_description") or "").strip():
            warnings.append(f"missing gesture text for record: {record_id}")
        if not str(record.get("self_intent_description") or "").strip():
            warnings.append(f"missing intent text for record: {record_id}")
        if not isinstance(record.get("video_metadata"), dict) or not record.get("video_metadata"):
            warnings.append(f"missing video metadata for record: {record_id}")
    return {
        "ok": not missing_screenshots and not missing_videos,
        "manifest": manifest,
        "package_id": str(manifest.get("package_id") or ""),
        "session_id": str((manifest.get("session") or {}).get("session_id") or ""),
        "user": manifest.get("user") or {},
        "record_count": len(records),
        "cross_evaluation_count": len(cross_evaluations),
        "screenshot_ids": screenshot_ids,
        "missing_screenshots": missing_screenshots,
        "duplicate_records": duplicate_records,
        "missing_videos": missing_videos,
        "has_questionnaire": bool(manifest.get("questionnaire")),
        "warnings": warnings,
        "errors": [
            *[f"missing screenshot: {screenshot_id}" for screenshot_id in missing_screenshots],
            *[f"missing video for record: {record_id}" for record_id in missing_videos],
        ],
    }


def merge_package_bytes(conn: sqlite3.Connection, package_bytes: bytes, media_root: str | Path) -> dict[str, Any]:
    with zipfile.ZipFile(io.BytesIO(package_bytes), "r") as archive:
        manifest = _read_manifest(archive)
        inspection = inspect_manifest(conn, manifest, set(archive.namelist()))
        if not inspection["ok"]:
            raise ValueError("; ".join(inspection["errors"]) or "collection package is not mergeable")
        package_id = _safe_part(str(manifest.get("package_id") or f"pkg_{uuid.uuid4().hex[:12]}"))
        user = manifest.get("user") or {}
        user_id = str(user.get("user_id") or "").strip()
        if not user_id:
            raise ValueError("package user_id is required")
        existing_user = db.get_user(conn, user_id)
        if existing_user:
            db.update_user(conn, user_id, str(user.get("display_name") or user_id), str(user.get("source_note") or existing_user.get("source_note") or ""))
        else:
            db.create_user(conn, str(user.get("display_name") or user_id), str(user.get("source_note") or "imported_collection_package"), user_id=user_id)

        questionnaire = manifest.get("questionnaire")
        if isinstance(questionnaire, dict):
            _merge_questionnaire(conn, user_id, questionnaire)

        session = manifest.get("session") or {}
        session_id = str(session.get("session_id") or "")
        if session_id and db.get_collection_session(conn, session_id) is None:
            _insert_imported_session(conn, user_id=user_id, session=session)

        imported = 0
        skipped = 0
        video_dir = Path(media_root) / "videos" / "imported" / package_id
        landmarks_dir = Path(media_root) / "landmarks" / "imported" / package_id
        video_dir.mkdir(parents=True, exist_ok=True)
        landmarks_dir.mkdir(parents=True, exist_ok=True)
        for record in manifest.get("records", []):
            record_id = str(record.get("record_id") or "")
            if not record_id:
                continue
            if db.get_record(conn, record_id):
                skipped += 1
                continue
            source_name = str(record.get("video_path") or "")
            representation = _record_representation(record)
            destination = (
                landmarks_dir / f"{_safe_part(record_id)}.json"
                if representation == "landmarks_json"
                else video_dir / f"{_safe_part(record_id)}.webm"
            )
            with archive.open(source_name, "r") as source, destination.open("wb") as target:
                shutil.copyfileobj(source, target)
            metadata = record.get("video_metadata") if isinstance(record.get("video_metadata"), dict) else {}
            metadata = {**metadata, "representation": representation}
            db.create_gesture_record(
                conn,
                user_id=user_id,
                screenshot_id=str(record.get("screenshot_id") or ""),
                video_path=str(destination),
                self_gesture_description=str(record.get("self_gesture_description") or ""),
                self_intent_description=str(record.get("self_intent_description") or ""),
                target_bbox=record.get("target_bbox") if isinstance(record.get("target_bbox"), dict) else {},
                video_metadata=metadata,
                quality_flags=[str(flag) for flag in record.get("quality_flags", []) if str(flag)] if isinstance(record.get("quality_flags"), list) else [],
                hand_detected=bool(record.get("hand_detected")),
                is_active=bool(record.get("is_active", True)),
                replaced_by_record_id=str(record.get("replaced_by_record_id") or ""),
                collection_session_id=session_id,
                collection_item_id=str(record.get("item_id") or ""),
                client_record_id=str(record.get("client_record_id") or ""),
                notes=str(record.get("notes") or f"imported_package={package_id}"),
                record_id=record_id,
            )
            if session_id and record.get("item_id"):
                _upsert_imported_item(conn, session_id=session_id, record=record)
            imported += 1
        _merge_cross_evaluations(conn, manifest)
    return {"imported": imported, "skipped": skipped, "package_id": package_id}


def _read_manifest(archive: zipfile.ZipFile) -> dict[str, Any]:
    try:
        payload = json.loads(archive.read(MANIFEST_NAME).decode("utf-8"))
    except KeyError as exc:
        raise ValueError("collection package manifest is missing") from exc
    if not isinstance(payload, dict):
        raise ValueError("collection package manifest must be an object")
    return payload


def _row_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {key: row[key] for key in row.keys()}


def _load_object(value: str) -> dict[str, Any]:
    try:
        parsed = json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _load_list(value: str) -> list[str]:
    try:
        parsed = json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return []
    if not isinstance(parsed, list):
        return []
    return [str(item) for item in parsed if str(item)]


def _require(value: Any, message: str) -> Any:
    if value is None:
        raise ValueError(message)
    return value


def _safe_part(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in {"-", "_", "."} else "_" for ch in value).strip("._") or "item"


def _record_representation(record: dict[str, Any]) -> str:
    metadata = record.get("video_metadata") if isinstance(record.get("video_metadata"), dict) else {}
    representation = str(record.get("upload_representation") or metadata.get("representation") or "original_video")
    if representation not in {"original_video", "hand_crop_video", "landmarks_json"}:
        return "original_video"
    return representation


def _insert_imported_session(conn: sqlite3.Connection, *, user_id: str, session: dict[str, Any]) -> None:
    session_id = str(session.get("session_id") or "")
    if not session_id:
        return
    consent = session.get("consent") if isinstance(session.get("consent"), dict) else {}
    conn.execute(
        """
        INSERT OR IGNORE INTO collection_sessions (
            session_id, user_id, access_token, sampling_mode, target_count, status,
            consent_version, consent_accepted, consent_accepted_at, created_at, completed_at
        )
        VALUES (?, ?, '', ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            session_id,
            user_id,
            str(session.get("sampling_mode") or "imported"),
            int(session.get("target_count") or 0),
            str(session.get("status") or "completed"),
            str(consent.get("version") or ""),
            1 if consent.get("accepted") else 0,
            str(consent.get("accepted_at") or "") or None,
            str(session.get("created_at") or ""),
            str(session.get("completed_at") or "") or None,
        ),
    )
    conn.commit()


def _upsert_imported_item(conn: sqlite3.Connection, *, session_id: str, record: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT OR REPLACE INTO collection_session_items (
            item_id, session_id, screenshot_id, item_order, status, record_id, created_at, completed_at
        )
        VALUES (?, ?, ?, ?, 'completed', ?, ?, ?)
        """,
        (
            str(record.get("item_id") or ""),
            session_id,
            str(record.get("screenshot_id") or ""),
            int(record.get("item_order") or 0),
            str(record.get("record_id") or ""),
            str(record.get("created_at") or ""),
            str(record.get("updated_at") or "") or None,
        ),
    )
    conn.commit()


def _merge_questionnaire(conn: sqlite3.Connection, user_id: str, questionnaire: dict[str, Any]) -> None:
    if "answers" in questionnaire and isinstance(questionnaire.get("answers"), dict):
        template_id = str(questionnaire.get("template_id") or "")
        if template_id and db.get_questionnaire_template(conn, template_id) is None:
            template_id = ""
        if not template_id:
            template = db.get_active_questionnaire_template(conn)
            template_id = str(template["template_id"]) if template else ""
        if template_id:
            db.save_questionnaire_response(
                conn,
                user_id=user_id,
                template_id=template_id,
                answers=dict(questionnaire["answers"]),
            )
        return
    db.save_questionnaire(
        conn,
        user_id=user_id,
        computer_use_frequency=str(questionnaire.get("computer_use_frequency") or ""),
        vr_experience=str(questionnaire.get("vr_experience") or ""),
        gesture_device_experience=str(questionnaire.get("gesture_device_experience") or ""),
        dominant_hand=str(questionnaire.get("dominant_hand") or ""),
        notes=str(questionnaire.get("notes") or ""),
    )


def _merge_cross_evaluations(conn: sqlite3.Connection, manifest: dict[str, Any]) -> None:
    session = manifest.get("session") if isinstance(manifest.get("session"), dict) else {}
    user = manifest.get("user") if isinstance(manifest.get("user"), dict) else {}
    session_id = str(session.get("session_id") or "")
    evaluator_user_id = str(user.get("user_id") or "")
    if not session_id or not evaluator_user_id:
        return
    for item in manifest.get("cross_evaluations", []):
        if not isinstance(item, dict):
            continue
        task_id = str(item.get("task_id") or "")
        source_record_id = str(item.get("source_record_id") or "")
        source_screenshot_id = str(item.get("source_screenshot_id") or "")
        if not task_id or not source_record_id or not source_screenshot_id:
            continue
        if conn.execute("SELECT 1 FROM cross_evaluation_tasks WHERE task_id = ?", (task_id,)).fetchone() is None:
            conn.execute(
                """
                INSERT INTO cross_evaluation_tasks (
                    task_id, session_id, evaluator_user_id, source_record_id, source_screenshot_id,
                    task_order, status, created_at, completed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    session_id,
                    evaluator_user_id,
                    source_record_id,
                    source_screenshot_id,
                    int(item.get("task_order") or 0),
                    str(item.get("status") or ("skipped" if item.get("skipped") else "completed")),
                    str(item.get("created_at") or ""),
                    str(item.get("completed_at") or "") or None,
                ),
            )
        if conn.execute("SELECT 1 FROM cross_evaluation_responses WHERE task_id = ?", (task_id,)).fetchone() is None:
            now = str(item.get("completed_at") or item.get("created_at") or "")
            conn.execute(
                """
                INSERT INTO cross_evaluation_responses (
                    response_id, task_id, gesture_description, intent_guess, skipped,
                    client_metadata_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"cross_resp_{uuid.uuid4().hex[:12]}",
                    task_id,
                    str(item.get("gesture_description") or ""),
                    str(item.get("intent_guess") or ""),
                    1 if item.get("skipped") else 0,
                    json.dumps(item.get("client_metadata") if isinstance(item.get("client_metadata"), dict) else {}, ensure_ascii=False, sort_keys=True),
                    now,
                    now,
                ),
            )
    conn.commit()
