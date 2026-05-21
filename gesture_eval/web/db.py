from __future__ import annotations

from pathlib import Path
from typing import Any
import hashlib
import json
import re
import sqlite3
import time
import uuid


COVERAGE_TARGET_USERS = 5
DEFAULT_COLLECTION_TARGET_COUNT = 10
CONSENT_VERSION = "collection-consent-v1"
DEFAULT_CONSENT_TEXT_ZH = (
    "我了解本流程会录制约 3 秒手部视频，数据会优先上传到研究服务器，"
    "同时保存在本机浏览器缓存中，并可导出 zip 备份交给研究员。"
)
DEFAULT_CONSENT_TEXT_EN = (
    "I understand this flow records about 3 seconds of hand video, tries to upload data to the research server, "
    "keeps a browser cache, and can export a zip backup for the researcher."
)
COLLECTION_CONFIG_KEY = "collection_config"
DEFAULT_COLLECTION_CONFIG = {
    "sampling_mode": "coverage_gap",
    "target_count": DEFAULT_COLLECTION_TARGET_COUNT,
    "coverage_target_users": COVERAGE_TARGET_USERS,
    "consent_text_zh": DEFAULT_CONSENT_TEXT_ZH,
    "consent_text_en": DEFAULT_CONSENT_TEXT_EN,
    "upload_timing": "final_review",
    "allowed_representations": ["original_video", "hand_crop_video", "landmarks_json"],
}
COLLECTION_UPLOAD_TIMINGS = {"per_record", "final_review"}
COLLECTION_REPRESENTATIONS = {"original_video", "hand_crop_video", "landmarks_json"}
MIN_COLLECTION_VIDEO_BYTES = 16
MIN_COLLECTION_DURATION_MS = 2500
MAX_COLLECTION_DURATION_MS = 4500
DEFAULT_QUESTIONNAIRE_SCHEMA_KEY = "default_questionnaire_schema_version"
DEFAULT_QUESTIONNAIRE_SCHEMA_VERSION = "2026-05-19-input-devices"


def connect(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS dataset_users (
            user_id TEXT PRIMARY KEY,
            display_name TEXT NOT NULL,
            source_note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS screenshots (
            screenshot_id TEXT PRIMARY KEY,
            screenshot_path TEXT NOT NULL,
            ui_categories TEXT NOT NULL DEFAULT '[]',
            person_categories TEXT NOT NULL DEFAULT '[]',
            core_intent TEXT NOT NULL DEFAULT '',
            system_os TEXT NOT NULL DEFAULT 'windows',
            collection_enabled INTEGER NOT NULL DEFAULT 0,
            screen_source TEXT NOT NULL DEFAULT 'manual',
            screen_generator_version TEXT,
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS gesture_records (
            record_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES dataset_users(user_id) ON DELETE CASCADE,
            screenshot_id TEXT NOT NULL REFERENCES screenshots(screenshot_id) ON DELETE CASCADE,
            video_path TEXT NOT NULL,
            self_gesture_description TEXT NOT NULL,
            self_intent_description TEXT NOT NULL,
            target_bbox_json TEXT NOT NULL DEFAULT '{}',
            video_metadata_json TEXT NOT NULL DEFAULT '{}',
            quality_flags_json TEXT NOT NULL DEFAULT '[]',
            hand_detected INTEGER NOT NULL DEFAULT 0,
            is_active INTEGER NOT NULL DEFAULT 1,
            replaced_by_record_id TEXT REFERENCES gesture_records(record_id) ON DELETE SET NULL,
            collection_session_id TEXT NOT NULL DEFAULT '',
            collection_item_id TEXT NOT NULL DEFAULT '',
            client_record_id TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_gesture_records_user ON gesture_records(user_id);
        CREATE INDEX IF NOT EXISTS idx_gesture_records_screenshot ON gesture_records(screenshot_id);

        CREATE TABLE IF NOT EXISTS collection_sessions (
            session_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES dataset_users(user_id) ON DELETE CASCADE,
            access_token TEXT NOT NULL DEFAULT '',
            sampling_mode TEXT NOT NULL,
            target_count INTEGER NOT NULL,
            status TEXT NOT NULL,
            consent_version TEXT NOT NULL DEFAULT '',
            consent_accepted INTEGER NOT NULL DEFAULT 0,
            consent_accepted_at TEXT,
            created_at TEXT NOT NULL,
            completed_at TEXT
        );

        CREATE TABLE IF NOT EXISTS collection_session_items (
            item_id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL REFERENCES collection_sessions(session_id) ON DELETE CASCADE,
            screenshot_id TEXT NOT NULL REFERENCES screenshots(screenshot_id) ON DELETE CASCADE,
            item_order INTEGER NOT NULL,
            status TEXT NOT NULL,
            record_id TEXT REFERENCES gesture_records(record_id) ON DELETE SET NULL,
            created_at TEXT NOT NULL,
            completed_at TEXT
        );

        CREATE TABLE IF NOT EXISTS participant_questionnaires (
            user_id TEXT PRIMARY KEY REFERENCES dataset_users(user_id) ON DELETE CASCADE,
            computer_use_frequency TEXT NOT NULL,
            vr_experience TEXT NOT NULL,
            gesture_device_experience TEXT NOT NULL,
            dominant_hand TEXT NOT NULL,
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS questionnaire_templates (
            template_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            status TEXT NOT NULL,
            language TEXT NOT NULL DEFAULT 'zh',
            description TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS questionnaire_questions (
            question_id TEXT PRIMARY KEY,
            template_id TEXT NOT NULL REFERENCES questionnaire_templates(template_id) ON DELETE CASCADE,
            key TEXT NOT NULL,
            type TEXT NOT NULL,
            label_zh TEXT NOT NULL,
            label_en TEXT NOT NULL,
            help_text TEXT NOT NULL DEFAULT '',
            required INTEGER NOT NULL DEFAULT 1,
            sort_order INTEGER NOT NULL DEFAULT 0,
            is_active INTEGER NOT NULL DEFAULT 1,
            included INTEGER NOT NULL DEFAULT 1,
            options_json TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS questionnaire_responses (
            response_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES dataset_users(user_id) ON DELETE CASCADE,
            template_id TEXT NOT NULL REFERENCES questionnaire_templates(template_id) ON DELETE RESTRICT,
            answers_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS cross_evaluation_tasks (
            task_id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL REFERENCES collection_sessions(session_id) ON DELETE CASCADE,
            evaluator_user_id TEXT NOT NULL REFERENCES dataset_users(user_id) ON DELETE CASCADE,
            source_record_id TEXT NOT NULL REFERENCES gesture_records(record_id) ON DELETE CASCADE,
            source_screenshot_id TEXT NOT NULL REFERENCES screenshots(screenshot_id) ON DELETE CASCADE,
            task_order INTEGER NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            completed_at TEXT
        );

        CREATE TABLE IF NOT EXISTS cross_evaluation_responses (
            response_id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL UNIQUE REFERENCES cross_evaluation_tasks(task_id) ON DELETE CASCADE,
            gesture_description TEXT NOT NULL DEFAULT '',
            intent_guess TEXT NOT NULL DEFAULT '',
            skipped INTEGER NOT NULL DEFAULT 0,
            client_metadata_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_collection_sessions_user ON collection_sessions(user_id);
        CREATE INDEX IF NOT EXISTS idx_collection_items_session ON collection_session_items(session_id, item_order);
        CREATE INDEX IF NOT EXISTS idx_questionnaire_questions_template ON questionnaire_questions(template_id, sort_order);
        CREATE INDEX IF NOT EXISTS idx_questionnaire_responses_user_template ON questionnaire_responses(user_id, template_id);
        CREATE INDEX IF NOT EXISTS idx_cross_eval_tasks_session ON cross_evaluation_tasks(session_id, task_order);
        CREATE INDEX IF NOT EXISTS idx_cross_eval_tasks_source ON cross_evaluation_tasks(source_record_id);

        CREATE TABLE IF NOT EXISTS evaluation_runs (
            run_id TEXT PRIMARY KEY,
            status TEXT NOT NULL,
            config_json TEXT NOT NULL,
            output_dir TEXT NOT NULL,
            summary_json TEXT,
            error TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            started_at TEXT,
            completed_at TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_evaluation_runs_created ON evaluation_runs(created_at DESC);

        CREATE TABLE IF NOT EXISTS app_settings (
            key TEXT PRIMARY KEY,
            value_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """
    )
    _ensure_column(conn, "screenshots", "core_intent", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(conn, "screenshots", "system_os", "TEXT NOT NULL DEFAULT 'windows'")
    _ensure_column(conn, "screenshots", "collection_enabled", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "collection_sessions", "access_token", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(conn, "collection_sessions", "consent_version", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(conn, "collection_sessions", "consent_accepted", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "collection_sessions", "consent_accepted_at", "TEXT")
    _ensure_column(conn, "gesture_records", "target_bbox_json", "TEXT NOT NULL DEFAULT '{}'")
    _ensure_column(conn, "gesture_records", "video_metadata_json", "TEXT NOT NULL DEFAULT '{}'")
    _ensure_column(conn, "gesture_records", "quality_flags_json", "TEXT NOT NULL DEFAULT '[]'")
    _ensure_column(conn, "gesture_records", "hand_detected", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "gesture_records", "is_active", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(conn, "gesture_records", "replaced_by_record_id", "TEXT REFERENCES gesture_records(record_id) ON DELETE SET NULL")
    _ensure_column(conn, "gesture_records", "collection_session_id", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(conn, "gesture_records", "collection_item_id", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(conn, "gesture_records", "client_record_id", "TEXT NOT NULL DEFAULT ''")
    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_gesture_records_collection_client
            ON gesture_records(collection_session_id, collection_item_id, client_record_id)
        """
    )
    _drop_column_if_exists(conn, "screenshots", "task_type")
    _ensure_column(conn, "questionnaire_questions", "included", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(conn, "questionnaire_templates", "language", "TEXT NOT NULL DEFAULT 'zh'")
    _ensure_default_questionnaire_template(conn)
    _migrate_legacy_questionnaires(conn)
    conn.commit()


def get_questionnaire(conn: sqlite3.Connection, user_id: str) -> dict[str, Any] | None:
    active_template = get_active_questionnaire_template(conn)
    if active_template:
        row = conn.execute(
            """
            SELECT
                r.response_id,
                r.user_id,
                r.template_id,
                r.answers_json,
                r.created_at,
                r.updated_at,
                u.display_name,
                t.name AS template_name
            FROM questionnaire_responses r
            JOIN dataset_users u ON u.user_id = r.user_id
            JOIN questionnaire_templates t ON t.template_id = r.template_id
            WHERE r.user_id = ? AND r.template_id = ?
            ORDER BY r.updated_at DESC, r.response_id DESC
            LIMIT 1
            """,
            (user_id, active_template["template_id"]),
        ).fetchone()
        if row:
            item = _row_dict(row)
            item["answers"] = _load_object(item.pop("answers_json"))
            return item
    row = conn.execute(
        """
        SELECT q.*, u.display_name
        FROM participant_questionnaires q
        JOIN dataset_users u ON u.user_id = q.user_id
        WHERE q.user_id = ?
        """,
        (user_id,),
    ).fetchone()
    return _row_dict(row) if row else None


def list_questionnaires_for_users(conn: sqlite3.Connection, user_ids: list[str]) -> dict[str, dict[str, Any] | None]:
    return {user_id: get_questionnaire(conn, user_id) for user_id in sorted(set(user_ids))}


def write_questionnaire_file(conn: sqlite3.Connection, user_id: str, output_dir: str | Path) -> dict[str, Any] | None:
    questionnaire = get_questionnaire(conn, user_id)
    if questionnaire is None:
        return None
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{_safe_filename(user_id)}.json"
    path.write_text(json.dumps(questionnaire, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return questionnaire


def snapshot_questionnaires(conn: sqlite3.Connection, user_ids: list[str], output_dir: str | Path) -> dict[str, dict[str, Any] | None]:
    questionnaires: dict[str, dict[str, Any] | None] = {}
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    for user_id in sorted(set(user_ids)):
        questionnaires[user_id] = write_questionnaire_file(conn, user_id, directory)
    return questionnaires


def list_questionnaire_templates(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT template_id
        FROM questionnaire_templates
        ORDER BY CASE status WHEN 'active' THEN 0 WHEN 'draft' THEN 1 ELSE 2 END, updated_at DESC, template_id DESC
        """
    ).fetchall()
    return [template for row in rows if (template := get_questionnaire_template(conn, str(row["template_id"])))]


def get_questionnaire_template(conn: sqlite3.Connection, template_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM questionnaire_templates WHERE template_id = ?", (template_id,)).fetchone()
    if row is None:
        return None
    item = _row_dict(row)
    item["questions"] = list_questionnaire_questions(conn, template_id)
    response_row = conn.execute(
        "SELECT COUNT(*) AS count FROM questionnaire_responses WHERE template_id = ?",
        (template_id,),
    ).fetchone()
    item["response_count"] = int(response_row["count"] or 0)
    return item


def get_active_questionnaire_template(conn: sqlite3.Connection) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT template_id
        FROM questionnaire_templates
        WHERE status = 'active'
        ORDER BY updated_at DESC, template_id DESC
        LIMIT 1
        """
    ).fetchone()
    if row is None:
        return None
    return get_questionnaire_template(conn, str(row["template_id"]))


def create_questionnaire_template(
    conn: sqlite3.Connection,
    *,
    name: str,
    description: str = "",
    language: str = "zh",
    status: str = "draft",
    template_id: str | None = None,
) -> str:
    new_id = template_id or _new_id("template")
    now = _now()
    conn.execute(
        """
        INSERT INTO questionnaire_templates (template_id, name, status, language, description, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (new_id, name.strip(), status, _normalize_questionnaire_language(language), description.strip(), now, now),
    )
    if status == "active":
        activate_questionnaire_template(conn, new_id)
    else:
        conn.commit()
    return new_id


def update_questionnaire_template(
    conn: sqlite3.Connection,
    *,
    template_id: str,
    name: str,
    description: str = "",
    language: str = "zh",
) -> None:
    conn.execute(
        """
        UPDATE questionnaire_templates
        SET name = ?, description = ?, language = ?, updated_at = ?
        WHERE template_id = ?
        """,
        (name.strip(), description.strip(), _normalize_questionnaire_language(language), _now(), template_id),
    )
    conn.commit()


def activate_questionnaire_template(conn: sqlite3.Connection, template_id: str) -> None:
    now = _now()
    conn.execute("UPDATE questionnaire_templates SET status = 'archived', updated_at = ? WHERE status = 'active' AND template_id != ?", (now, template_id))
    conn.execute("UPDATE questionnaire_templates SET status = 'active', updated_at = ? WHERE template_id = ?", (now, template_id))
    conn.commit()


def delete_questionnaire_template(conn: sqlite3.Connection, template_id: str) -> str:
    row = conn.execute("SELECT COUNT(*) AS count FROM questionnaire_responses WHERE template_id = ?", (template_id,)).fetchone()
    if int(row["count"] or 0):
        conn.execute("UPDATE questionnaire_templates SET status = 'archived', updated_at = ? WHERE template_id = ?", (_now(), template_id))
        conn.commit()
        return "archived"
    conn.execute("DELETE FROM questionnaire_templates WHERE template_id = ?", (template_id,))
    conn.commit()
    return "deleted"


def list_questionnaire_questions(conn: sqlite3.Connection, template_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT *
        FROM questionnaire_questions
        WHERE template_id = ?
        ORDER BY sort_order ASC, question_id ASC
        """,
        (template_id,),
    ).fetchall()
    questions = [_row_dict(row) for row in rows]
    for item in questions:
        item["options"] = _load_list_object(item.pop("options_json"))
        item["required"] = bool(item.get("required"))
        item["is_active"] = bool(item.get("is_active"))
        item["included"] = bool(item.get("included", 1))
    return questions


def create_questionnaire_question(
    conn: sqlite3.Connection,
    *,
    template_id: str,
    key: str,
    type: str,
    label_zh: str,
    label_en: str,
    help_text: str = "",
    required: bool = True,
    sort_order: int = 0,
    is_active: bool = True,
    included: bool = True,
    options: list[dict[str, Any]] | None = None,
    question_id: str | None = None,
) -> str:
    new_id = question_id or _new_id("question")
    now = _now()
    conn.execute(
        """
        INSERT INTO questionnaire_questions (
            question_id, template_id, key, type, label_zh, label_en, help_text,
            required, sort_order, is_active, included, options_json, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            new_id,
            template_id,
            key.strip(),
            type,
            label_zh.strip(),
            label_en.strip(),
            help_text.strip(),
            1 if required else 0,
            sort_order,
            1 if is_active else 0,
            1 if included else 0,
            json.dumps(options or [], ensure_ascii=False),
            now,
            now,
        ),
    )
    conn.commit()
    return new_id


def update_questionnaire_question(
    conn: sqlite3.Connection,
    *,
    question_id: str,
    key: str,
    type: str,
    label_zh: str,
    label_en: str,
    help_text: str = "",
    required: bool = True,
    sort_order: int = 0,
    is_active: bool = True,
    included: bool = True,
    options: list[dict[str, Any]] | None = None,
) -> None:
    conn.execute(
        """
        UPDATE questionnaire_questions
        SET key = ?, type = ?, label_zh = ?, label_en = ?, help_text = ?,
            required = ?, sort_order = ?, is_active = ?, included = ?, options_json = ?, updated_at = ?
        WHERE question_id = ?
        """,
        (
            key.strip(),
            type,
            label_zh.strip(),
            label_en.strip(),
            help_text.strip(),
            1 if required else 0,
            sort_order,
            1 if is_active else 0,
            1 if included else 0,
            json.dumps(options or [], ensure_ascii=False),
            _now(),
            question_id,
        ),
    )
    conn.commit()


def set_question_included(conn: sqlite3.Connection, question_id: str, included: bool) -> None:
    conn.execute(
        "UPDATE questionnaire_questions SET included = ?, updated_at = ? WHERE question_id = ?",
        (1 if included else 0, _now(), question_id),
    )
    conn.commit()


def toggle_question_active(conn: sqlite3.Connection, question_id: str) -> None:
    conn.execute(
        """
        UPDATE questionnaire_questions
        SET is_active = CASE WHEN is_active THEN 0 ELSE 1 END, updated_at = ?
        WHERE question_id = ?
        """,
        (_now(), question_id),
    )
    conn.commit()


def delete_questionnaire_question(conn: sqlite3.Connection, question_id: str) -> None:
    conn.execute("DELETE FROM questionnaire_questions WHERE question_id = ?", (question_id,))
    conn.commit()


def list_questionnaire_responses(conn: sqlite3.Connection, *, user_id: str = "", template_id: str = "") -> list[dict[str, Any]]:
    filters = []
    params: list[Any] = []
    if user_id:
        filters.append("r.user_id = ?")
        params.append(user_id)
    if template_id:
        filters.append("r.template_id = ?")
        params.append(template_id)
    where = f"WHERE {' AND '.join(filters)}" if filters else ""
    rows = conn.execute(
        f"""
        SELECT r.*, u.display_name AS user_display_name, t.name AS template_name
        FROM questionnaire_responses r
        JOIN dataset_users u ON u.user_id = r.user_id
        JOIN questionnaire_templates t ON t.template_id = r.template_id
        {where}
        ORDER BY r.updated_at DESC, r.response_id DESC
        """,
        params,
    ).fetchall()
    items = [_row_dict(row) for row in rows]
    for item in items:
        item["answers"] = _load_object(item.pop("answers_json"))
    return items


def save_questionnaire_response(
    conn: sqlite3.Connection,
    *,
    user_id: str,
    template_id: str,
    answers: dict[str, Any],
) -> str:
    row = conn.execute(
        """
        SELECT response_id
        FROM questionnaire_responses
        WHERE user_id = ? AND template_id = ?
        ORDER BY updated_at DESC, response_id DESC
        LIMIT 1
        """,
        (user_id, template_id),
    ).fetchone()
    now = _now()
    if row:
        response_id = str(row["response_id"])
        conn.execute(
            """
            UPDATE questionnaire_responses
            SET answers_json = ?, updated_at = ?
            WHERE response_id = ?
            """,
            (json.dumps(answers, ensure_ascii=False, sort_keys=True), now, response_id),
        )
    else:
        response_id = _new_id("response")
        conn.execute(
            """
            INSERT INTO questionnaire_responses (response_id, user_id, template_id, answers_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (response_id, user_id, template_id, json.dumps(answers, ensure_ascii=False, sort_keys=True), now, now),
        )
    conn.commit()
    return response_id


def delete_questionnaire_response(conn: sqlite3.Connection, response_id: str) -> None:
    conn.execute("DELETE FROM questionnaire_responses WHERE response_id = ?", (response_id,))
    conn.commit()


def create_user(conn: sqlite3.Connection, display_name: str, source_note: str = "", user_id: str | None = None) -> str:
    new_id = user_id or _new_id("user")
    now = _now()
    conn.execute(
        """
        INSERT INTO dataset_users (user_id, display_name, source_note, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (new_id, display_name.strip(), source_note.strip(), now, now),
    )
    conn.commit()
    return new_id


def find_user_by_display_name(conn: sqlite3.Connection, display_name: str) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT
            u.*,
            COUNT(r.record_id) AS record_count,
            COUNT(DISTINCT r.screenshot_id) AS screenshot_count,
            CASE WHEN q.user_id IS NULL THEN 0 ELSE 1 END AS questionnaire_completed
        FROM dataset_users u
        LEFT JOIN gesture_records r ON r.user_id = u.user_id
        LEFT JOIN participant_questionnaires q ON q.user_id = u.user_id
        WHERE lower(u.display_name) = lower(?)
        GROUP BY u.user_id
        """,
        (display_name.strip(),),
    ).fetchone()
    return _row_dict(row) if row else None


def update_user(conn: sqlite3.Connection, user_id: str, display_name: str, source_note: str = "") -> None:
    conn.execute(
        """
        UPDATE dataset_users
        SET display_name = ?, source_note = ?, updated_at = ?
        WHERE user_id = ?
        """,
        (display_name.strip(), source_note.strip(), _now(), user_id),
    )
    conn.commit()


def delete_user(conn: sqlite3.Connection, user_id: str) -> None:
    conn.execute("DELETE FROM dataset_users WHERE user_id = ?", (user_id,))
    conn.commit()


def create_screenshot(
    conn: sqlite3.Connection,
    *,
    screenshot_path: str,
    ui_categories: list[str],
    person_categories: list[str],
    core_intent: str = "",
    system_os: str = "windows",
    collection_enabled: bool = False,
    screen_source: str = "manual",
    screen_generator_version: str | None = None,
    notes: str = "",
    screenshot_id: str | None = None,
) -> str:
    new_id = screenshot_id or _new_id("screen")
    now = _now()
    conn.execute(
        """
        INSERT INTO screenshots (
            screenshot_id, screenshot_path, ui_categories, person_categories,
            core_intent, system_os, collection_enabled, screen_source, screen_generator_version, notes, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            new_id,
            screenshot_path.strip(),
            _dump_list(ui_categories),
            _dump_list(person_categories),
            core_intent.strip(),
            _normalize_system_os(system_os),
            1 if collection_enabled else 0,
            screen_source.strip() or "manual",
            _empty_to_none(screen_generator_version),
            notes.strip(),
            now,
            now,
        ),
    )
    conn.commit()
    return new_id


def update_screenshot(
    conn: sqlite3.Connection,
    *,
    screenshot_id: str,
    screenshot_path: str,
    ui_categories: list[str],
    person_categories: list[str],
    core_intent: str = "",
    system_os: str = "windows",
    collection_enabled: bool = False,
    screen_source: str = "manual",
    screen_generator_version: str | None = None,
    notes: str = "",
) -> None:
    conn.execute(
        """
        UPDATE screenshots
        SET screenshot_path = ?, ui_categories = ?, person_categories = ?,
            core_intent = ?, system_os = ?, collection_enabled = ?, screen_source = ?, screen_generator_version = ?, notes = ?, updated_at = ?
        WHERE screenshot_id = ?
        """,
        (
            screenshot_path.strip(),
            _dump_list(ui_categories),
            _dump_list(person_categories),
            core_intent.strip(),
            _normalize_system_os(system_os),
            1 if collection_enabled else 0,
            screen_source.strip() or "manual",
            _empty_to_none(screen_generator_version),
            notes.strip(),
            _now(),
            screenshot_id,
        ),
    )
    conn.commit()


def delete_screenshot(conn: sqlite3.Connection, screenshot_id: str) -> None:
    conn.execute("DELETE FROM screenshots WHERE screenshot_id = ?", (screenshot_id,))
    conn.commit()


def create_gesture_record(
    conn: sqlite3.Connection,
    *,
    user_id: str,
    screenshot_id: str,
    video_path: str,
    self_gesture_description: str,
    self_intent_description: str,
    target_bbox: dict[str, Any] | None = None,
    video_metadata: dict[str, Any] | None = None,
    quality_flags: list[str] | None = None,
    hand_detected: bool = False,
    is_active: bool = True,
    replaced_by_record_id: str = "",
    collection_session_id: str = "",
    collection_item_id: str = "",
    client_record_id: str = "",
    notes: str = "",
    record_id: str | None = None,
) -> str:
    new_id = record_id or _new_id("record")
    now = _now()
    normalized_bbox = _normalize_bbox(target_bbox)
    normalized_metadata = dict(video_metadata or {})
    flags = compute_quality_flags(
        conn,
        user_id=user_id,
        screenshot_id=screenshot_id,
        video_path=video_path,
        self_gesture_description=self_gesture_description,
        self_intent_description=self_intent_description,
        target_bbox=normalized_bbox,
        video_metadata=normalized_metadata,
        hand_detected=hand_detected,
        is_active=is_active,
        replaced_by_record_id=replaced_by_record_id,
        extra_flags=quality_flags,
    )
    conn.execute(
        """
        INSERT INTO gesture_records (
            record_id, user_id, screenshot_id, video_path,
            self_gesture_description, self_intent_description,
            target_bbox_json, video_metadata_json, quality_flags_json,
            hand_detected, is_active, replaced_by_record_id,
            collection_session_id, collection_item_id, client_record_id,
            notes, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            new_id,
            user_id,
            screenshot_id,
            video_path.strip(),
            self_gesture_description.strip(),
            self_intent_description.strip(),
            _dump_object(normalized_bbox),
            _dump_object(normalized_metadata),
            _dump_list(flags),
            1 if hand_detected else 0,
            1 if is_active else 0,
            _empty_to_none(replaced_by_record_id),
            collection_session_id.strip(),
            collection_item_id.strip(),
            client_record_id.strip(),
            notes.strip(),
            now,
            now,
        ),
    )
    conn.commit()
    return new_id


def update_gesture_record(
    conn: sqlite3.Connection,
    *,
    record_id: str,
    user_id: str,
    screenshot_id: str,
    video_path: str,
    self_gesture_description: str,
    self_intent_description: str,
    target_bbox: dict[str, Any] | None = None,
    video_metadata: dict[str, Any] | None = None,
    quality_flags: list[str] | None = None,
    hand_detected: bool = False,
    is_active: bool = True,
    replaced_by_record_id: str = "",
    collection_session_id: str = "",
    collection_item_id: str = "",
    client_record_id: str = "",
    notes: str = "",
) -> None:
    normalized_bbox = _normalize_bbox(target_bbox)
    normalized_metadata = dict(video_metadata or {})
    flags = compute_quality_flags(
        conn,
        user_id=user_id,
        screenshot_id=screenshot_id,
        video_path=video_path,
        self_gesture_description=self_gesture_description,
        self_intent_description=self_intent_description,
        target_bbox=normalized_bbox,
        video_metadata=normalized_metadata,
        hand_detected=hand_detected,
        is_active=is_active,
        replaced_by_record_id=replaced_by_record_id,
        extra_flags=quality_flags,
        ignore_record_id=record_id,
    )
    conn.execute(
        """
        UPDATE gesture_records
        SET user_id = ?, screenshot_id = ?, video_path = ?,
            self_gesture_description = ?, self_intent_description = ?,
            target_bbox_json = ?, video_metadata_json = ?, quality_flags_json = ?,
            hand_detected = ?, is_active = ?, replaced_by_record_id = ?,
            collection_session_id = ?, collection_item_id = ?, client_record_id = ?,
            notes = ?, updated_at = ?
        WHERE record_id = ?
        """,
        (
            user_id,
            screenshot_id,
            video_path.strip(),
            self_gesture_description.strip(),
            self_intent_description.strip(),
            _dump_object(normalized_bbox),
            _dump_object(normalized_metadata),
            _dump_list(flags),
            1 if hand_detected else 0,
            1 if is_active else 0,
            _empty_to_none(replaced_by_record_id),
            collection_session_id.strip(),
            collection_item_id.strip(),
            client_record_id.strip(),
            notes.strip(),
            _now(),
            record_id,
        ),
    )
    conn.commit()


def delete_gesture_record(conn: sqlite3.Connection, record_id: str) -> None:
    conn.execute("DELETE FROM gesture_records WHERE record_id = ?", (record_id,))
    conn.commit()


def create_collection_session(
    conn: sqlite3.Connection,
    *,
    user_id: str,
    sampling_mode: str,
    target_count: int | str,
    published_only: bool = False,
    session_id: str | None = None,
    consent_version: str = "",
    consent_accepted: bool = False,
    consent_accepted_at: str = "",
) -> str:
    if sampling_mode not in {"random", "sequential", "coverage_gap"}:
        raise ValueError("sampling_mode must be random, sequential, or coverage_gap")
    screenshots = list_collectable_screenshots(conn) if published_only else list_screenshots(conn)
    if not screenshots:
        raise ValueError("no screenshots available for collection")
    if str(target_count).strip().lower() == "all":
        count = len(screenshots)
    else:
        count = max(1, min(int(target_count), len(screenshots)))
    new_id = session_id or _new_id("session")
    if sampling_mode == "random":
        selected = _select_random_screenshots(screenshots, count, shuffle_key=f"{new_id}:{user_id}:random")
    elif sampling_mode == "coverage_gap":
        selected = _select_coverage_gap_screenshots(
            conn,
            user_id=user_id,
            screenshots=screenshots,
            count=count,
            shuffle_key=f"{new_id}:{user_id}:coverage_gap",
        )
    else:
        selected = screenshots[:count]
    now = _now()
    access_token = _new_id("ct")
    conn.execute(
        """
        INSERT INTO collection_sessions (
            session_id, user_id, access_token, sampling_mode, target_count, status,
            consent_version, consent_accepted, consent_accepted_at, created_at
        )
        VALUES (?, ?, ?, ?, ?, 'active', ?, ?, ?, ?)
        """,
        (
            new_id,
            user_id,
            access_token,
            sampling_mode,
            count,
            consent_version.strip(),
            1 if consent_accepted else 0,
            consent_accepted_at.strip() or (now if consent_accepted else None),
            now,
        ),
    )
    for index, screenshot in enumerate(selected, start=1):
        conn.execute(
            """
            INSERT INTO collection_session_items (item_id, session_id, screenshot_id, item_order, status, created_at)
            VALUES (?, ?, ?, ?, 'pending', ?)
            """,
            (_new_id("item"), new_id, screenshot["screenshot_id"], index, now),
        )
    conn.commit()
    return new_id


def _next_collection_item_order(conn: sqlite3.Connection, session_id: str) -> int:
    row = conn.execute(
        "SELECT COALESCE(MAX(item_order), 0) + 1 AS next_order FROM collection_session_items WHERE session_id = ?",
        (session_id,),
    ).fetchone()
    return int(row["next_order"] or 1)


def _session_completed_count(conn: sqlite3.Connection, session_id: str) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS completed_count FROM collection_session_items WHERE session_id = ? AND status = 'completed'",
        (session_id,),
    ).fetchone()
    return int(row["completed_count"] or 0)


def _session_used_screenshot_ids(conn: sqlite3.Connection, session_id: str) -> set[str]:
    rows = conn.execute(
        "SELECT screenshot_id FROM collection_session_items WHERE session_id = ?",
        (session_id,),
    ).fetchall()
    return {str(row["screenshot_id"]) for row in rows}


def _append_replacement_collection_item(conn: sqlite3.Connection, session: dict[str, Any], now: str) -> dict[str, Any] | None:
    completed_count = _session_completed_count(conn, str(session["session_id"]))
    if completed_count >= int(session["target_count"] or 0):
        return None
    screenshots = list_collectable_screenshots(conn)
    used_ids = _session_used_screenshot_ids(conn, str(session["session_id"]))
    candidates = [item for item in screenshots if str(item["screenshot_id"]) not in used_ids]
    if not candidates:
        return None
    next_order = _next_collection_item_order(conn, str(session["session_id"]))
    shuffle_key = f"{session['session_id']}:{session['user_id']}:replacement:{next_order}"
    if str(session.get("sampling_mode") or "") == "coverage_gap":
        selected = _select_coverage_gap_screenshots(
            conn,
            user_id=str(session["user_id"]),
            screenshots=candidates,
            count=1,
            shuffle_key=shuffle_key,
        )
    elif str(session.get("sampling_mode") or "") == "random":
        selected = _select_random_screenshots(candidates, 1, shuffle_key=shuffle_key)
    else:
        selected = candidates[:1]
    if not selected:
        return None
    item_id = _new_id("item")
    conn.execute(
        """
        INSERT INTO collection_session_items (item_id, session_id, screenshot_id, item_order, status, created_at)
        VALUES (?, ?, ?, ?, 'pending', ?)
        """,
        (item_id, session["session_id"], selected[0]["screenshot_id"], next_order, now),
    )
    return get_collection_item(conn, str(session["session_id"]), item_id)


def get_collection_session(conn: sqlite3.Connection, session_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT s.*, u.display_name
        FROM collection_sessions s
        JOIN dataset_users u ON u.user_id = s.user_id
        WHERE s.session_id = ?
        """,
        (session_id,),
    ).fetchone()
    return _row_dict(row) if row else None


def get_current_collection_item(conn: sqlite3.Connection, session_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT
            i.*,
            s.screenshot_path, s.ui_categories, s.person_categories, s.collection_enabled,
            (SELECT COUNT(*) FROM collection_session_items WHERE session_id = i.session_id) AS total_count,
            (SELECT COUNT(*) FROM collection_session_items WHERE session_id = i.session_id AND status = 'completed') AS completed_count
        FROM collection_session_items i
        JOIN screenshots s ON s.screenshot_id = i.screenshot_id
        WHERE i.session_id = ? AND i.status = 'pending'
        ORDER BY i.item_order ASC
        LIMIT 1
        """,
        (session_id,),
    ).fetchone()
    if not row:
        return None
    item = _row_dict(row)
    _decode_screenshot_lists(item)
    return item


def get_collection_item(conn: sqlite3.Connection, session_id: str, item_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT
            i.*,
            s.screenshot_path, s.ui_categories, s.person_categories, s.collection_enabled,
            (SELECT COUNT(*) FROM collection_session_items WHERE session_id = i.session_id) AS total_count,
            (SELECT COUNT(*) FROM collection_session_items WHERE session_id = i.session_id AND status = 'completed') AS completed_count
        FROM collection_session_items i
        JOIN screenshots s ON s.screenshot_id = i.screenshot_id
        WHERE i.session_id = ? AND i.item_id = ?
        """,
        (session_id, item_id),
    ).fetchone()
    if not row:
        return None
    item = _row_dict(row)
    _decode_screenshot_lists(item)
    return item


def get_collection_progress(conn: sqlite3.Connection, session_id: str) -> dict[str, int]:
    row = conn.execute(
        """
        SELECT
            COUNT(*) AS total_count,
            SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed_count,
            SUM(CASE WHEN status = 'skipped' THEN 1 ELSE 0 END) AS skipped_count,
            SUM(CASE WHEN status = 'deferred' THEN 1 ELSE 0 END) AS deferred_count
        FROM collection_session_items
        WHERE session_id = ?
        """,
        (session_id,),
    ).fetchone()
    total = int(row["total_count"] or 0)
    completed = int(row["completed_count"] or 0)
    skipped = int(row["skipped_count"] or 0)
    deferred = int(row["deferred_count"] or 0)
    cross = conn.execute(
        """
        SELECT
            COUNT(*) AS total_count,
            SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending_count,
            SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed_count,
            SUM(CASE WHEN status = 'skipped' THEN 1 ELSE 0 END) AS skipped_count
        FROM cross_evaluation_tasks
        WHERE session_id = ?
        """,
        (session_id,),
    ).fetchone()
    return {
        "total_count": total,
        "completed_count": completed,
        "skipped_count": skipped,
        "deferred_count": deferred,
        "cross_evaluation_total_count": int(cross["total_count"] or 0),
        "cross_evaluation_pending_count": int(cross["pending_count"] or 0),
        "cross_evaluation_completed_count": int(cross["completed_count"] or 0),
        "cross_evaluation_skipped_count": int(cross["skipped_count"] or 0),
    }


def complete_collection_item(
    conn: sqlite3.Connection,
    *,
    session_id: str,
    item_id: str,
    video_path: str,
    self_gesture_description: str,
    self_intent_description: str,
    target_bbox: dict[str, Any] | None = None,
    video_metadata: dict[str, Any] | None = None,
    hand_detected: bool = False,
    client_record_id: str = "",
) -> str:
    session = get_collection_session(conn, session_id)
    if not session:
        raise ValueError("collection session not found")
    item = get_collection_item(conn, session_id, item_id)
    if not item:
        raise ValueError("collection item not found")
    existing = get_collection_record_by_client_record_id(
        conn,
        session_id=session_id,
        item_id=item_id,
        client_record_id=client_record_id,
    )
    if existing:
        if not str(item.get("record_id") or ""):
            _mark_collection_item_completed(conn, session_id=session_id, item_id=item_id, record_id=str(existing["record_id"]))
        return str(existing["record_id"])
    current = get_current_collection_item(conn, session_id)
    if current is None or str(current["item_id"]) != item_id:
        raise ValueError("collection item not found or already completed")
    record_id = create_gesture_record(
        conn,
        user_id=session["user_id"],
        screenshot_id=item["screenshot_id"],
        video_path=video_path,
        self_gesture_description=self_gesture_description,
        self_intent_description=self_intent_description,
        target_bbox=target_bbox,
        video_metadata=video_metadata,
        hand_detected=hand_detected,
        collection_session_id=session_id,
        collection_item_id=item_id,
        client_record_id=client_record_id,
        notes=f"collection_session={session_id}; item_id={item_id}",
    )
    _mark_collection_item_completed(conn, session_id=session_id, item_id=item_id, record_id=record_id)
    return record_id


def _mark_collection_item_completed(
    conn: sqlite3.Connection,
    *,
    session_id: str,
    item_id: str,
    record_id: str,
) -> None:
    now = _now()
    conn.execute(
        """
        UPDATE collection_session_items
        SET status = 'completed', record_id = ?, completed_at = COALESCE(completed_at, ?)
        WHERE session_id = ? AND item_id = ?
        """,
        (record_id, now, session_id, item_id),
    )
    if get_current_collection_item(conn, session_id) is None:
        conn.execute(
            """
            UPDATE collection_sessions
            SET status = 'completed', completed_at = COALESCE(completed_at, ?)
            WHERE session_id = ?
            """,
            (now, session_id),
        )
    conn.commit()


def defer_collection_item(
    conn: sqlite3.Connection,
    *,
    session_id: str,
    item_id: str,
) -> dict[str, Any]:
    session = get_collection_session(conn, session_id)
    if not session:
        raise ValueError("collection session not found")
    current = get_current_collection_item(conn, session_id)
    if current is None or str(current["item_id"]) != item_id:
        raise ValueError("collection item not found or already completed")
    now = _now()
    conn.execute(
        """
        UPDATE collection_session_items
        SET status = 'deferred', completed_at = ?
        WHERE session_id = ? AND item_id = ?
        """,
        (now, session_id, item_id),
    )
    if get_current_collection_item(conn, session_id) is None:
        conn.execute(
            """
            UPDATE collection_sessions
            SET status = 'completed', completed_at = ?
            WHERE session_id = ?
            """,
            (now, session_id),
        )
    conn.commit()
    return {"progress": get_collection_progress(conn, session_id)}


def stop_collection_session(conn: sqlite3.Connection, *, session_id: str) -> dict[str, Any]:
    session = get_collection_session(conn, session_id)
    if not session:
        raise ValueError("collection session not found")
    now = _now()
    conn.execute(
        """
        UPDATE collection_session_items
        SET status = 'skipped', completed_at = ?
        WHERE session_id = ? AND status = 'pending'
        """,
        (now, session_id),
    )
    conn.execute(
        """
        UPDATE collection_sessions
        SET status = 'completed', completed_at = COALESCE(completed_at, ?)
        WHERE session_id = ?
        """,
        (now, session_id),
    )
    conn.commit()
    return {"progress": get_collection_progress(conn, session_id)}


def skip_collection_item(
    conn: sqlite3.Connection,
    *,
    session_id: str,
    item_id: str,
) -> dict[str, Any]:
    session = get_collection_session(conn, session_id)
    if not session:
        raise ValueError("collection session not found")
    current = get_current_collection_item(conn, session_id)
    if current is None or str(current["item_id"]) != item_id:
        raise ValueError("collection item not found or already completed")
    now = _now()
    conn.execute(
        """
        UPDATE collection_session_items
        SET status = 'skipped', completed_at = ?
        WHERE item_id = ?
        """,
        (now, item_id),
    )
    replacement = _append_replacement_collection_item(conn, session, now)
    if replacement is None and get_current_collection_item(conn, session_id) is None:
        conn.execute(
            """
            UPDATE collection_sessions
            SET status = 'completed', completed_at = ?
            WHERE session_id = ?
            """,
            (now, session_id),
        )
    conn.commit()
    return {"next_item": replacement, "progress": get_collection_progress(conn, session_id)}


def retake_collection_item(
    conn: sqlite3.Connection,
    *,
    session_id: str,
    item_id: str,
    video_path: str,
    self_gesture_description: str,
    self_intent_description: str,
    target_bbox: dict[str, Any] | None = None,
    video_metadata: dict[str, Any] | None = None,
    hand_detected: bool = False,
    client_record_id: str = "",
) -> str:
    session = get_collection_session(conn, session_id)
    if not session:
        raise ValueError("collection session not found")
    item = conn.execute(
        """
        SELECT * FROM collection_session_items
        WHERE session_id = ? AND item_id = ?
        """,
        (session_id, item_id),
    ).fetchone()
    if not item:
        raise ValueError("collection item not found")
    existing = get_collection_record_by_client_record_id(
        conn,
        session_id=session_id,
        item_id=item_id,
        client_record_id=client_record_id,
    )
    if existing:
        return str(existing["record_id"])
    old_record_id = str(item["record_id"] or "")
    record_id = create_gesture_record(
        conn,
        user_id=session["user_id"],
        screenshot_id=item["screenshot_id"],
        video_path=video_path,
        self_gesture_description=self_gesture_description,
        self_intent_description=self_intent_description,
        target_bbox=target_bbox,
        video_metadata=video_metadata,
        hand_detected=hand_detected,
        collection_session_id=session_id,
        collection_item_id=item_id,
        client_record_id=client_record_id,
        notes=f"collection_session={session_id}; item_id={item_id}; retake_of={old_record_id}",
    )
    now = _now()
    if old_record_id:
        conn.execute(
            """
            UPDATE gesture_records
            SET is_active = 0, replaced_by_record_id = ?, quality_flags_json = ?, updated_at = ?
            WHERE record_id = ?
            """,
            (record_id, _dump_list(sorted(set(get_record_quality_flags(conn, old_record_id) + ["replaced"]))), now, old_record_id),
        )
    conn.execute(
        """
        UPDATE collection_session_items
        SET status = 'completed', record_id = ?, completed_at = ?
        WHERE item_id = ?
        """,
        (record_id, now, item_id),
    )
    conn.commit()
    refresh_record_quality_flags(conn, record_id)
    return record_id


def delete_collection_item_record(
    conn: sqlite3.Connection,
    *,
    session_id: str,
    item_id: str,
) -> dict[str, Any]:
    session = get_collection_session(conn, session_id)
    if not session:
        raise ValueError("collection session not found")
    item = get_collection_item(conn, session_id, item_id)
    if not item:
        raise ValueError("collection item not found")
    old_record_id = str(item.get("record_id") or "")
    now = _now()
    if not old_record_id:
        conn.execute(
            """
            UPDATE collection_session_items
            SET status = 'skipped', completed_at = COALESCE(completed_at, ?)
            WHERE session_id = ? AND item_id = ?
            """,
            (now, session_id, item_id),
        )
        conn.commit()
        return {"deleted_record_id": "", "already_deleted": True, "progress": get_collection_progress(conn, session_id)}
    flags = sorted(set(get_record_quality_flags(conn, old_record_id) + ["deleted_by_participant"]))
    conn.execute(
        """
        UPDATE gesture_records
        SET is_active = 0, quality_flags_json = ?, updated_at = ?
        WHERE record_id = ?
        """,
        (_dump_list(flags), now, old_record_id),
    )
    conn.execute(
        """
        UPDATE collection_session_items
        SET status = 'skipped', record_id = NULL, completed_at = COALESCE(completed_at, ?)
        WHERE session_id = ? AND item_id = ?
        """,
        (now, session_id, item_id),
    )
    conn.commit()
    return {"deleted_record_id": old_record_id, "already_deleted": False, "progress": get_collection_progress(conn, session_id)}


def list_cross_evaluation_source_candidates(conn: sqlite3.Connection, session_id: str) -> list[dict[str, Any]]:
    session = get_collection_session(conn, session_id)
    if not session:
        return []
    rows = conn.execute(
        """
        SELECT r.*, s.collection_enabled
        FROM gesture_records r
        JOIN screenshots s ON s.screenshot_id = r.screenshot_id
        WHERE r.is_active = 1
          AND r.user_id != ?
          AND COALESCE(json_extract(r.video_metadata_json, '$.representation'), 'original_video') != 'landmarks_json'
          AND NOT EXISTS (
              SELECT 1 FROM cross_evaluation_tasks t
              WHERE t.session_id = ? AND t.source_record_id = r.record_id
          )
        ORDER BY r.created_at ASC, r.record_id ASC
        """,
        (session["user_id"], session_id),
    ).fetchall()
    candidates = []
    for row in rows:
        record = _decode_record(row)
        if not Path(str(record.get("video_path") or "")).is_file():
            continue
        candidates.append(record)
    return candidates


def create_cross_evaluation_task(
    conn: sqlite3.Connection,
    *,
    session_id: str,
    evaluator_user_id: str,
    source_record_id: str,
    source_screenshot_id: str,
    task_id: str | None = None,
) -> str:
    new_id = task_id or _new_id("cross")
    now = _now()
    row = conn.execute(
        "SELECT COALESCE(MAX(task_order), 0) + 1 AS next_order FROM cross_evaluation_tasks WHERE session_id = ?",
        (session_id,),
    ).fetchone()
    conn.execute(
        """
        INSERT INTO cross_evaluation_tasks (
            task_id, session_id, evaluator_user_id, source_record_id, source_screenshot_id,
            task_order, status, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)
        """,
        (new_id, session_id, evaluator_user_id, source_record_id, source_screenshot_id, int(row["next_order"] or 1), now),
    )
    conn.commit()
    return new_id


def maybe_create_cross_evaluation_task(
    conn: sqlite3.Connection,
    *,
    session_id: str,
    interval: int,
    max_per_session: int,
) -> dict[str, Any] | None:
    session = get_collection_session(conn, session_id)
    if not session:
        return None
    interval = max(1, int(interval))
    max_per_session = max(1, int(max_per_session))
    progress = get_collection_progress(conn, session_id)
    completed_records = int(progress["completed_count"])
    existing_total = int(progress["cross_evaluation_total_count"])
    pending = get_current_cross_evaluation_task(conn, session_id)
    if pending:
        return pending
    if existing_total >= max_per_session or completed_records <= 0:
        return None
    expected_total = min(max_per_session, completed_records // interval)
    if existing_total >= expected_total:
        return None
    candidates = list_cross_evaluation_source_candidates(conn, session_id)
    if not candidates:
        return None
    source = candidates[0]
    task_id = create_cross_evaluation_task(
        conn,
        session_id=session_id,
        evaluator_user_id=str(session["user_id"]),
        source_record_id=str(source["record_id"]),
        source_screenshot_id=str(source["screenshot_id"]),
    )
    return get_cross_evaluation_task(conn, session_id=session_id, task_id=task_id)


def get_current_cross_evaluation_task(conn: sqlite3.Connection, session_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT t.*, r.video_path, r.video_metadata_json, s.collection_enabled
        FROM cross_evaluation_tasks t
        JOIN gesture_records r ON r.record_id = t.source_record_id
        JOIN screenshots s ON s.screenshot_id = t.source_screenshot_id
        WHERE t.session_id = ? AND t.status = 'pending'
        ORDER BY t.task_order ASC
        LIMIT 1
        """,
        (session_id,),
    ).fetchone()
    return _decode_cross_evaluation_task(row) if row else None


def get_cross_evaluation_task(conn: sqlite3.Connection, *, session_id: str, task_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT t.*, r.video_path, r.video_metadata_json, s.collection_enabled
        FROM cross_evaluation_tasks t
        JOIN gesture_records r ON r.record_id = t.source_record_id
        JOIN screenshots s ON s.screenshot_id = t.source_screenshot_id
        WHERE t.session_id = ? AND t.task_id = ?
        """,
        (session_id, task_id),
    ).fetchone()
    return _decode_cross_evaluation_task(row) if row else None


def submit_cross_evaluation_response(
    conn: sqlite3.Connection,
    *,
    task_id: str,
    gesture_description: str,
    intent_guess: str,
    client_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    task = _get_cross_evaluation_task_by_id(conn, task_id)
    if not task:
        raise ValueError("cross evaluation task not found")
    if str(task.get("status")) != "pending":
        existing = get_cross_evaluation_response(conn, task_id)
        if existing:
            return existing
        raise ValueError("cross evaluation task is not pending")
    now = _now()
    response_id = _new_id("cross_resp")
    conn.execute(
        """
        INSERT INTO cross_evaluation_responses (
            response_id, task_id, gesture_description, intent_guess, skipped,
            client_metadata_json, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, 0, ?, ?, ?)
        """,
        (
            response_id,
            task_id,
            gesture_description.strip(),
            intent_guess.strip(),
            _dump_object(dict(client_metadata or {})),
            now,
            now,
        ),
    )
    conn.execute(
        "UPDATE cross_evaluation_tasks SET status = 'completed', completed_at = ? WHERE task_id = ?",
        (now, task_id),
    )
    conn.commit()
    return get_cross_evaluation_response(conn, task_id) or {}


def skip_cross_evaluation_task(conn: sqlite3.Connection, *, task_id: str) -> dict[str, Any]:
    task = _get_cross_evaluation_task_by_id(conn, task_id)
    if not task:
        raise ValueError("cross evaluation task not found")
    if str(task.get("status")) != "pending":
        existing = get_cross_evaluation_response(conn, task_id)
        if existing:
            return existing
        raise ValueError("cross evaluation task is not pending")
    now = _now()
    response_id = _new_id("cross_resp")
    conn.execute(
        """
        INSERT INTO cross_evaluation_responses (
            response_id, task_id, gesture_description, intent_guess, skipped,
            client_metadata_json, created_at, updated_at
        )
        VALUES (?, ?, '', '', 1, '{}', ?, ?)
        """,
        (response_id, task_id, now, now),
    )
    conn.execute(
        "UPDATE cross_evaluation_tasks SET status = 'skipped', completed_at = ? WHERE task_id = ?",
        (now, task_id),
    )
    conn.commit()
    return get_cross_evaluation_response(conn, task_id) or {}


def get_cross_evaluation_response(conn: sqlite3.Connection, task_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT r.*, t.session_id, t.evaluator_user_id, t.source_record_id, t.source_screenshot_id, t.task_order, t.status
        FROM cross_evaluation_responses r
        JOIN cross_evaluation_tasks t ON t.task_id = r.task_id
        WHERE r.task_id = ?
        """,
        (task_id,),
    ).fetchone()
    return _decode_cross_evaluation_response(row) if row else None


def list_cross_evaluations_for_session(conn: sqlite3.Connection, session_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT
            t.*,
            r.response_id,
            r.gesture_description,
            r.intent_guess,
            r.skipped,
            r.client_metadata_json,
            r.created_at AS response_created_at,
            r.updated_at AS response_updated_at
        FROM cross_evaluation_tasks t
        LEFT JOIN cross_evaluation_responses r ON r.task_id = t.task_id
        WHERE t.session_id = ?
        ORDER BY t.task_order ASC
        """,
        (session_id,),
    ).fetchall()
    return [_decode_cross_evaluation_join(row) for row in rows]


def list_cross_evaluations_for_record(conn: sqlite3.Connection, record_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT
            t.*,
            r.response_id,
            r.gesture_description,
            r.intent_guess,
            r.skipped,
            r.client_metadata_json,
            r.created_at AS response_created_at,
            r.updated_at AS response_updated_at
        FROM cross_evaluation_tasks t
        LEFT JOIN cross_evaluation_responses r ON r.task_id = t.task_id
        WHERE t.source_record_id = ?
        ORDER BY t.created_at DESC, t.task_order DESC
        """,
        (record_id,),
    ).fetchall()
    return [_decode_cross_evaluation_join(row) for row in rows]


def cross_evaluation_record_assigned_to_session(conn: sqlite3.Connection, *, session_id: str, record_id: str) -> bool:
    row = conn.execute(
        """
        SELECT 1
        FROM cross_evaluation_tasks
        WHERE session_id = ? AND source_record_id = ?
        LIMIT 1
        """,
        (session_id, record_id),
    ).fetchone()
    return row is not None


def _get_cross_evaluation_task_by_id(conn: sqlite3.Connection, task_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM cross_evaluation_tasks WHERE task_id = ?", (task_id,)).fetchone()
    return _row_dict(row) if row else None


def questionnaire_exists(conn: sqlite3.Connection, user_id: str) -> bool:
    active_template = get_active_questionnaire_template(conn)
    if active_template is not None:
        row = conn.execute(
            "SELECT 1 FROM questionnaire_responses WHERE user_id = ? AND template_id = ?",
            (user_id, active_template["template_id"]),
        ).fetchone()
        if row is not None:
            return True
    row = conn.execute("SELECT 1 FROM participant_questionnaires WHERE user_id = ?", (user_id,)).fetchone()
    return row is not None


def save_questionnaire(
    conn: sqlite3.Connection,
    *,
    user_id: str,
    computer_use_frequency: str,
    vr_experience: str,
    gesture_device_experience: str,
    dominant_hand: str,
    notes: str = "",
) -> None:
    save_questionnaire_response(
        conn,
        user_id=user_id,
        template_id=_default_template_id(),
        answers={
            "computer_use_frequency": computer_use_frequency.strip(),
            "vr_experience": vr_experience.strip(),
            "gesture_device_experience": gesture_device_experience.strip(),
            "dominant_hand": dominant_hand.strip(),
            "notes": notes.strip(),
        },
    )
    now = _now()
    conn.execute(
        """
        INSERT INTO participant_questionnaires (
            user_id, computer_use_frequency, vr_experience, gesture_device_experience,
            dominant_hand, notes, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            computer_use_frequency = excluded.computer_use_frequency,
            vr_experience = excluded.vr_experience,
            gesture_device_experience = excluded.gesture_device_experience,
            dominant_hand = excluded.dominant_hand,
            notes = excluded.notes,
            updated_at = excluded.updated_at
        """,
        (
            user_id,
            computer_use_frequency.strip(),
            vr_experience.strip(),
            gesture_device_experience.strip(),
            dominant_hand.strip(),
            notes.strip(),
            now,
            now,
        ),
    )
    conn.commit()
    write_questionnaire_file(conn, user_id, _questionnaire_dir(conn))


def list_user_summaries(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT
            u.*,
            COUNT(r.record_id) AS record_count,
            COUNT(DISTINCT r.screenshot_id) AS screenshot_count,
            (SELECT COUNT(*) FROM questionnaire_responses qr WHERE qr.user_id = u.user_id) AS response_count
        FROM dataset_users u
        LEFT JOIN gesture_records r ON r.user_id = u.user_id
        GROUP BY u.user_id
        ORDER BY u.created_at DESC, u.user_id DESC
        """
    ).fetchall()
    return [_row_dict(row) for row in rows]


def list_screenshots(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT
            s.*,
            COUNT(CASE WHEN r.is_active = 1 THEN r.record_id END) AS record_count,
            COUNT(CASE WHEN r.is_active = 0 THEN r.record_id END) AS replaced_record_count,
            COUNT(DISTINCT CASE WHEN r.is_active = 1 THEN r.user_id END) AS active_user_count
        FROM screenshots s
        LEFT JOIN gesture_records r ON r.screenshot_id = s.screenshot_id
        GROUP BY s.screenshot_id
        ORDER BY s.created_at DESC, s.screenshot_id DESC
        """
    ).fetchall()
    screenshots = [_row_dict(row) for row in rows]
    for item in screenshots:
        _decode_screenshot_lists(item)
    return screenshots


def list_collectable_screenshots(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [item for item in list_screenshots(conn) if int(item.get("collection_enabled", 0))]


def list_records(
    conn: sqlite3.Connection,
    *,
    user_id: str = "",
    screenshot_id: str = "",
    system_os: str = "",
    query: str = "",
    limit: int | None = None,
) -> list[dict[str, Any]]:
    filters = []
    params: list[Any] = []
    if user_id:
        filters.append("r.user_id = ?")
        params.append(user_id)
    if screenshot_id:
        filters.append("r.screenshot_id = ?")
        params.append(screenshot_id)
    if system_os:
        filters.append("s.system_os = ?")
        params.append(_normalize_system_os(system_os))
    if query:
        like = f"%{query.strip()}%"
        filters.append(
            """
            (
                r.record_id LIKE ? OR r.screenshot_id LIKE ? OR r.self_gesture_description LIKE ?
                OR r.self_intent_description LIKE ? OR r.notes LIKE ? OR u.display_name LIKE ?
            )
            """
        )
        params.extend([like, like, like, like, like, like])
    where = f"WHERE {' AND '.join(filters)}" if filters else ""
    limit_clause = ""
    if limit is not None:
        limit_clause = "LIMIT ?"
        params.append(max(0, int(limit)))
    rows = conn.execute(
        f"""
        SELECT r.*, u.display_name, s.screenshot_path, s.system_os
        FROM gesture_records r
        JOIN dataset_users u ON u.user_id = r.user_id
        JOIN screenshots s ON s.screenshot_id = r.screenshot_id
        {where}
        ORDER BY r.created_at DESC, r.record_id DESC
        {limit_clause}
        """,
        params,
    ).fetchall()
    return [_decode_record(row) for row in rows]


def get_user(conn: sqlite3.Connection, user_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT
            u.*,
            CASE WHEN q.user_id IS NULL THEN 0 ELSE 1 END AS questionnaire_completed,
            (SELECT COUNT(*) FROM questionnaire_responses qr WHERE qr.user_id = u.user_id) AS response_count
        FROM dataset_users u
        LEFT JOIN participant_questionnaires q ON q.user_id = u.user_id
        WHERE u.user_id = ?
        """,
        (user_id,),
    ).fetchone()
    return _row_dict(row) if row else None


def get_screenshot(conn: sqlite3.Connection, screenshot_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM screenshots WHERE screenshot_id = ?", (screenshot_id,)).fetchone()
    if not row:
        return None
    item = _row_dict(row)
    _decode_screenshot_lists(item)
    return item


def get_record(conn: sqlite3.Connection, record_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM gesture_records WHERE record_id = ?", (record_id,)).fetchone()
    return _decode_record(row) if row else None


def get_collection_record_by_client_record_id(
    conn: sqlite3.Connection,
    *,
    session_id: str,
    item_id: str,
    client_record_id: str,
) -> dict[str, Any] | None:
    client_id = client_record_id.strip()
    if not client_id:
        return None
    row = conn.execute(
        """
        SELECT *
        FROM gesture_records
        WHERE collection_session_id = ?
          AND collection_item_id = ?
          AND client_record_id = ?
        ORDER BY created_at ASC, record_id ASC
        LIMIT 1
        """,
        (session_id, item_id, client_id),
    ).fetchone()
    return _decode_record(row) if row else None


def list_user_records_grouped(conn: sqlite3.Connection, user_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT
            r.*,
            s.screenshot_path,
            s.ui_categories,
            s.person_categories,
            s.core_intent,
            s.system_os,
            s.collection_enabled,
            s.screen_source,
            s.screen_generator_version,
            s.notes AS screenshot_notes
        FROM gesture_records r
        JOIN screenshots s ON s.screenshot_id = r.screenshot_id
        WHERE r.user_id = ?
        ORDER BY s.screenshot_id, r.created_at DESC
        """,
        (user_id,),
    ).fetchall()
    groups: dict[str, dict[str, Any]] = {}
    for row in rows:
        item = _row_dict(row)
        group = groups.setdefault(
            item["screenshot_id"],
            {
                "screenshot_id": item["screenshot_id"],
                "screenshot_path": item["screenshot_path"],
                "ui_categories": _load_list(item["ui_categories"]),
                "person_categories": _load_list(item["person_categories"]),
                "core_intent": item["core_intent"],
                "system_os": item["system_os"],
                "collection_enabled": item["collection_enabled"],
                "screen_source": item["screen_source"],
                "screen_generator_version": item["screen_generator_version"],
                "notes": item["screenshot_notes"],
                "records": [],
            },
        )
        group["records"].append(_decode_record(item))
    return list(groups.values())


def list_screenshot_records(conn: sqlite3.Connection, screenshot_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT r.*, u.display_name
        FROM gesture_records r
        JOIN dataset_users u ON u.user_id = r.user_id
        WHERE r.screenshot_id = ?
        ORDER BY u.display_name, r.created_at DESC
        """,
        (screenshot_id,),
    ).fetchall()
    return [_decode_record(row) for row in rows]


def list_record_ids_for_screenshots(conn: sqlite3.Connection, screenshot_ids: list[str]) -> list[str]:
    ids = [screenshot_id for screenshot_id in screenshot_ids if screenshot_id]
    if not ids:
        return []
    placeholders = ", ".join("?" for _ in ids)
    rows = conn.execute(
        f"""
        SELECT record_id
        FROM gesture_records
        WHERE screenshot_id IN ({placeholders}) AND is_active = 1
        ORDER BY created_at, record_id
        """,
        ids,
    ).fetchall()
    return [str(row["record_id"]) for row in rows]


def export_jsonl(conn: sqlite3.Connection, output_path: str | Path, record_ids: list[str] | None = None) -> int:
    filters = "WHERE r.is_active = 1 AND COALESCE(json_extract(r.video_metadata_json, '$.representation'), 'original_video') != 'landmarks_json'"
    params: list[Any] = []
    if record_ids:
        placeholders = ", ".join("?" for _ in record_ids)
        filters = f"WHERE r.is_active = 1 AND r.record_id IN ({placeholders}) AND COALESCE(json_extract(r.video_metadata_json, '$.representation'), 'original_video') != 'landmarks_json'"
        params.extend(record_ids)
    rows = conn.execute(
        f"""
        SELECT
            r.record_id, r.user_id, r.screenshot_id, r.video_path,
            r.self_gesture_description, r.self_intent_description,
            r.target_bbox_json, r.video_metadata_json, r.quality_flags_json,
            r.collection_session_id, r.collection_item_id,
            s.screenshot_path, s.ui_categories, s.person_categories,
            s.core_intent, s.system_os, s.screen_source, s.screen_generator_version
        FROM gesture_records r
        JOIN screenshots s ON s.screenshot_id = r.screenshot_id
        {filters}
        ORDER BY r.created_at, r.record_id
        """,
        params,
    ).fetchall()
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            item = _row_dict(row)
            payload = {
                "sample_id": item["record_id"],
                "video_path": _export_media_path(item["video_path"]),
                "screenshot_path": _export_media_path(item["screenshot_path"]),
                "ui_categories": [],
                "person_categories": [],
                "gesture_possible": True,
                "screen_source": item["screen_source"],
                "screen_generator_version": item["screen_generator_version"],
                "ground_truth_gesture_description": item["self_gesture_description"],
                "ground_truth_intent": item["self_intent_description"],
                "metadata": {
                    "user_id": item["user_id"],
                    "screenshot_id": item["screenshot_id"],
                    "record_id": item["record_id"],
                    "core_intent": item["core_intent"],
                    "system_os": item["system_os"],
                    "target_bbox": _load_object(item["target_bbox_json"]),
                    "video_metadata": _load_object(item["video_metadata_json"]),
                    "quality_flags": _load_list(item["quality_flags_json"]),
                    "collection_session_id": item["collection_session_id"],
                    "collection_item_id": item["collection_item_id"],
                },
            }
            handle.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")
            count += 1
    return count


def evaluation_sample_details(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT
            r.record_id, r.user_id, r.screenshot_id, r.video_path,
            r.self_gesture_description, r.self_intent_description,
            r.target_bbox_json, r.video_metadata_json, r.quality_flags_json,
            r.hand_detected, r.is_active, r.replaced_by_record_id,
            r.collection_session_id, r.collection_item_id, r.client_record_id,
            r.notes AS record_notes, r.created_at AS record_created_at, r.updated_at AS record_updated_at,
            u.display_name, u.source_note,
            s.screenshot_path, s.ui_categories, s.person_categories,
            s.core_intent, s.system_os, s.screen_source, s.screen_generator_version, s.notes AS screenshot_notes
        FROM gesture_records r
        JOIN dataset_users u ON u.user_id = r.user_id
        JOIN screenshots s ON s.screenshot_id = r.screenshot_id
        ORDER BY r.created_at, r.record_id
        """
    ).fetchall()
    details: dict[str, dict[str, Any]] = {}
    for row in rows:
        item = _row_dict(row)
        details[item["record_id"]] = {
            "record": {
                "record_id": item["record_id"],
                "video_path": item["video_path"],
                "self_gesture_description": item["self_gesture_description"],
                "self_intent_description": item["self_intent_description"],
                "target_bbox": _load_object(item["target_bbox_json"]),
                "video_metadata": _load_object(item["video_metadata_json"]),
                "quality_flags": _load_list(item["quality_flags_json"]),
                "hand_detected": bool(item["hand_detected"]),
                "is_active": bool(item["is_active"]),
                "replaced_by_record_id": item["replaced_by_record_id"],
                "collection_session_id": item["collection_session_id"],
                "collection_item_id": item["collection_item_id"],
                "client_record_id": item["client_record_id"],
                "notes": item["record_notes"],
                "created_at": item["record_created_at"],
                "updated_at": item["record_updated_at"],
            },
            "user": {
                "user_id": item["user_id"],
                "display_name": item["display_name"],
                "source_note": item["source_note"],
            },
            "screenshot": {
                "screenshot_id": item["screenshot_id"],
                "screenshot_path": item["screenshot_path"],
                "ui_categories": [],
                "person_categories": [],
                "core_intent": item["core_intent"],
                "system_os": item["system_os"],
                "screen_source": item["screen_source"],
                "screen_generator_version": item["screen_generator_version"],
                "notes": item["screenshot_notes"],
            },
        }
    return details


def count_gesture_records(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COUNT(*) AS count FROM gesture_records").fetchone()
    return int(row["count"] or 0)


def get_record_quality_flags(conn: sqlite3.Connection, record_id: str) -> list[str]:
    row = conn.execute("SELECT quality_flags_json FROM gesture_records WHERE record_id = ?", (record_id,)).fetchone()
    if row is None:
        return []
    return _load_list(row["quality_flags_json"])


def refresh_record_quality_flags(conn: sqlite3.Connection, record_id: str) -> list[str]:
    row = conn.execute("SELECT * FROM gesture_records WHERE record_id = ?", (record_id,)).fetchone()
    if row is None:
        return []
    item = _row_dict(row)
    flags = compute_quality_flags(
        conn,
        user_id=item["user_id"],
        screenshot_id=item["screenshot_id"],
        video_path=item["video_path"],
        self_gesture_description=item["self_gesture_description"],
        self_intent_description=item["self_intent_description"],
        target_bbox=_load_object(item["target_bbox_json"]),
        video_metadata=_load_object(item["video_metadata_json"]),
        hand_detected=bool(item["hand_detected"]),
        is_active=bool(item["is_active"]),
        replaced_by_record_id=str(item["replaced_by_record_id"] or ""),
        ignore_record_id=record_id,
    )
    conn.execute(
        "UPDATE gesture_records SET quality_flags_json = ?, updated_at = ? WHERE record_id = ?",
        (_dump_list(flags), _now(), record_id),
    )
    conn.commit()
    return flags


def compute_quality_flags(
    conn: sqlite3.Connection,
    *,
    user_id: str,
    screenshot_id: str,
    video_path: str,
    self_gesture_description: str,
    self_intent_description: str,
    target_bbox: dict[str, Any] | None,
    video_metadata: dict[str, Any] | None,
    hand_detected: bool,
    is_active: bool = True,
    replaced_by_record_id: str = "",
    extra_flags: list[str] | None = None,
    ignore_record_id: str = "",
) -> list[str]:
    flags: set[str] = {str(flag) for flag in (extra_flags or []) if str(flag)}
    path = Path(video_path)
    if not video_path or not path.is_file():
        flags.add("video_missing")
    elif path.stat().st_size < MIN_COLLECTION_VIDEO_BYTES:
        flags.add("video_too_small")
    metadata = video_metadata or {}
    file_size = _optional_float(metadata.get("file_size") or metadata.get("file_size_bytes"))
    duration_ms = _optional_float(metadata.get("duration_ms"))
    if file_size is not None and file_size < MIN_COLLECTION_VIDEO_BYTES:
        flags.add("video_too_small")
    if duration_ms is not None and (duration_ms < MIN_COLLECTION_DURATION_MS or duration_ms > MAX_COLLECTION_DURATION_MS):
        flags.add("duration_out_of_range")
    if not hand_detected:
        flags.add("hand_not_detected")
    if not _normalize_bbox(target_bbox):
        flags.add("bbox_missing")
    if not self_gesture_description.strip():
        flags.add("gesture_text_missing")
    if not self_intent_description.strip():
        flags.add("intent_text_missing")
    if not is_active or replaced_by_record_id:
        flags.add("replaced")
    if is_active and _has_duplicate_active_user_screenshot(conn, user_id, screenshot_id, ignore_record_id=ignore_record_id):
        flags.add("duplicate_user_screenshot")
    return sorted(flags)


def collection_analysis(conn: sqlite3.Connection, coverage_target: int = COVERAGE_TARGET_USERS) -> dict[str, Any]:
    screenshots = list_collectable_screenshots(conn)
    rows = conn.execute(
        """
        SELECT
            s.screenshot_id,
            COUNT(CASE WHEN r.is_active = 1 THEN r.record_id END) AS active_record_count,
            COUNT(DISTINCT CASE WHEN r.is_active = 1 THEN r.user_id END) AS active_user_count,
            COUNT(CASE WHEN r.is_active = 0 THEN r.record_id END) AS replaced_record_count,
            SUM(CASE WHEN r.quality_flags_json != '[]' AND r.quality_flags_json != '' THEN 1 ELSE 0 END) AS quality_warning_count
        FROM screenshots s
        LEFT JOIN gesture_records r ON r.screenshot_id = s.screenshot_id
        WHERE s.collection_enabled = 1
        GROUP BY s.screenshot_id
        """,
    ).fetchall()
    metrics_by_screen = {str(row["screenshot_id"]): _row_dict(row) for row in rows}
    items: list[dict[str, Any]] = []
    passed = 0
    total_gap = 0
    for screenshot in screenshots:
        metrics = metrics_by_screen.get(str(screenshot["screenshot_id"]), {})
        users = int(metrics.get("active_user_count") or 0)
        gap = max(0, coverage_target - users)
        if gap == 0:
            passed += 1
        total_gap += gap
        items.append(
            {
                **screenshot,
                "active_user_count": users,
                "active_record_count": int(metrics.get("active_record_count") or 0),
                "replaced_record_count": int(metrics.get("replaced_record_count") or 0),
                "quality_warning_count": int(metrics.get("quality_warning_count") or 0),
                "coverage_gap": gap,
                "coverage_target": coverage_target,
            }
        )
    totals = conn.execute(
        """
        SELECT
            COUNT(CASE WHEN is_active = 1 THEN record_id END) AS active_records,
            COUNT(CASE WHEN is_active = 0 THEN record_id END) AS replaced_records,
            SUM(CASE WHEN quality_flags_json != '[]' AND quality_flags_json != '' THEN 1 ELSE 0 END) AS quality_warning_records
        FROM gesture_records
        """
    ).fetchone()
    cross_totals = conn.execute(
        """
        SELECT
            COUNT(*) AS total_tasks,
            SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed_tasks,
            SUM(CASE WHEN status = 'skipped' THEN 1 ELSE 0 END) AS skipped_tasks
        FROM cross_evaluation_tasks
        """
    ).fetchone()
    cross_total = int(cross_totals["total_tasks"] or 0)
    cross_completed = int(cross_totals["completed_tasks"] or 0)
    cross_skipped = int(cross_totals["skipped_tasks"] or 0)
    return {
        "summary": {
            "coverage_target_users": coverage_target,
            "collectable_screenshots": len(screenshots),
            "covered_screenshots": passed,
            "coverage_gap_total": total_gap,
            "active_records": int(totals["active_records"] or 0),
            "replaced_records": int(totals["replaced_records"] or 0),
            "quality_warning_records": int(totals["quality_warning_records"] or 0),
            "questionnaire_responses": len(list_questionnaire_responses(conn)),
            "cross_evaluation_tasks": cross_total,
            "cross_evaluation_completed": cross_completed,
            "cross_evaluation_skipped": cross_skipped,
            "cross_evaluation_completion_rate": (cross_completed / cross_total) if cross_total else 0.0,
        },
        "screenshots": items,
    }


def collection_analysis_csv(conn: sqlite3.Connection, coverage_target: int = COVERAGE_TARGET_USERS) -> str:
    analysis = collection_analysis(conn, coverage_target)
    columns = [
        "screenshot_id",
        "system_os",
        "active_user_count",
        "active_record_count",
        "coverage_gap",
        "quality_warning_count",
        "replaced_record_count",
    ]
    lines = [",".join(columns)]
    for item in analysis["screenshots"]:
        lines.append(",".join(_csv_cell(item.get(column, "")) for column in columns))
    return "\n".join(lines) + "\n"


def get_collection_config(conn: sqlite3.Connection) -> dict[str, Any]:
    row = conn.execute(
        "SELECT value_json FROM app_settings WHERE key = ?",
        (COLLECTION_CONFIG_KEY,),
    ).fetchone()
    stored = _load_object(str(row["value_json"])) if row else {}
    return _normalize_collection_config(stored)


def update_collection_config(conn: sqlite3.Connection, values: dict[str, Any]) -> dict[str, Any]:
    current = get_collection_config(conn)
    updated = _normalize_collection_config({**current, **values})
    conn.execute(
        """
        INSERT INTO app_settings (key, value_json, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
        """,
        (COLLECTION_CONFIG_KEY, _dump_object(updated), _now()),
    )
    conn.commit()
    return updated


def create_evaluation_run(
    conn: sqlite3.Connection,
    *,
    config: dict[str, Any],
    output_dir: str | Path,
    run_id: str | None = None,
) -> str:
    new_id = run_id or _new_id("eval")
    now = _now()
    conn.execute(
        """
        INSERT INTO evaluation_runs (run_id, status, config_json, output_dir, created_at)
        VALUES (?, 'queued', ?, ?, ?)
        """,
        (new_id, json.dumps(config, ensure_ascii=False, sort_keys=True), str(output_dir), now),
    )
    conn.commit()
    return new_id


def update_evaluation_run(
    conn: sqlite3.Connection,
    *,
    run_id: str,
    status: str,
    summary: dict[str, Any] | None = None,
    error: str = "",
) -> None:
    now = _now()
    summary_json = None if summary is None else json.dumps(summary, ensure_ascii=False, sort_keys=True)
    if status == "running":
        conn.execute(
            """
            UPDATE evaluation_runs
            SET status = ?, started_at = COALESCE(started_at, ?), summary_json = ?, error = ?
            WHERE run_id = ?
            """,
            (status, now, summary_json, error, run_id),
        )
    elif status in {"completed", "failed"}:
        conn.execute(
            """
            UPDATE evaluation_runs
            SET status = ?, summary_json = ?, error = ?, completed_at = ?
            WHERE run_id = ?
            """,
            (status, summary_json, error, now, run_id),
        )
    else:
        conn.execute(
            """
            UPDATE evaluation_runs
            SET status = ?, summary_json = ?, error = ?
            WHERE run_id = ?
            """,
            (status, summary_json, error, run_id),
        )
    conn.commit()


def list_evaluation_runs(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT * FROM evaluation_runs
        ORDER BY created_at DESC, run_id DESC
        """
    ).fetchall()
    return [_decode_evaluation_run(row) for row in rows]


def get_evaluation_run(conn: sqlite3.Connection, run_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM evaluation_runs WHERE run_id = ?", (run_id,)).fetchone()
    return _decode_evaluation_run(row) if row else None


def parse_list_field(value: str) -> list[str]:
    return [part.strip() for part in value.replace("\n", ",").split(",") if part.strip()]


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    if column not in {row["name"] for row in rows}:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def _drop_column_if_exists(conn: sqlite3.Connection, table: str, column: str) -> None:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    if column in {row["name"] for row in rows}:
        conn.execute(f"ALTER TABLE {table} DROP COLUMN {column}")


def _normalize_system_os(value: str) -> str:
    normalized = value.strip().lower()
    if normalized not in {"mac", "windows"}:
        raise ValueError("system_os must be mac or windows")
    return normalized


def _normalize_questionnaire_language(value: str) -> str:
    normalized = value.strip().lower()
    if normalized not in {"zh", "en"}:
        raise ValueError("language must be zh or en")
    return normalized


def _normalize_collection_config(values: dict[str, Any]) -> dict[str, Any]:
    merged = {**DEFAULT_COLLECTION_CONFIG, **values}
    sampling_mode = str(merged.get("sampling_mode") or DEFAULT_COLLECTION_CONFIG["sampling_mode"]).strip().lower()
    if sampling_mode not in {"random", "sequential", "coverage_gap"}:
        sampling_mode = str(DEFAULT_COLLECTION_CONFIG["sampling_mode"])
    target_count = _bounded_int(merged.get("target_count"), DEFAULT_COLLECTION_TARGET_COUNT, minimum=1, maximum=100)
    coverage_target = _bounded_int(merged.get("coverage_target_users"), COVERAGE_TARGET_USERS, minimum=1, maximum=100)
    consent_text_zh = str(merged.get("consent_text_zh") or DEFAULT_CONSENT_TEXT_ZH).strip() or DEFAULT_CONSENT_TEXT_ZH
    consent_text_en = str(merged.get("consent_text_en") or DEFAULT_CONSENT_TEXT_EN).strip() or DEFAULT_CONSENT_TEXT_EN
    upload_timing = str(merged.get("upload_timing") or DEFAULT_COLLECTION_CONFIG["upload_timing"]).strip().lower()
    if upload_timing not in COLLECTION_UPLOAD_TIMINGS:
        upload_timing = str(DEFAULT_COLLECTION_CONFIG["upload_timing"])
    raw_representations = merged.get("allowed_representations")
    if isinstance(raw_representations, str):
        representation_values = [part.strip() for part in raw_representations.split(",")]
    elif isinstance(raw_representations, list):
        representation_values = [str(part).strip() for part in raw_representations]
    else:
        representation_values = []
    allowed_representations = []
    for value in representation_values:
        if value in COLLECTION_REPRESENTATIONS and value not in allowed_representations:
            allowed_representations.append(value)
    if not allowed_representations:
        allowed_representations = list(DEFAULT_COLLECTION_CONFIG["allowed_representations"])
    return {
        "sampling_mode": sampling_mode,
        "target_count": target_count,
        "coverage_target_users": coverage_target,
        "consent_text_zh": consent_text_zh,
        "consent_text_en": consent_text_en,
        "upload_timing": upload_timing,
        "allowed_representations": allowed_representations,
    }


def _bounded_int(value: Any, default: int, *, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    return max(minimum, min(maximum, parsed))


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _dump_list(values: list[str]) -> str:
    return json.dumps([value.strip() for value in values if value.strip()], ensure_ascii=False)


def _load_list(value: str) -> list[str]:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    return [str(item) for item in parsed if str(item)]


def _row_dict(row: sqlite3.Row) -> dict[str, Any]:
    return dict(row)


def _decode_screenshot_lists(item: dict[str, Any]) -> None:
    item["ui_categories"] = _load_list(item.get("ui_categories", "[]"))
    item["person_categories"] = _load_list(item.get("person_categories", "[]"))


def _decode_record(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    item = _row_dict(row) if isinstance(row, sqlite3.Row) else dict(row)
    item["target_bbox"] = _load_object(str(item.pop("target_bbox_json", "{}") or "{}"))
    item["video_metadata"] = _load_object(str(item.pop("video_metadata_json", "{}") or "{}"))
    item["quality_flags"] = _load_list(str(item.pop("quality_flags_json", "[]") or "[]"))
    item["hand_detected"] = bool(item.get("hand_detected", 0))
    item["is_active"] = bool(item.get("is_active", 1))
    return item


def _decode_cross_evaluation_task(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    item = _row_dict(row) if isinstance(row, sqlite3.Row) else dict(row)
    if "video_metadata_json" in item:
        item["source_video_metadata"] = _load_object(str(item.pop("video_metadata_json") or "{}"))
    if "collection_enabled" in item:
        item["collection_enabled"] = bool(item["collection_enabled"])
    return item


def _decode_cross_evaluation_response(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    item = _row_dict(row) if isinstance(row, sqlite3.Row) else dict(row)
    item["skipped"] = bool(item.get("skipped", 0))
    if "client_metadata_json" in item:
        item["client_metadata"] = _load_object(str(item.pop("client_metadata_json") or "{}"))
    return item


def _decode_cross_evaluation_join(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    item = _row_dict(row) if isinstance(row, sqlite3.Row) else dict(row)
    item["skipped"] = bool(item.get("skipped", 0))
    item["client_metadata"] = _load_object(str(item.pop("client_metadata_json", "{}") or "{}"))
    item["gesture_description"] = str(item.get("gesture_description") or "")
    item["intent_guess"] = str(item.get("intent_guess") or "")
    return item


def _decode_evaluation_run(row: sqlite3.Row) -> dict[str, Any]:
    item = _row_dict(row)
    item["config"] = _load_object(item.pop("config_json"))
    summary_json = item.pop("summary_json")
    item["summary"] = _load_object(summary_json) if summary_json else None
    return item


def _load_object(value: str) -> dict[str, Any]:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _dump_object(value: dict[str, Any]) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _load_list_object(value: str) -> list[dict[str, Any]]:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    return [item for item in parsed if isinstance(item, dict)]


def _empty_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _normalize_bbox(value: dict[str, Any] | None) -> dict[str, float]:
    if not isinstance(value, dict):
        return {}
    normalized: dict[str, float] = {}
    for key in ("x", "y", "width", "height"):
        number = _optional_float(value.get(key))
        if number is None:
            return {}
        normalized[key] = min(1.0, max(0.0, number))
    if normalized["width"] <= 0 or normalized["height"] <= 0:
        return {}
    return normalized


def _optional_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _has_duplicate_active_user_screenshot(
    conn: sqlite3.Connection,
    user_id: str,
    screenshot_id: str,
    *,
    ignore_record_id: str = "",
) -> bool:
    params: list[Any] = [user_id, screenshot_id]
    extra = ""
    if ignore_record_id:
        extra = "AND record_id != ?"
        params.append(ignore_record_id)
    row = conn.execute(
        f"""
        SELECT 1
        FROM gesture_records
        WHERE user_id = ? AND screenshot_id = ? AND is_active = 1 {extra}
        LIMIT 1
        """,
        params,
    ).fetchone()
    return row is not None


def _select_coverage_gap_screenshots(
    conn: sqlite3.Connection,
    *,
    user_id: str,
    screenshots: list[dict[str, Any]],
    count: int,
    shuffle_key: str = "",
) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT
            screenshot_id,
            COUNT(DISTINCT CASE WHEN is_active = 1 THEN user_id END) AS active_user_count,
            SUM(CASE WHEN is_active = 1 AND user_id = ? THEN 1 ELSE 0 END) AS user_active_count
        FROM gesture_records
        GROUP BY screenshot_id
        """,
        (user_id,),
    ).fetchall()
    stats = {str(row["screenshot_id"]): _row_dict(row) for row in rows}
    pending_rows = conn.execute(
        """
        SELECT i.screenshot_id, COUNT(*) AS pending_assignment_count
        FROM collection_session_items i
        JOIN collection_sessions s ON s.session_id = i.session_id
        WHERE i.status = 'pending' AND s.status = 'active'
        GROUP BY i.screenshot_id
        """
    ).fetchall()
    pending_assignments = {
        str(row["screenshot_id"]): int(row["pending_assignment_count"] or 0)
        for row in pending_rows
    }

    def sort_key(item: dict[str, Any], allow_user_repeat: bool) -> tuple[int, int, int, int, str, str]:
        stat = stats.get(str(item["screenshot_id"]), {})
        active_users = int(stat.get("active_user_count") or 0)
        user_count = int(stat.get("user_active_count") or 0)
        zero_coverage_penalty = 0 if active_users == 0 else 1
        user_penalty = 0 if active_users == 0 or not allow_user_repeat else user_count
        screenshot_id = str(item["screenshot_id"])
        pending_penalty = pending_assignments.get(screenshot_id, 0)
        return (
            zero_coverage_penalty,
            user_penalty,
            active_users,
            pending_penalty,
            _stable_shuffle_token(shuffle_key, screenshot_id),
            screenshot_id,
        )

    non_repeated = [
        item
        for item in screenshots
        if int(stats.get(str(item["screenshot_id"]), {}).get("user_active_count") or 0) == 0
    ]
    selected = sorted(non_repeated, key=lambda item: sort_key(item, False))[:count]
    if len(selected) < count:
        selected_ids = {item["screenshot_id"] for item in selected}
        remainder = [item for item in screenshots if item["screenshot_id"] not in selected_ids]
        selected.extend(sorted(remainder, key=lambda item: sort_key(item, True))[: count - len(selected)])
    return selected


def _select_random_screenshots(screenshots: list[dict[str, Any]], count: int, *, shuffle_key: str) -> list[dict[str, Any]]:
    return sorted(
        screenshots,
        key=lambda item: (_stable_shuffle_token(shuffle_key, str(item["screenshot_id"])), str(item["screenshot_id"])),
    )[:count]


def _stable_shuffle_token(shuffle_key: str, value: str) -> str:
    if not shuffle_key:
        return value
    return hashlib.sha256(f"{shuffle_key}:{value}".encode("utf-8")).hexdigest()


def _csv_cell(value: Any) -> str:
    text = str(value)
    if any(char in text for char in {",", "\"", "\n"}):
        return '"' + text.replace('"', '""') + '"'
    return text


def _export_media_path(value: str) -> str:
    path = Path(value)
    if path.exists():
        return str(path.resolve())
    return value


def _questionnaire_dir(conn: sqlite3.Connection) -> Path:
    return _db_directory(conn) / "questionnaires"


def _db_directory(conn: sqlite3.Connection) -> Path:
    row = conn.execute("PRAGMA database_list").fetchone()
    if row and row["file"]:
        return Path(str(row["file"])).resolve().parent
    return Path("data").resolve()


def _safe_filename(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", value)
    return cleaned.strip("._") or "item"


def _default_template_id() -> str:
    return "default_v1"


def _ensure_default_questionnaire_template(conn: sqlite3.Connection) -> None:
    existing = conn.execute("SELECT template_id FROM questionnaire_templates LIMIT 1").fetchone()
    if existing is not None:
        _sync_default_questionnaire_template(conn)
        return
    template_id = _default_template_id()
    create_questionnaire_template(
        conn,
        template_id=template_id,
        name=template_id,
        description="Migrated default participant questionnaire.",
        status="active",
    )
    for index, question in enumerate(_default_template_questions(), start=1):
        create_questionnaire_question(
            conn,
            template_id=template_id,
            key=str(question["key"]),
            type=str(question["type"]),
            label_zh=str(question["label_zh"]),
            label_en=str(question["label_en"]),
            help_text=str(question.get("help_text", "")),
            required=bool(question.get("required", True)),
            sort_order=index,
            is_active=bool(question.get("is_active", True)),
            options=list(question.get("options", [])),
        )
    _sync_default_questionnaire_template(conn)


def _sync_default_questionnaire_template(conn: sqlite3.Connection) -> None:
    row = conn.execute(
        "SELECT value_json FROM app_settings WHERE key = ?",
        (DEFAULT_QUESTIONNAIRE_SCHEMA_KEY,),
    ).fetchone()
    if row and _load_object(str(row["value_json"])).get("version") == DEFAULT_QUESTIONNAIRE_SCHEMA_VERSION:
        return
    template = get_questionnaire_template(conn, _default_template_id())
    if template is None:
        return
    existing_by_key = {str(question["key"]): question for question in template.get("questions", [])}
    for index, question in enumerate(_default_template_questions(), start=1):
        existing = existing_by_key.get(str(question["key"]))
        payload = {
            "key": str(question["key"]),
            "type": str(question["type"]),
            "label_zh": str(question["label_zh"]),
            "label_en": str(question["label_en"]),
            "help_text": str(question.get("help_text", "")),
            "required": bool(question.get("required", True)),
            "sort_order": index,
            "is_active": bool(question.get("is_active", True)),
            "included": bool(question.get("included", True)),
            "options": list(question.get("options", [])),
        }
        if existing:
            update_questionnaire_question(conn, question_id=str(existing["question_id"]), **payload)
        else:
            create_questionnaire_question(conn, template_id=_default_template_id(), **payload)
    conn.execute(
        """
        INSERT INTO app_settings (key, value_json, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
        """,
        (
            DEFAULT_QUESTIONNAIRE_SCHEMA_KEY,
            _dump_object({"version": DEFAULT_QUESTIONNAIRE_SCHEMA_VERSION}),
            _now(),
        ),
    )
    conn.commit()


def _migrate_legacy_questionnaires(conn: sqlite3.Connection) -> None:
    template_id = _default_template_id()
    rows = conn.execute(
        """
        SELECT q.*
        FROM participant_questionnaires q
        LEFT JOIN questionnaire_responses r
          ON r.user_id = q.user_id AND r.template_id = ?
        WHERE r.response_id IS NULL
        """,
        (template_id,),
    ).fetchall()
    for row in rows:
        save_questionnaire_response(
            conn,
            user_id=str(row["user_id"]),
            template_id=template_id,
            answers={
                "computer_use_frequency": row["computer_use_frequency"],
                "vr_experience": row["vr_experience"],
                "gesture_device_experience": row["gesture_device_experience"],
                "dominant_hand": row["dominant_hand"],
                "notes": row["notes"],
            },
        )


def _default_template_questions() -> list[dict[str, Any]]:
    return [
        {
            "key": "computer_use_frequency",
            "type": "single_choice",
            "label_zh": "计算机使用频率",
            "label_en": "Computer use frequency",
            "options": [
                {"value": "daily", "label_zh": "每天", "label_en": "Daily"},
                {"value": "weekly_1_3_days", "label_zh": "每周1-3天", "label_en": "1-3 days per week"},
                {"value": "weekly_4_6_days", "label_zh": "每周4-6天", "label_en": "4-6 days per week"},
                {"value": "monthly_few_times", "label_zh": "每个月的几次", "label_en": "A few times per month"},
            ],
        },
        {
            "key": "familiar_operating_system",
            "type": "single_choice",
            "label_zh": "更熟悉的操作系统",
            "label_en": "Most familiar operating system",
            "options": [
                {"value": "mac", "label_zh": "mac", "label_en": "mac"},
                {"value": "linux", "label_zh": "linux", "label_en": "linux"},
                {"value": "windows", "label_zh": "windows", "label_en": "windows"},
            ],
        },
        {
            "key": "touchscreen_mouse_frequency",
            "type": "single_choice",
            "label_zh": "触控屏和鼠标使用频率对比",
            "label_en": "Touchscreen and mouse use comparison",
            "options": [
                {"value": "mouse_only", "label_zh": "主要用鼠标", "label_en": "Mostly mouse"},
                {"value": "mouse_more", "label_zh": "鼠标更多", "label_en": "Mouse more often"},
                {"value": "balanced", "label_zh": "差不多", "label_en": "About the same"},
                {"value": "touchscreen_more", "label_zh": "触控屏更多", "label_en": "Touchscreen more often"},
                {"value": "touchscreen_only", "label_zh": "主要用触控屏", "label_en": "Mostly touchscreen"},
            ],
        },
        {
            "key": "vr_experience",
            "type": "single_choice",
            "label_zh": "VR 使用经验",
            "label_en": "VR experience",
            "options": [
                {"value": "none", "label_zh": "无经验", "label_en": "None"},
                {"value": "beginner", "label_zh": "初级", "label_en": "Beginner"},
                {"value": "intermediate", "label_zh": "中等", "label_en": "Intermediate"},
                {"value": "experienced", "label_zh": "经验丰富", "label_en": "Experienced"},
            ],
        },
        {
            "key": "gesture_device_experience",
            "type": "single_choice",
            "label_zh": "触屏或手势设备经验",
            "label_en": "Touch or gesture device experience",
            "options": [
                {"value": "none", "label_zh": "无经验", "label_en": "None"},
                {"value": "beginner", "label_zh": "初级", "label_en": "Beginner"},
                {"value": "intermediate", "label_zh": "中等", "label_en": "Intermediate"},
                {"value": "experienced", "label_zh": "经验丰富", "label_en": "Experienced"},
            ],
        },
        {
            "key": "dominant_hand",
            "type": "single_choice",
            "label_zh": "惯用手",
            "label_en": "Dominant hand",
            "options": [
                {"value": "right", "label_zh": "右手", "label_en": "Right"},
                {"value": "left", "label_zh": "左手", "label_en": "Left"},
                {"value": "both", "label_zh": "双手", "label_en": "Both"},
            ],
        },
        {
            "key": "notes",
            "type": "text",
            "label_zh": "备注",
            "label_en": "Notes",
            "required": False,
            "options": [],
        },
    ]
