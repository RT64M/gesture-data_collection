from pathlib import Path
from typing import Any
import io
import json
import os
import shutil
import unittest
import uuid
import zipfile
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from gesture_eval.models.base import ModelCallResult, timed_prediction_call
from gesture_eval.web import db
from gesture_eval.web.__main__ import status_background
import gesture_eval.web.app as web_app
from gesture_eval.web.app import create_app


class WebServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._env_overrides = {
            "GESTURE_ADMIN_PASSWORD": os.environ.get("GESTURE_ADMIN_PASSWORD"),
            "GESTURE_ADMIN_COOKIE_SECURE": os.environ.get("GESTURE_ADMIN_COOKIE_SECURE"),
            "GESTURE_CLOUDFLARE_LOCAL_URL": os.environ.get("GESTURE_CLOUDFLARE_LOCAL_URL"),
        }
        for key in self._env_overrides:
            os.environ.pop(key, None)
        self.root = Path(".tmp-tests") / f"web-api-{uuid.uuid4().hex}"
        self.root.mkdir(parents=True, exist_ok=False)
        self.db_path = self.root / "gesture_data.sqlite"
        self.empty_env_path = self.root / "empty.env"
        self.empty_env_path.write_text("", encoding="utf-8")
        self.screenshot_path = self.root / "screen.png"
        self.video_path = self.root / "gesture.mp4"
        self.screenshot_path.write_bytes(b"placeholder screenshot")
        self.video_path.write_bytes(b"placeholder video")
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            self.user_id = db.create_user(conn, "collector A")
            self.screenshot_id = db.create_screenshot(
                conn,
                screenshot_path=str(self.screenshot_path),
                ui_categories=["people_grid"],
                person_categories=["friend"],
                core_intent="select person card",
                collection_enabled=True,
            )
            self.hidden_screenshot_id = db.create_screenshot(
                conn,
                screenshot_path=str(self.screenshot_path),
                ui_categories=["people_grid"],
                person_categories=["friend"],
                core_intent="hidden target",
                collection_enabled=False,
            )
        finally:
            conn.close()
        self.client = TestClient(create_app(self.db_path, env_path=self.empty_env_path))

    def tearDown(self) -> None:
        self.client.close()
        for key, value in self._env_overrides.items():
            _restore_env(key, value)
        if self.root.exists():
            shutil.rmtree(self.root)

    def test_admin_password_protects_admin_and_evaluate_routes(self) -> None:
        previous = os.environ.get("GESTURE_ADMIN_PASSWORD")
        os.environ["GESTURE_ADMIN_PASSWORD"] = "research-pass"
        client = TestClient(create_app(self.db_path, env_path=self.empty_env_path))
        try:
            admin = client.get("/api/admin/dashboard")
            evaluate = client.get("/api/evaluate/runs")
            login_page = client.get("/admin", follow_redirects=False)
            bad_login = client.post("/api/admin/login", json={"password": "wrong"})
            login = client.post("/api/admin/login", json={"password": "research-pass"})
            after_login = client.get("/api/admin/dashboard")
            logout = client.post("/api/admin/logout")
            after_logout = client.get("/api/admin/dashboard")
        finally:
            client.close()
            _restore_env("GESTURE_ADMIN_PASSWORD", previous)

        self.assertEqual(admin.status_code, 401)
        self.assertEqual(evaluate.status_code, 401)
        self.assertEqual(login_page.status_code, 307)
        self.assertEqual(login_page.headers["location"], "/admin/login")
        self.assertEqual(bad_login.status_code, 401)
        self.assertEqual(login.status_code, 200)
        self.assertEqual(after_login.status_code, 200)
        self.assertEqual(logout.status_code, 200)
        self.assertEqual(after_logout.status_code, 401)

    def test_admin_password_can_load_from_env_file_and_secure_cookie_flag(self) -> None:
        previous_password = os.environ.get("GESTURE_ADMIN_PASSWORD")
        previous_secure = os.environ.get("GESTURE_ADMIN_COOKIE_SECURE")
        os.environ.pop("GESTURE_ADMIN_PASSWORD", None)
        os.environ.pop("GESTURE_ADMIN_COOKIE_SECURE", None)
        env_path = self.root / "gesture.env"
        env_path.write_text(
            "GESTURE_ADMIN_PASSWORD=file-pass\nGESTURE_ADMIN_COOKIE_SECURE=1\n",
            encoding="utf-8",
        )
        client = TestClient(create_app(self.db_path, env_path=env_path))
        try:
            protected = client.get("/api/admin/dashboard")
            login = client.post("/api/admin/login", json={"password": "file-pass"})
        finally:
            client.close()
            _restore_env("GESTURE_ADMIN_PASSWORD", previous_password)
            _restore_env("GESTURE_ADMIN_COOKIE_SECURE", previous_secure)

        self.assertEqual(protected.status_code, 401)
        self.assertEqual(login.status_code, 200)
        self.assertIn("Secure", login.headers["set-cookie"])

    def test_admin_routes_remain_open_when_password_is_not_configured(self) -> None:
        previous = os.environ.get("GESTURE_ADMIN_PASSWORD")
        os.environ.pop("GESTURE_ADMIN_PASSWORD", None)
        client = TestClient(create_app(self.db_path, env_path=self.empty_env_path))
        try:
            dashboard = client.get("/api/admin/dashboard")
            admin = client.get("/admin", follow_redirects=False)
        finally:
            client.close()
            _restore_env("GESTURE_ADMIN_PASSWORD", previous)

        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(admin.status_code, 200)

    def test_admin_media_rejects_paths_outside_database_root(self) -> None:
        outside = self.root.parent / f"outside-{uuid.uuid4().hex}.png"
        outside.write_bytes(b"outside")
        conn = db.connect(self.db_path)
        try:
            outside_id = db.create_screenshot(
                conn,
                screenshot_path=str(outside),
                ui_categories=[],
                person_categories=[],
                collection_enabled=True,
            )
        finally:
            conn.close()
        try:
            admin_media = self.client.get(f"/api/admin/media/screenshots/{outside_id}")
            collect_media = self.client.get(f"/api/collect/media/screenshots/{outside_id}")
        finally:
            outside.unlink(missing_ok=True)

        self.assertEqual(admin_media.status_code, 404)
        self.assertEqual(collect_media.status_code, 404)

    def test_media_routes_resolve_legacy_windows_media_paths_under_database_root(self) -> None:
        media_path = self.root / "media" / "screenshots" / "manual" / "legacy.png"
        media_path.parent.mkdir(parents=True, exist_ok=True)
        media_path.write_bytes(b"portable screenshot")
        conn = db.connect(self.db_path)
        try:
            screenshot_id = db.create_screenshot(
                conn,
                screenshot_path=r"E:\code\gesture-intention-data\data\media\screenshots\manual\legacy.png",
                ui_categories=[],
                person_categories=[],
                collection_enabled=True,
            )
        finally:
            conn.close()

        admin_media = self.client.get(f"/api/admin/media/screenshots/{screenshot_id}")
        collect_media = self.client.get(f"/api/collect/media/screenshots/{screenshot_id}")

        self.assertEqual(admin_media.status_code, 200)
        self.assertEqual(admin_media.content, b"portable screenshot")
        self.assertEqual(collect_media.status_code, 200)
        self.assertEqual(collect_media.content, b"portable screenshot")

    def test_root_redirects_and_spa_shells_render(self) -> None:
        response = self.client.get("/", follow_redirects=False)
        self.assertEqual(response.status_code, 307)
        self.assertEqual(response.headers["location"], "/admin")

        admin = self.client.get("/admin")
        collect = self.client.get("/collect")
        self.assertEqual(admin.status_code, 200)
        self.assertEqual(collect.status_code, 200)
        self.assertIn("Gesture Atlas", admin.text)
        self.assertIn("Gesture Atlas", collect.text)

    def test_provider_settings_are_saved_to_env_file_without_exposing_keys(self) -> None:
        env_path = self.root / ".env"
        env_path.write_text(
            "OTHER_SETTING=keep-me\n"
            "GEMINI_API_KEY=old-gemini\n"
            "GOOGLE_GEMINI_API_KEY=old-google-gemini\n"
            "GOOGLE_GEMINI_BASE_URL=https://third-party-gemini.example/v1beta\n"
            "OPENROUTER_API_KEY=old-openrouter\n"
            "OPENROUTER_BASE_URL=https://router-gateway.example/api/v1\n"
            "MULTIMODAL_API_KEY=old-shared\n",
            encoding="utf-8",
        )
        previous_openai = os.environ.get("OPENAI_API_KEY")
        previous_gemini = os.environ.get("GEMINI_API_KEY")
        previous_google_gemini = os.environ.get("GOOGLE_GEMINI_API_KEY")
        previous_google_gemini_base_url = os.environ.get("GOOGLE_GEMINI_BASE_URL")
        previous_openrouter = os.environ.get("OPENROUTER_API_KEY")
        previous_openrouter_base_url = os.environ.get("OPENROUTER_BASE_URL")
        previous_qwen = os.environ.get("QWEN_API_KEY")
        previous_deepseek = os.environ.get("DEEPSEEK_API_KEY")
        previous_shared = os.environ.get("MULTIMODAL_API_KEY")
        client = TestClient(create_app(self.db_path, env_path=env_path))
        try:
            before = client.get("/api/admin/provider-settings")
            saved = client.put(
                "/api/admin/provider-settings",
                json={
                    "openai_api_key": "new-openai-key",
                    "gemini_api_key": "new-gemini-key",
                    "google_gemini_api_key": "new-google-gemini-key",
                    "google_gemini_base_url": "https://new-gemini.example/v1beta",
                    "openrouter_api_key": "new-openrouter-key",
                    "openrouter_base_url": "https://new-openrouter.example/api/v1",
                    "qwen_api_key": "new-qwen-key",
                    "deepseek_api_key": "new-deepseek-key",
                    "shared_api_key": "new-shared-key",
                },
            )
            after_text = env_path.read_text(encoding="utf-8")
        finally:
            client.close()
            _restore_env("OPENAI_API_KEY", previous_openai)
            _restore_env("GEMINI_API_KEY", previous_gemini)
            _restore_env("GOOGLE_GEMINI_API_KEY", previous_google_gemini)
            _restore_env("GOOGLE_GEMINI_BASE_URL", previous_google_gemini_base_url)
            _restore_env("OPENROUTER_API_KEY", previous_openrouter)
            _restore_env("OPENROUTER_BASE_URL", previous_openrouter_base_url)
            _restore_env("QWEN_API_KEY", previous_qwen)
            _restore_env("DEEPSEEK_API_KEY", previous_deepseek)
            _restore_env("MULTIMODAL_API_KEY", previous_shared)

        self.assertEqual(before.status_code, 200)
        self.assertTrue(before.json()["providers"]["gemini"]["is_configured"])
        self.assertTrue(before.json()["providers"]["google_gemini"]["is_configured"])
        self.assertEqual(before.json()["providers"]["google_gemini"]["base_url"], "https://third-party-gemini.example/v1beta")
        self.assertTrue(before.json()["providers"]["openrouter"]["is_configured"])
        self.assertEqual(before.json()["providers"]["openrouter"]["base_url"], "https://router-gateway.example/api/v1")
        self.assertTrue(before.json()["providers"]["shared"]["is_configured"])
        self.assertNotIn("old-gemini", before.text)
        self.assertNotIn("old-google-gemini", before.text)
        self.assertNotIn("old-openrouter", before.text)
        self.assertNotIn("old-shared", before.text)
        self.assertEqual(saved.status_code, 200)
        self.assertNotIn("new-openai-key", saved.text)
        self.assertNotIn("new-gemini-key", saved.text)
        self.assertNotIn("new-google-gemini-key", saved.text)
        self.assertNotIn("new-openrouter-key", saved.text)
        self.assertNotIn("new-qwen-key", saved.text)
        self.assertNotIn("new-deepseek-key", saved.text)
        self.assertNotIn("new-shared-key", saved.text)
        self.assertIn("OTHER_SETTING=keep-me", after_text)
        self.assertIn("OPENAI_API_KEY=new-openai-key", after_text)
        self.assertIn("GEMINI_API_KEY=new-gemini-key", after_text)
        self.assertIn("GOOGLE_GEMINI_API_KEY=new-google-gemini-key", after_text)
        self.assertIn("GOOGLE_GEMINI_BASE_URL=https://new-gemini.example/v1beta", after_text)
        self.assertIn("OPENROUTER_API_KEY=new-openrouter-key", after_text)
        self.assertIn("OPENROUTER_BASE_URL=https://new-openrouter.example/api/v1", after_text)
        self.assertIn("QWEN_API_KEY=new-qwen-key", after_text)
        self.assertIn("DEEPSEEK_API_KEY=new-deepseek-key", after_text)
        self.assertIn("MULTIMODAL_API_KEY=new-shared-key", after_text)

    def test_provider_settings_treat_url_shaped_api_key_as_misconfigured(self) -> None:
        env_path = self.root / ".env"
        env_path.write_text(
            "OPENROUTER_API_KEY=https://docs.google.com/document/d/not-a-key\n"
            "OPENROUTER_BASE_URL=https://openrouter.ai/api/v1\n",
            encoding="utf-8",
        )
        client = TestClient(create_app(self.db_path, env_path=env_path))
        try:
            response = client.get("/api/admin/provider-settings")
        finally:
            client.close()

        self.assertEqual(response.status_code, 200)
        openrouter = response.json()["providers"]["openrouter"]
        self.assertFalse(openrouter["is_configured"])
        self.assertEqual(openrouter["config_error"], "OPENROUTER_API_KEY looks like a URL, not an API key")

    def test_admin_api_does_not_expose_storage_paths(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.create_gesture_record(
                conn,
                user_id=self.user_id,
                screenshot_id=self.screenshot_id,
                video_path=str(self.video_path),
                self_gesture_description="points toward a person card",
                self_intent_description="select that person card",
            )
        finally:
            conn.close()

        screenshots = self.client.get("/api/admin/screenshots")
        records = self.client.get("/api/admin/records")
        user = self.client.get(f"/api/admin/users/{self.user_id}")

        self.assertEqual(screenshots.status_code, 200)
        self.assertEqual(records.status_code, 200)
        self.assertEqual(user.status_code, 200)
        self.assertNotIn(str(self.screenshot_path), screenshots.text)
        self.assertNotIn(str(self.video_path), records.text)
        self.assertNotIn(str(self.screenshot_path), user.text)
        self.assertNotIn(str(self.video_path), user.text)

    def test_screenshot_detail_returns_related_gestures(self) -> None:
        conn = db.connect(self.db_path)
        try:
            record_id = db.create_gesture_record(
                conn,
                user_id=self.user_id,
                screenshot_id=self.screenshot_id,
                video_path=str(self.video_path),
                self_gesture_description="points toward a person card",
                self_intent_description="select that person card",
            )
        finally:
            conn.close()

        response = self.client.get(f"/api/admin/screenshots/{self.screenshot_id}")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["record_count"], 1)
        self.assertEqual(payload["core_intent"], "select person card")
        self.assertEqual(payload["records"][0]["record_id"], record_id)
        self.assertEqual(payload["records"][0]["display_name"], "collector A")
        self.assertNotIn(str(self.screenshot_path), response.text)
        self.assertNotIn(str(self.video_path), response.text)

    def test_admin_can_delete_single_record(self) -> None:
        conn = db.connect(self.db_path)
        try:
            record_id = db.create_gesture_record(
                conn,
                user_id=self.user_id,
                screenshot_id=self.screenshot_id,
                video_path=str(self.video_path),
                self_gesture_description="points toward a person card",
                self_intent_description="select that person card",
            )
        finally:
            conn.close()

        deleted = self.client.delete(f"/api/admin/records/{record_id}")
        record_detail = self.client.get(f"/api/admin/records/{record_id}")
        record_media = self.client.get(f"/api/admin/media/records/{record_id}")
        screenshot_detail = self.client.get(f"/api/admin/screenshots/{self.screenshot_id}")

        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.json()["status"], "deleted")
        self.assertEqual(record_detail.status_code, 404)
        self.assertEqual(record_media.status_code, 404)
        self.assertEqual(screenshot_detail.json()["record_count"], 0)
        self.assertEqual(screenshot_detail.json()["records"], [])

    def test_admin_can_delete_screenshot_and_related_records(self) -> None:
        conn = db.connect(self.db_path)
        try:
            record_id = db.create_gesture_record(
                conn,
                user_id=self.user_id,
                screenshot_id=self.screenshot_id,
                video_path=str(self.video_path),
                self_gesture_description="points toward a person card",
                self_intent_description="select that person card",
            )
        finally:
            conn.close()

        deleted = self.client.delete(f"/api/admin/screenshots/{self.screenshot_id}")
        screenshot_detail = self.client.get(f"/api/admin/screenshots/{self.screenshot_id}")
        screenshot_media = self.client.get(f"/api/admin/media/screenshots/{self.screenshot_id}")
        record_detail = self.client.get(f"/api/admin/records/{record_id}")

        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.json()["status"], "deleted")
        self.assertEqual(screenshot_detail.status_code, 404)
        self.assertEqual(screenshot_media.status_code, 404)
        self.assertEqual(record_detail.status_code, 404)

    def test_screenshot_update_can_change_core_intent(self) -> None:
        response = self.client.put(
            f"/api/admin/screenshots/{self.screenshot_id}",
            json={"core_intent": "open selected profile", "collection_enabled": False},
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["core_intent"], "open selected profile")
        self.assertFalse(payload["collection_enabled"])

    def test_screenshot_create_uses_workflow_manifest_core_intent_when_blank(self) -> None:
        generated = self.root / "workflow-generated.png"
        generated.write_bytes(b"generated screenshot")
        generated.with_suffix(".json").write_text(
            json.dumps(
                {
                    "workflow_version": "screenshot-workflow-v1",
                    "core_intent": "open the roadmap note",
                }
            ),
            encoding="utf-8",
        )

        response = self.client.post(
            "/api/admin/screenshots",
            data={
                "screenshot_path": str(generated),
                "core_intent": "",
                "screen_source": "ai_generated",
                "screen_generator_version": "gpt_image",
            },
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["core_intent"], "open the roadmap note")

        conn = db.connect(self.db_path)
        try:
            stored = db.get_screenshot(conn, payload["screenshot_id"])
        finally:
            conn.close()
        self.assertEqual(stored["core_intent"], "open the roadmap note")

    def test_screenshot_list_and_detail_backfill_workflow_manifest_core_intent(self) -> None:
        generated = self.root / "workflow-existing.png"
        generated.write_bytes(b"generated screenshot")
        generated.with_suffix(".json").write_text(
            json.dumps(
                {
                    "workflow_version": "screenshot-workflow-v1",
                    "core_intent": "archive the highlighted email",
                }
            ),
            encoding="utf-8",
        )
        conn = db.connect(self.db_path)
        try:
            screenshot_id = db.create_screenshot(
                conn,
                screenshot_path=str(generated),
                ui_categories=[],
                person_categories=[],
                core_intent="",
                screen_source="ai_generated",
                screen_generator_version="gpt_image",
            )
        finally:
            conn.close()

        list_response = self.client.get("/api/admin/screenshots")
        detail_response = self.client.get(f"/api/admin/screenshots/{screenshot_id}")

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(detail_response.status_code, 200)
        listed = next(item for item in list_response.json() if item["screenshot_id"] == screenshot_id)
        self.assertEqual(listed["core_intent"], "archive the highlighted email")
        self.assertEqual(detail_response.json()["core_intent"], "archive the highlighted email")

    def test_user_detail_returns_screenshot_groups_and_questionnaire_responses(self) -> None:
        conn = db.connect(self.db_path)
        try:
            record_id = db.create_gesture_record(
                conn,
                user_id=self.user_id,
                screenshot_id=self.screenshot_id,
                video_path=str(self.video_path),
                self_gesture_description="points toward a person card",
                self_intent_description="select that person card",
            )
            template = db.get_active_questionnaire_template(conn)
            assert template is not None
            response_id = db.save_questionnaire_response(
                conn,
                user_id=self.user_id,
                template_id=template["template_id"],
                answers={"dominant_hand": "right"},
            )
        finally:
            conn.close()

        response = self.client.get(f"/api/admin/users/{self.user_id}")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["records"][0]["screenshot_id"], self.screenshot_id)
        self.assertEqual(payload["records"][0]["records"][0]["record_id"], record_id)
        self.assertEqual(payload["records"][0]["core_intent"], "select person card")
        self.assertEqual(payload["questionnaire_responses"][0]["response_id"], response_id)
        self.assertEqual(payload["questionnaire_responses"][0]["answers"]["dominant_hand"], "right")
        self.assertNotIn(str(self.screenshot_path), response.text)
        self.assertNotIn(str(self.video_path), response.text)

    def test_admin_delete_user_cascades_records_and_hides_detail(self) -> None:
        conn = db.connect(self.db_path)
        try:
            record_id = db.create_gesture_record(
                conn,
                user_id=self.user_id,
                screenshot_id=self.screenshot_id,
                video_path=str(self.video_path),
                self_gesture_description="points toward a person card",
                self_intent_description="select that person card",
            )
            template = db.get_active_questionnaire_template(conn)
            assert template is not None
            db.save_questionnaire_response(
                conn,
                user_id=self.user_id,
                template_id=template["template_id"],
                answers={"dominant_hand": "right"},
            )
        finally:
            conn.close()

        deleted = self.client.delete(f"/api/admin/users/{self.user_id}")
        detail = self.client.get(f"/api/admin/users/{self.user_id}")
        records = self.client.get("/api/admin/records")
        media = self.client.get(f"/api/admin/media/records/{record_id}")

        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.json()["status"], "deleted")
        self.assertEqual(detail.status_code, 404)
        self.assertNotIn(record_id, records.text)
        self.assertEqual(media.status_code, 404)

    def test_questionnaire_templates_can_be_created_and_activated(self) -> None:
        before = self.client.get("/api/admin/questionnaire-templates").json()
        self.assertTrue(any(item["status"] == "active" for item in before))

        created = self.client.post(
            "/api/admin/questionnaire-templates",
            json={"name": "field-study-v2", "description": "Second wave"},
        ).json()
        self.assertEqual(created["name"], "field-study-v2")

        activated = self.client.post(f"/api/admin/questionnaire-templates/{created['template_id']}/activate")
        self.assertEqual(activated.status_code, 200)

        after = self.client.get("/api/admin/questionnaire-templates").json()
        active = [item for item in after if item["status"] == "active"]
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0]["template_id"], created["template_id"])

    def test_default_questionnaire_template_matches_collection_study_fields(self) -> None:
        questionnaire = self.client.get("/api/collect/questionnaire/active").json()
        questions = {item["key"]: item for item in questionnaire["questions"]}

        self.assertEqual(
            [item["value"] for item in questions["computer_use_frequency"]["options"]],
            ["daily", "weekly_1_3_days", "weekly_4_6_days", "monthly_few_times"],
        )
        self.assertEqual(
            [item["label_zh"] for item in questions["computer_use_frequency"]["options"]],
            ["每天", "每周1-3天", "每周4-6天", "每个月的几次"],
        )
        self.assertEqual(
            [item["value"] for item in questions["familiar_operating_system"]["options"]],
            ["mac", "linux", "windows"],
        )
        self.assertEqual(
            [item["value"] for item in questions["touchscreen_mouse_frequency"]["options"]],
            ["mouse_only", "mouse_more", "balanced", "touchscreen_more", "touchscreen_only"],
        )

    def test_default_questionnaire_sync_does_not_overwrite_after_schema_marker(self) -> None:
        conn = db.connect(self.db_path)
        try:
            template = db.get_active_questionnaire_template(conn)
            question = next(item for item in template["questions"] if item["key"] == "computer_use_frequency")
            db.update_questionnaire_question(
                conn,
                question_id=question["question_id"],
                key=question["key"],
                type=question["type"],
                label_zh="研究员自定义计算机频率",
                label_en=question["label_en"],
                required=question["required"],
                sort_order=question["sort_order"],
                is_active=question["is_active"],
                included=question["included"],
                options=question["options"],
            )
            db.init_db(conn)
            refreshed = db.get_active_questionnaire_template(conn)
        finally:
            conn.close()

        questions = {item["key"]: item for item in refreshed["questions"]}
        self.assertEqual(questions["computer_use_frequency"]["label_zh"], "研究员自定义计算机频率")

    def test_single_questionnaire_include_and_active_filter_collection_questions(self) -> None:
        questionnaire = self.client.get("/api/admin/questionnaire").json()
        question_id = questionnaire["included_questions"][0]["question_id"]

        removed = self.client.post(f"/api/admin/questionnaire/questions/{question_id}/remove")
        self.assertEqual(removed.status_code, 200)
        active = self.client.get("/api/collect/questionnaire/active").json()
        self.assertNotIn(question_id, {item["question_id"] for item in active["questions"]})

        included = self.client.post(f"/api/admin/questionnaire/questions/{question_id}/include")
        self.assertEqual(included.status_code, 200)
        toggled_off = self.client.post(f"/api/admin/questionnaire/questions/{question_id}/toggle-active")
        self.assertEqual(toggled_off.status_code, 200)
        active = self.client.get("/api/collect/questionnaire/active").json()
        self.assertNotIn(question_id, {item["question_id"] for item in active["questions"]})

        toggled_on = self.client.post(f"/api/admin/questionnaire/questions/{question_id}/toggle-active")
        self.assertEqual(toggled_on.status_code, 200)
        active = self.client.get("/api/collect/questionnaire/active").json()
        self.assertIn(question_id, {item["question_id"] for item in active["questions"]})

    def test_collect_flow_submit_questionnaire_and_review(self) -> None:
        start = self.client.post(
            "/api/collect/start",
            json={"username": "participant one", "sampling_mode": "sequential", "target_count": "1", "consent_accepted": True},
        ).json()
        session_id = start["session_id"]
        token = start["access_token"]
        forbidden_session = self.client.get(f"/api/collect/sessions/{session_id}")
        session = self.client.get(f"/api/collect/sessions/{session_id}", headers={"X-Collect-Token": token}).json()
        item_id = session["item"]["item_id"]
        self.assertNotIn("core_intent", session["item"])
        self.assertNotIn("access_token", session["session"])

        missing_token_submit = self.client.post(
            f"/api/collect/sessions/{session_id}/items/{item_id}/submit",
            data={
                "hand_detected": "true",
                "self_gesture_description": "points toward card",
                "self_intent_description": "select that card",
                "target_bbox": '{"x":0.1,"y":0.2,"width":0.3,"height":0.4}',
                "video_metadata": '{"duration_ms":3000,"file_size":128}',
            },
            files={"video_file": ("gesture.webm", b"webm bytes", "video/webm")},
        )
        submit = self.client.post(
            f"/api/collect/sessions/{session_id}/items/{item_id}/submit",
            data={
                "hand_detected": "true",
                "self_gesture_description": "points toward card",
                "self_intent_description": "select that card",
                "target_bbox": '{"x":0.1,"y":0.2,"width":0.3,"height":0.4}',
                "video_metadata": '{"duration_ms":3000,"file_size":128}',
            },
            files={"video_file": ("gesture.webm", b"webm bytes", "video/webm")},
            headers={"X-Collect-Token": token},
        ).json()
        self.assertEqual(forbidden_session.status_code, 404)
        self.assertEqual(missing_token_submit.status_code, 404)
        self.assertEqual(submit["next"], "questionnaire")
        record_id = submit["record_id"]
        conn = db.connect(self.db_path)
        try:
            record = db.get_record(conn, record_id)
            stored_item = db.get_collection_item(conn, session_id, item_id)
        finally:
            conn.close()
        self.assertIsNotNone(record)
        self.assertEqual(record["collection_session_id"], session_id)
        self.assertEqual(record["collection_item_id"], item_id)
        self.assertEqual(record["self_intent_description"], "select that card")
        self.assertEqual(record["target_bbox"]["width"], 0.3)
        self.assertEqual(stored_item["status"], "completed")
        self.assertEqual(stored_item["record_id"], record_id)
        self.assertTrue(Path(record["video_path"]).is_file())
        self.assertEqual(Path(record["video_path"]).read_bytes(), b"webm bytes")

        active = self.client.get("/api/collect/questionnaire/active").json()
        self.assertEqual(active["status"], "active")
        self.assertGreaterEqual(len(active["questions"]), 5)

        answer_payload = {
            "user_id": start["user_id"],
            "session_id": session_id,
            "answers": {
                "computer_use_frequency": "daily",
                "familiar_operating_system": "mac",
                "touchscreen_mouse_frequency": "mouse_more",
                "vr_experience": "beginner",
                "gesture_device_experience": ["beginner", "experienced"],
                "dominant_hand": "right",
                "notes": "comfortable with gesture input",
            },
        }
        missing_token_questionnaire = self.client.post("/api/collect/questionnaire/responses", json=answer_payload)
        questionnaire = self.client.post("/api/collect/questionnaire/responses", json=answer_payload, headers={"X-Collect-Token": token}).json()
        questionnaire_without_content_type = self.client.post(
            "/api/collect/questionnaire/responses",
            content=os.fsencode(__import__("json").dumps(answer_payload)),
            headers={"X-Collect-Token": token},
        )
        self.assertEqual(questionnaire["next"], "review")

        missing_token_review = self.client.get(f"/api/collect/sessions/{session_id}/review")
        review = self.client.get(f"/api/collect/sessions/{session_id}/review", headers={"X-Collect-Token": token})
        self.assertEqual(review.status_code, 200)
        self.assertEqual(missing_token_questionnaire.status_code, 404)
        self.assertEqual(questionnaire_without_content_type.status_code, 200)
        self.assertEqual(missing_token_review.status_code, 404)
        payload = review.json()
        self.assertEqual(len(payload["records"]), 1)
        self.assertEqual(payload["records"][0]["target_bbox"]["width"], 0.3)
        self.assertNotIn(str(self.video_path), review.text)

        record_id = payload["records"][0]["record_id"]
        record_without_token = self.client.get(f"/api/collect/media/records/{record_id}", params={"session_id": session_id})
        record_with_token = self.client.get(f"/api/collect/media/records/{record_id}", params={"session_id": session_id, "token": token})
        self.assertEqual(record_without_token.status_code, 404)
        self.assertEqual(record_with_token.status_code, 200)

        package_without_token = self.client.get(f"/api/collect/sessions/{session_id}/package.zip")
        package_with_token = self.client.get(f"/api/collect/sessions/{session_id}/package.zip", headers={"X-Collect-Token": token})
        self.assertEqual(package_without_token.status_code, 404)
        self.assertEqual(package_with_token.status_code, 200)
        self.assertEqual(package_with_token.headers["content-type"], "application/zip")
        with zipfile.ZipFile(io.BytesIO(package_with_token.content), "r") as archive:
            names = set(archive.namelist())
            self.assertIn("collection_package.json", names)
            self.assertIn(f"media/videos/{record_id}.webm", names)
            manifest = json.loads(archive.read("collection_package.json"))
        self.assertEqual(manifest["records"][0]["record_id"], record_id)
        self.assertEqual(manifest["records"][0]["target_bbox"]["width"], 0.3)

    def test_collect_ignores_legacy_cross_evaluation_config(self) -> None:
        conn = db.connect(self.db_path)
        try:
            source_user = db.create_user(conn, "cross source")
            source_video = self.root / "cross-source.webm"
            source_video.write_bytes(b"source webm bytes")
            source_record = db.create_gesture_record(
                conn,
                user_id=source_user,
                screenshot_id=self.screenshot_id,
                video_path=str(source_video),
                self_gesture_description="source points",
                self_intent_description="source selects",
            )
            db.update_collection_config(
                conn,
                {
                    "cross_evaluation_enabled": True,
                    "cross_evaluation_interval": 1,
                    "cross_evaluation_max_per_session": 1,
                },
            )
        finally:
            conn.close()
        start = self.client.post(
            "/api/collect/start",
            json={"username": "participant cross eval", "sampling_mode": "sequential", "target_count": "1", "consent_accepted": True},
        ).json()
        session_id = start["session_id"]
        token = start["access_token"]
        session = self.client.get(f"/api/collect/sessions/{session_id}", headers={"X-Collect-Token": token}).json()
        item_id = session["item"]["item_id"]
        submit = self.client.post(
            f"/api/collect/sessions/{session_id}/items/{item_id}/submit",
            data={
                "hand_detected": "true",
                "self_gesture_description": "points toward card",
                "self_intent_description": "select that card",
                "target_bbox": '{"x":0.1,"y":0.2,"width":0.3,"height":0.4}',
                "video_metadata": '{"duration_ms":3000,"file_size":128}',
            },
            files={"video_file": ("gesture.webm", b"webm bytes", "video/webm")},
            headers={"X-Collect-Token": token},
        )
        after_submit = self.client.get(f"/api/collect/sessions/{session_id}", headers={"X-Collect-Token": token})
        forbidden_media = self.client.get(f"/api/collect/media/records/{source_record}", params={"session_id": session_id})
        review = self.client.get(f"/api/collect/sessions/{session_id}/review", headers={"X-Collect-Token": token})
        package_with_token = self.client.get(f"/api/collect/sessions/{session_id}/package.zip", headers={"X-Collect-Token": token})

        self.assertEqual(submit.status_code, 200)
        self.assertEqual(submit.json()["next"], "questionnaire")
        self.assertEqual(after_submit.json()["next_task"]["type"], "none")
        self.assertEqual(forbidden_media.status_code, 404)
        self.assertEqual(review.json()["cross_evaluations"], [])
        with zipfile.ZipFile(io.BytesIO(package_with_token.content), "r") as archive:
            manifest = json.loads(archive.read("collection_package.json"))
        self.assertEqual(manifest["collection_package_version"], 3)
        analysis = self.client.get("/api/admin/collection-analysis").json()
        self.assertEqual(analysis["summary"]["cross_evaluation_skipped"], 0)

    def test_collect_questionnaire_rejects_missing_required_answers(self) -> None:
        start = self.client.post(
            "/api/collect/start",
            json={"username": "missing answers", "sampling_mode": "sequential", "target_count": "1", "consent_accepted": True},
        ).json()

        response = self.client.post(
            "/api/collect/questionnaire/responses",
            json={
                "user_id": start["user_id"],
                "session_id": start["session_id"],
                "answers": {},
            },
            headers={"X-Collect-Token": start["access_token"]},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("Missing required questionnaire answers", response.json()["detail"])

    def test_collect_submit_is_idempotent_for_same_client_record_id(self) -> None:
        start = self.client.post(
            "/api/collect/start",
            json={"username": "participant retry", "sampling_mode": "sequential", "target_count": "2", "consent_accepted": True},
        ).json()
        session_id = start["session_id"]
        token = start["access_token"]
        session = self.client.get(f"/api/collect/sessions/{session_id}", headers={"X-Collect-Token": token}).json()
        item_id = session["item"]["item_id"]

        data = {
            "hand_detected": "true",
            "self_gesture_description": "points toward card",
            "self_intent_description": "select that card",
            "target_bbox": '{"x":0.1,"y":0.2,"width":0.3,"height":0.4}',
            "video_metadata": '{"duration_ms":3000,"file_size":128}',
            "client_record_id": "client_retry_1",
        }
        first = self.client.post(
            f"/api/collect/sessions/{session_id}/items/{item_id}/submit",
            data=data,
            files={"video_file": ("gesture.webm", b"first webm bytes", "video/webm")},
            headers={"X-Collect-Token": token},
        )
        second = self.client.post(
            f"/api/collect/sessions/{session_id}/items/{item_id}/submit",
            data=data,
            files={"video_file": ("gesture.webm", b"retry webm bytes", "video/webm")},
            headers={"X-Collect-Token": token},
        )

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json()["record_id"], first.json()["record_id"])
        conn = db.connect(self.db_path)
        try:
            rows = conn.execute(
                "SELECT record_id, video_path FROM gesture_records WHERE collection_session_id = ? AND collection_item_id = ?",
                (session_id, item_id),
            ).fetchall()
        finally:
            conn.close()
        self.assertEqual(len(rows), 1)
        self.assertEqual(Path(rows[0]["video_path"]).read_bytes(), b"first webm bytes")

    def test_collect_upload_rejects_wrong_type_and_oversized_video(self) -> None:
        previous_limit = web_app.MAX_COLLECTION_VIDEO_BYTES
        web_app.MAX_COLLECTION_VIDEO_BYTES = 4
        try:
            start = self.client.post(
                "/api/collect/start",
                json={"username": "participant limits", "sampling_mode": "sequential", "target_count": "1", "consent_accepted": True},
            ).json()
            session_id = start["session_id"]
            token = start["access_token"]
            session = self.client.get(f"/api/collect/sessions/{session_id}", headers={"X-Collect-Token": token}).json()
            item_id = session["item"]["item_id"]
            bad_type = self.client.post(
                f"/api/collect/sessions/{session_id}/items/{item_id}/submit",
                data={
                    "hand_detected": "true",
                    "self_gesture_description": "points",
                    "self_intent_description": "select",
                    "target_bbox": '{"x":0.1,"y":0.2,"width":0.3,"height":0.4}',
                    "video_metadata": '{"duration_ms":3000,"file_size":128}',
                },
                files={"video_file": ("gesture.txt", b"text", "text/plain")},
                headers={"X-Collect-Token": token},
            )
            too_large = self.client.post(
                f"/api/collect/sessions/{session_id}/items/{item_id}/submit",
                data={
                    "hand_detected": "true",
                    "self_gesture_description": "points",
                    "self_intent_description": "select",
                    "target_bbox": '{"x":0.1,"y":0.2,"width":0.3,"height":0.4}',
                    "video_metadata": '{"duration_ms":3000,"file_size":128}',
                },
                files={"video_file": ("gesture.webm", b"12345", "video/webm")},
                headers={"X-Collect-Token": token},
            )
        finally:
            web_app.MAX_COLLECTION_VIDEO_BYTES = previous_limit

        self.assertEqual(bad_type.status_code, 400)
        self.assertEqual(too_large.status_code, 413)

    def test_collect_start_requires_consent_and_retake_replaces_record(self) -> None:
        no_consent = self.client.post("/api/collect/start", json={"username": "participant no consent"})
        start = self.client.post(
            "/api/collect/start",
            json={"username": "participant retake", "sampling_mode": "sequential", "target_count": "1", "consent_accepted": True},
        ).json()
        session_id = start["session_id"]
        token = start["access_token"]
        session = self.client.get(f"/api/collect/sessions/{session_id}", headers={"X-Collect-Token": token}).json()
        item_id = session["item"]["item_id"]

        first = self.client.post(
            f"/api/collect/sessions/{session_id}/items/{item_id}/submit",
            data={
                "hand_detected": "true",
                "self_gesture_description": "first gesture",
                "self_intent_description": "first intent",
                "target_bbox": '{"x":0.1,"y":0.1,"width":0.2,"height":0.2}',
                "video_metadata": '{"duration_ms":3000,"file_size":128}',
            },
            files={"video_file": ("gesture.webm", b"webm bytes", "video/webm")},
            headers={"X-Collect-Token": token},
        ).json()
        second = self.client.post(
            f"/api/collect/sessions/{session_id}/items/{item_id}/retake",
            data={
                "hand_detected": "true",
                "self_gesture_description": "second gesture",
                "self_intent_description": "second intent",
                "target_bbox": '{"x":0.2,"y":0.2,"width":0.3,"height":0.3}',
                "video_metadata": '{"duration_ms":3000,"file_size":128}',
            },
            files={"video_file": ("gesture.webm", b"new webm bytes", "video/webm")},
            headers={"X-Collect-Token": token},
        ).json()
        review = self.client.get(f"/api/collect/sessions/{session_id}/review", headers={"X-Collect-Token": token}).json()
        analysis = self.client.get("/api/admin/collection-analysis").json()

        self.assertEqual(no_consent.status_code, 400)
        self.assertNotEqual(first["record_id"], second["record_id"])
        self.assertEqual(review["records"][0]["record_id"], second["record_id"])
        self.assertEqual(analysis["summary"]["active_records"], 1)
        self.assertEqual(analysis["summary"]["replaced_records"], 1)

    def test_collect_review_delete_record_soft_deletes_and_excludes_package(self) -> None:
        start = self.client.post(
            "/api/collect/start",
            json={"username": "participant delete", "sampling_mode": "sequential", "target_count": "1", "consent_accepted": True},
        ).json()
        session_id = start["session_id"]
        token = start["access_token"]
        session = self.client.get(f"/api/collect/sessions/{session_id}", headers={"X-Collect-Token": token}).json()
        item_id = session["item"]["item_id"]
        submitted = self.client.post(
            f"/api/collect/sessions/{session_id}/items/{item_id}/submit",
            data={
                "hand_detected": "true",
                "self_gesture_description": "delete gesture",
                "self_intent_description": "delete intent",
                "target_bbox": '{"x":0.1,"y":0.1,"width":0.2,"height":0.2}',
                "video_metadata": '{"duration_ms":3000,"file_size":128}',
            },
            files={"video_file": ("gesture.webm", b"delete webm bytes", "video/webm")},
            headers={"X-Collect-Token": token},
        ).json()
        record_id = submitted["record_id"]

        forbidden = self.client.post(f"/api/collect/sessions/{session_id}/items/{item_id}/delete-record")
        deleted = self.client.post(
            f"/api/collect/sessions/{session_id}/items/{item_id}/delete-record",
            headers={"X-Collect-Token": token},
        )
        repeated = self.client.post(
            f"/api/collect/sessions/{session_id}/items/{item_id}/delete-record",
            headers={"X-Collect-Token": token},
        )
        review = self.client.get(f"/api/collect/sessions/{session_id}/review", headers={"X-Collect-Token": token}).json()
        package = self.client.get(f"/api/collect/sessions/{session_id}/package.zip", headers={"X-Collect-Token": token})
        analysis = self.client.get("/api/admin/collection-analysis").json()
        conn = db.connect(self.db_path)
        try:
            item = conn.execute("SELECT status, record_id FROM collection_session_items WHERE item_id = ?", (item_id,)).fetchone()
            record = db.get_record(conn, record_id)
        finally:
            conn.close()

        manifest = json.loads(zipfile.ZipFile(io.BytesIO(package.content)).read("collection_package.json"))
        self.assertEqual(forbidden.status_code, 404)
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.json()["deleted_record_id"], record_id)
        self.assertFalse(deleted.json()["already_deleted"])
        self.assertEqual(repeated.status_code, 200)
        self.assertTrue(repeated.json()["already_deleted"])
        self.assertEqual(review["records"], [])
        self.assertEqual(manifest["records"], [])
        self.assertNotIn(f"media/videos/{record_id}.webm", zipfile.ZipFile(io.BytesIO(package.content)).namelist())
        self.assertEqual(analysis["summary"]["active_records"], 0)
        self.assertEqual(item["status"], "skipped")
        self.assertIsNone(item["record_id"])
        self.assertFalse(record["is_active"])
        self.assertIn("deleted_by_participant", record["quality_flags"])

    def test_collect_skip_current_item_moves_to_next_without_record(self) -> None:
        conn = db.connect(self.db_path)
        try:
            second_path = self.root / "skip-second.png"
            second_path.write_bytes(b"second")
            db.create_screenshot(
                conn,
                screenshot_path=str(second_path),
                ui_categories=[],
                person_categories=[],
                collection_enabled=True,
            )
        finally:
            conn.close()
        start = self.client.post(
            "/api/collect/start",
            json={"username": "participant skip", "sampling_mode": "coverage_gap", "target_count": "1", "consent_accepted": True},
        ).json()
        session_id = start["session_id"]
        token = start["access_token"]
        session = self.client.get(f"/api/collect/sessions/{session_id}", headers={"X-Collect-Token": token}).json()
        item_id = session["item"]["item_id"]

        forbidden = self.client.post(f"/api/collect/sessions/{session_id}/items/{item_id}/skip")
        skipped = self.client.post(
            f"/api/collect/sessions/{session_id}/items/{item_id}/skip",
            headers={"X-Collect-Token": token},
        )
        next_session = self.client.get(f"/api/collect/sessions/{session_id}", headers={"X-Collect-Token": token}).json()
        conn = db.connect(self.db_path)
        try:
            rows = conn.execute(
                "SELECT status, record_id FROM collection_session_items WHERE session_id = ? ORDER BY item_order",
                (session_id,),
            ).fetchall()
            records = db.list_records(conn)
        finally:
            conn.close()

        self.assertEqual(forbidden.status_code, 404)
        self.assertEqual(skipped.status_code, 200)
        self.assertEqual(skipped.json()["next"], "session")
        self.assertEqual(skipped.json()["progress"]["skipped_count"], 1)
        self.assertEqual(rows[0]["status"], "skipped")
        self.assertIsNone(rows[0]["record_id"])
        self.assertEqual(records, [])
        self.assertIsNotNone(next_session["item"])
        self.assertNotEqual(next_session["item"]["item_id"], item_id)

    def test_collect_start_reports_when_no_screenshots_are_open_for_collection(self) -> None:
        conn = db.connect(self.db_path)
        try:
            conn.execute("UPDATE screenshots SET collection_enabled = 0")
            conn.commit()
        finally:
            conn.close()

        response = self.client.post(
            "/api/collect/start",
            json={"username": "participant without screens", "consent_accepted": True},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], "no screenshots available for collection")

    def test_collection_config_is_publicly_readable_and_admin_editable(self) -> None:
        public_before = self.client.get("/api/collect/config")
        saved = self.client.put(
            "/api/admin/collection-config",
            json={
                "sampling_mode": "coverage_gap",
                "target_count": 7,
                "coverage_target_users": 3,
                "consent_version": "consent-v2",
                "consent_text_zh": "测试同意说明",
                "consent_text_en": "Test consent text",
                "upload_timing": "final_review",
                "allowed_representations": ["original_video", "hand_crop_video"],
                "cross_evaluation_enabled": True,
                "cross_evaluation_interval": 1,
                "cross_evaluation_max_per_session": 1,
                "static_package_enabled": True,
                "static_package_sampling_mode": "random",
                "static_package_target_count": 20,
            },
        )
        public_after = self.client.get("/api/collect/config")
        analysis = self.client.get("/api/admin/collection-analysis")

        self.assertEqual(public_before.status_code, 200)
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.json()["target_count"], 7)
        self.assertEqual(saved.json()["consent_text_en"], "Test consent text")
        self.assertEqual(saved.json()["upload_timing"], "final_review")
        self.assertEqual(saved.json()["allowed_representations"], ["original_video", "hand_crop_video"])
        self.assertEqual(public_after.json()["consent_text_en"], "Test consent text")
        self.assertEqual(public_after.json()["allowed_representations"], ["original_video", "hand_crop_video"])
        self.assertEqual(analysis.json()["config"]["coverage_target_users"], 3)
        for payload in (saved.json(), public_after.json(), analysis.json()["config"]):
            self.assertNotIn("consent_version", payload)
            self.assertNotIn("static_package_enabled", payload)
            self.assertNotIn("static_package_sampling_mode", payload)
            self.assertNotIn("static_package_target_count", payload)
            self.assertNotIn("cross_evaluation_enabled", payload)
            self.assertNotIn("cross_evaluation_interval", payload)
            self.assertNotIn("cross_evaluation_max_per_session", payload)

    def test_collect_start_and_confirm_ignore_legacy_consent_version(self) -> None:
        start = self.client.post(
            "/api/collect/start",
            json={
                "username": "legacy consent participant",
                "consent_accepted": True,
                "consent_version": "legacy-client-version",
            },
        )

        self.assertEqual(start.status_code, 200)
        conn = db.connect(self.db_path)
        try:
            started_session = db.get_collection_session(conn, start.json()["session_id"])
        finally:
            conn.close()
        self.assertIsNotNone(started_session)
        self.assertNotEqual(started_session["consent_version"], "legacy-client-version")

        confirm = self.client.post(
            "/api/collect/confirm-user",
            json={
                "user_id": start.json()["user_id"],
                "consent_accepted": True,
                "consent_version": "legacy-client-version",
            },
        )

        self.assertEqual(confirm.status_code, 200)
        conn = db.connect(self.db_path)
        try:
            confirmed_session = db.get_collection_session(conn, confirm.json()["session_id"])
        finally:
            conn.close()
        self.assertIsNotNone(confirmed_session)
        self.assertNotEqual(confirmed_session["consent_version"], "legacy-client-version")

    def test_static_collector_package_endpoint_removed(self) -> None:
        response = self.client.get("/api/admin/static-collector-package.zip")

        self.assertEqual(response.status_code, 404)

    def test_cloudflare_status_reports_missing_binary(self) -> None:
        with patch.object(web_app.shutil, "which", return_value=None):
            response = self.client.get("/api/admin/cloudflare/status")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertFalse(payload["installed"])
        self.assertFalse(payload["running"])
        self.assertEqual(payload["local_url"], "http://127.0.0.1:8765")

    def test_cloudflare_start_and_stop_managed_tunnel(self) -> None:
        process = _FakeCloudflaredProcess(
            [
                "2026-05-20T00:00:00Z INF Starting tunnel\n",
                "2026-05-20T00:00:01Z INF https://unit-test.trycloudflare.com\n",
            ],
        )
        run_result = Mock(returncode=0, stdout="cloudflared version test\n", stderr="")
        with (
            patch.object(web_app.shutil, "which", return_value="/usr/local/bin/cloudflared"),
            patch.object(web_app.subprocess, "Popen", return_value=process) as popen,
            patch.object(web_app.subprocess, "run", return_value=run_result),
        ):
            start = self.client.post("/api/admin/cloudflare/start")
            status = self.client.get("/api/admin/cloudflare/status")
            stop = self.client.post("/api/admin/cloudflare/stop")

        self.assertEqual(start.status_code, 200)
        self.assertEqual(status.status_code, 200)
        self.assertEqual(stop.status_code, 200)
        self.assertEqual(popen.call_args.args[0], ["/usr/local/bin/cloudflared", "tunnel", "--url", "http://127.0.0.1:8765"])
        self.assertTrue(start.json()["running"])
        self.assertTrue(start.json()["managed"])
        self.assertEqual(start.json()["public_url"], "https://unit-test.trycloudflare.com")
        self.assertEqual(start.json()["collect_url"], "https://unit-test.trycloudflare.com/collect")
        self.assertEqual(start.json()["admin_url"], "https://unit-test.trycloudflare.com/admin")
        self.assertEqual(status.json()["pid"], process.pid)
        self.assertTrue(process.terminated)

    def test_collect_stop_skips_remaining_pending_items(self) -> None:
        conn = db.connect(self.db_path)
        try:
            for index in range(2):
                path = self.root / f"stop-extra-{index}.png"
                path.write_bytes(b"extra")
                db.create_screenshot(
                    conn,
                    screenshot_path=str(path),
                    ui_categories=[],
                    person_categories=[],
                    collection_enabled=True,
                )
        finally:
            conn.close()
        start = self.client.post(
            "/api/collect/start",
            json={"username": "participant stop", "sampling_mode": "sequential", "target_count": "3", "consent_accepted": True},
        ).json()

        forbidden = self.client.post(f"/api/collect/sessions/{start['session_id']}/stop")
        stopped = self.client.post(
            f"/api/collect/sessions/{start['session_id']}/stop",
            headers={"X-Collect-Token": start["access_token"]},
        )

        self.assertEqual(forbidden.status_code, 404)
        self.assertEqual(stopped.status_code, 200)
        self.assertEqual(stopped.json()["next"], "questionnaire")
        self.assertEqual(stopped.json()["progress"]["skipped_count"], 3)
        conn = db.connect(self.db_path)
        try:
            statuses = [
                row["status"]
                for row in conn.execute(
                    "SELECT status FROM collection_session_items WHERE session_id = ? ORDER BY item_order",
                    (start["session_id"],),
                ).fetchall()
            ]
            session = db.get_collection_session(conn, start["session_id"])
        finally:
            conn.close()
        self.assertEqual(statuses, ["skipped", "skipped", "skipped"])
        self.assertEqual(session["status"], "completed")

    def test_collect_final_submit_accepts_original_crop_and_landmarks_and_export_skips_landmarks(self) -> None:
        conn = db.connect(self.db_path)
        try:
            for index in range(2):
                path = self.root / f"final-submit-extra-{index}.png"
                path.write_bytes(b"extra")
                db.create_screenshot(
                    conn,
                    screenshot_path=str(path),
                    ui_categories=[],
                    person_categories=[],
                    collection_enabled=True,
                )
        finally:
            conn.close()
        start = self.client.post(
            "/api/collect/start",
            json={"username": "participant final submit", "sampling_mode": "sequential", "target_count": "3", "consent_accepted": True},
        ).json()
        session_id = start["session_id"]
        token = start["access_token"]
        items = []
        for _ in range(3):
            session = self.client.get(f"/api/collect/sessions/{session_id}", headers={"X-Collect-Token": token}).json()
            items.append(session["item"])
            marked = self.client.post(
                f"/api/collect/sessions/{session_id}/items/{session['item']['item_id']}/defer",
                headers={"X-Collect-Token": token},
            )
            self.assertEqual(marked.status_code, 200)

        payload = [
            (
                "records_json",
                (
                    None,
                    json.dumps(
                        [
                            _final_submit_record(items[0], "client_original", "original_video"),
                            _final_submit_record(items[1], "client_crop", "hand_crop_video"),
                            {
                                **_final_submit_record(items[2], "client_landmarks", "landmarks_json"),
                                "landmarks": [{"t": 0, "hands": [[{"x": 0.5, "y": 0.5, "z": 0.0}]]}],
                            },
                        ]
                    ),
                    "application/json",
                ),
            ),
            ("video_files", ("client_original.webm", b"original webm bytes", "video/webm")),
            ("video_files", ("client_crop.webm", b"cropped webm bytes", "video/webm")),
        ]
        final_submit = self.client.post(
            f"/api/collect/sessions/{session_id}/final-submit",
            files=payload,
            headers={"X-Collect-Token": token},
        )

        self.assertEqual(final_submit.status_code, 200)
        self.assertEqual(final_submit.json()["imported"], 3)
        conn = db.connect(self.db_path)
        export_path = self.root / "export.jsonl"
        try:
            records = db.list_records(conn)
            exported_count = db.export_jsonl(conn, export_path)
        finally:
            conn.close()
        representations = sorted(record["video_metadata"].get("representation") for record in records)
        self.assertEqual(representations, ["hand_crop_video", "landmarks_json", "original_video"])
        self.assertEqual(exported_count, 2)
        exported_text = export_path.read_text(encoding="utf-8")
        self.assertIn("client_original", exported_text)
        self.assertIn("client_crop", exported_text)
        self.assertNotIn("client_landmarks", exported_text)

    def test_collect_media_only_serves_collectable_screenshots(self) -> None:
        visible = self.client.get(f"/api/collect/media/screenshots/{self.screenshot_id}")
        hidden = self.client.get(f"/api/collect/media/screenshots/{self.hidden_screenshot_id}")
        admin_visible = self.client.get(f"/api/admin/media/screenshots/{self.hidden_screenshot_id}")

        self.assertEqual(visible.status_code, 200)
        self.assertEqual(hidden.status_code, 404)
        self.assertEqual(admin_visible.status_code, 200)

    def test_evaluate_models_and_mock_run_lifecycle(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.create_gesture_record(
                conn,
                user_id=self.user_id,
                screenshot_id=self.screenshot_id,
                video_path=str(self.video_path),
                self_gesture_description="points toward a person card",
                self_intent_description="select that person card",
            )
        finally:
            conn.close()

        models = self.client.get("/api/evaluate/models", params={"provider": "mock"}).json()
        self.assertIn("mock-vlm", models["models"])
        provider_config = self.client.get("/api/evaluate/provider-config").json()
        self.assertIn("openrouter", provider_config["hosted"])
        self.assertEqual(provider_config["hosted"]["openrouter"]["base_url"], "https://openrouter.ai/api/v1")
        self.assertEqual(provider_config["hosted"]["openrouter"]["label"], "OpenRouter")
        self.assertEqual(provider_config["hosted"]["openrouter"]["api_key_env"], "OPENROUTER_API_KEY")
        self.assertIn("openrouter", provider_config["modelCandidates"])
        self.assertIn("providerDisplay", provider_config)
        self.assertEqual(provider_config["providerDisplay"]["google_gemini"]["base_url_env"], "GOOGLE_GEMINI_BASE_URL")
        self.assertIn({"provider": "qwen", "model": "qwen3.5-flash"}, provider_config["defaultEvaluationTargets"])
        self.assertIn({"provider": "qwen", "model": "qwen3.5-plus"}, provider_config["defaultEvaluationTargets"])
        self.assertIn({"provider": "qwen", "model": "qwen3-vl-8b-instruct"}, provider_config["defaultEvaluationTargets"])
        self.assertIn({"provider": "gemini", "model": "gemma-4-26b-a4b-it"}, provider_config["defaultEvaluationTargets"])
        self.assertIn({"provider": "gemini", "model": "gemini-3.1-pro-preview"}, provider_config["defaultEvaluationTargets"])
        self.assertIn({"provider": "gemini", "model": "gemini-3-flash-preview"}, provider_config["defaultEvaluationTargets"])
        self.assertNotIn({"provider": "gpt", "model": "gpt-5.5-pro"}, provider_config["defaultEvaluationTargets"])
        self.assertEqual(provider_config["defaultEvaluationJudge"], {"provider": "deepseek", "model": "deepseek-v4-pro"})
        default_config = web_app._normalize_evaluation_request(
            web_app.EvaluateRunPayload(provider="mock", target_model="mock-vlm"),
            record_ids=[],
        )
        self.assertEqual(default_config["judge"], {"provider": "deepseek", "model": "deepseek-v4-pro"})
        openrouter_only_config = web_app._normalize_evaluation_request(
            web_app.EvaluateRunPayload(
                targets=[web_app.EvaluationTargetPayload(provider="qwen", model="qwen3.5-flash")],
                judge_provider="deepseek",
                judge_model="deepseek-v4-pro",
                mode="openrouter_only",
            ),
            record_ids=[],
        )
        self.assertEqual(openrouter_only_config["mode_preset"], "openrouter_only")
        self.assertEqual(openrouter_only_config["modes"], ["single", "two_stage"])
        self.assertEqual(openrouter_only_config["targets"][0]["provider"], "openrouter")
        self.assertEqual(openrouter_only_config["targets"][0]["model"], "qwen/qwen3.5-flash-02-23")
        self.assertEqual(openrouter_only_config["targets"][0]["original_provider"], "qwen")
        self.assertEqual(openrouter_only_config["targets"][0]["original_model"], "qwen3.5-flash")
        self.assertEqual(openrouter_only_config["judge"], {"provider": "deepseek", "model": "deepseek-v4-pro"})
        self.assertEqual(openrouter_only_config["original_judge_provider"], "")
        self.assertEqual(openrouter_only_config["original_judge_model"], "")
        default_openrouter_config = web_app._normalize_evaluation_request(
            web_app.EvaluateRunPayload(
                mode="openrouter_only",
                targets=[],
                target_model=None,
                provider="mock",
                judge_provider="deepseek",
                judge_model="deepseek-v4-pro",
            ),
            record_ids=[],
        )
        self.assertEqual(len(default_openrouter_config["targets"]), 6)
        self.assertEqual([item["provider"] for item in default_openrouter_config["targets"]], ["openrouter"] * 6)
        self.assertEqual(
            [item["model"] for item in default_openrouter_config["targets"]],
            [
                "qwen/qwen3.5-flash-02-23",
                "qwen/qwen3.5-plus-20260420",
                "qwen/qwen3-vl-8b-instruct",
                "google/gemma-4-26b-a4b-it",
                "google/gemini-3.1-pro-preview",
                "google/gemini-3-flash-preview",
            ],
        )

        created = self.client.post(
            "/api/evaluate/runs",
            json={
                "provider": "mock",
                "target_model": "mock-vlm",
                "judge_provider": "mock",
                "judge_model": "mock-judge",
                "mode": "both",
            },
        ).json()
        run = self.client.get(f"/api/evaluate/runs/{created['run_id']}").json()
        self.assertEqual(run["status"], "completed")

    def test_evaluate_run_can_select_records_by_screenshot(self) -> None:
        second_screenshot = self.root / "screen-2.png"
        second_video = self.root / "gesture-2.mp4"
        second_screenshot.write_bytes(b"placeholder screenshot 2")
        second_video.write_bytes(b"placeholder video 2")
        conn = db.connect(self.db_path)
        try:
            first_record = db.create_gesture_record(
                conn,
                user_id=self.user_id,
                screenshot_id=self.screenshot_id,
                video_path=str(self.video_path),
                self_gesture_description="points toward first card",
                self_intent_description="select first card",
            )
            second_screenshot_id = db.create_screenshot(
                conn,
                screenshot_path=str(second_screenshot),
                ui_categories=["people_grid"],
                person_categories=["team"],
                collection_enabled=True,
            )
            second_record = db.create_gesture_record(
                conn,
                user_id=self.user_id,
                screenshot_id=second_screenshot_id,
                video_path=str(second_video),
                self_gesture_description="points toward second card",
                self_intent_description="select second card",
            )
        finally:
            conn.close()

        created = self.client.post(
            "/api/evaluate/runs",
            json={
                "provider": "mock",
                "target_model": "mock-vlm",
                "judge_provider": "mock",
                "judge_model": "mock-judge",
                "mode": "single",
                "screenshot_ids": [second_screenshot_id],
            },
        ).json()
        dataset_path = self.root / "runs" / "web_eval" / created["run_id"] / "dataset.jsonl"
        dataset_text = dataset_path.read_text(encoding="utf-8")
        run = self.client.get(f"/api/evaluate/runs/{created['run_id']}").json()

        self.assertEqual(run["status"], "completed")
        self.assertIn(second_record, run["config"]["record_ids"])
        self.assertIn(second_record, dataset_text)
        self.assertNotIn(first_record, dataset_text)

    def test_openrouter_only_web_run_routes_all_targets_through_openrouter_and_keeps_deepseek_judge(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.create_gesture_record(
                conn,
                user_id=self.user_id,
                screenshot_id=self.screenshot_id,
                video_path=str(self.video_path),
                self_gesture_description="points toward a person card",
                self_intent_description="select that person card",
            )
        finally:
            conn.close()

        seen_model_configs: list[web_app.RunConfig] = []
        seen_judge_configs: list[web_app.RunConfig] = []

        def fake_build_model_client(config: web_app.RunConfig) -> Any:
            seen_model_configs.append(config)
            from gesture_eval.models.mock import MockMultimodalClient

            return MockMultimodalClient(model=config.target_model)

        def fake_build_judge(config: web_app.RunConfig) -> Any:
            seen_judge_configs.append(config)
            from gesture_eval.judge import MockJudge

            return MockJudge(model=config.judge_model)

        with patch("gesture_eval.web.app.build_model_client", side_effect=fake_build_model_client), patch(
            "gesture_eval.web.app.build_judge",
            side_effect=fake_build_judge,
        ):
            created = self.client.post(
                "/api/evaluate/runs",
                json={
                    "targets": [{"provider": "qwen", "model": "qwen3.5-flash"}],
                    "mode": "openrouter_only",
                    "judge_provider": "deepseek",
                    "judge_model": "deepseek-v4-pro",
                    "screenshot_ids": [self.screenshot_id],
                },
            ).json()

        run = self.client.get(f"/api/evaluate/runs/{created['run_id']}").json()
        core_results = self.client.get(f"/api/evaluate/runs/{created['run_id']}/export/core-results").json()

        self.assertEqual(run["status"], "completed")
        self.assertEqual(seen_model_configs[0].provider, "openrouter")
        self.assertEqual(seen_model_configs[0].target_model, "qwen/qwen3.5-flash-02-23")
        self.assertEqual(seen_judge_configs[0].judge_provider, "deepseek")
        self.assertEqual(seen_judge_configs[0].judge_model, "deepseek-v4-pro")
        self.assertEqual(run["config"]["judge"], {"provider": "deepseek", "model": "deepseek-v4-pro"})
        self.assertEqual(run["config"]["targets"][0]["original_provider"], "qwen")
        self.assertEqual(run["config"]["targets"][0]["original_model"], "qwen3.5-flash")
        self.assertEqual(core_results["modes"], ["single", "two_stage"])
        self.assertEqual(core_results["targets"][0]["provider"], "openrouter")
        self.assertEqual(core_results["targets"][0]["model"], "qwen/qwen3.5-flash-02-23")

    def test_batch_evaluate_run_detail_and_exports(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.create_gesture_record(
                conn,
                user_id=self.user_id,
                screenshot_id=self.screenshot_id,
                video_path=str(self.video_path),
                self_gesture_description="points toward a person card",
                self_intent_description="select that person card",
            )
        finally:
            conn.close()

        created = self.client.post(
            "/api/evaluate/runs",
            json={
                "targets": [
                    {"provider": "mock", "model": "mock-vlm"},
                    {"provider": "mock", "model": "mock-alt"},
                ],
                "modes": ["single", "video_only"],
                "judge_provider": "mock",
                "judge_model": "mock-judge",
                "screenshot_ids": [self.screenshot_id],
            },
        ).json()
        run = self.client.get(f"/api/evaluate/runs/{created['run_id']}").json()
        detail = self.client.get(f"/api/evaluate/runs/{created['run_id']}/detail").json()
        core_results = self.client.get(f"/api/evaluate/runs/{created['run_id']}/export/core-results")
        paper_report = self.client.get(f"/api/evaluate/runs/{created['run_id']}/export/paper-report")
        analysis_json = self.client.get(f"/api/evaluate/runs/{created['run_id']}/export/analysis?format=json")
        analysis_csv = self.client.get(f"/api/evaluate/runs/{created['run_id']}/export/analysis?format=csv")
        target_report = self.client.get(f"/api/evaluate/runs/{created['run_id']}/targets/mock__mock-vlm").json()

        self.assertEqual(run["status"], "completed")
        self.assertEqual(run["summary"]["target_count"], 2)
        self.assertEqual(run["summary"]["mode_count"], 2)
        self.assertEqual(run["summary"]["total_results"], 4)
        self.assertTrue(run["summary"]["started_at"])
        self.assertTrue(run["summary"]["ended_at"])
        self.assertIsInstance(run["summary"]["total_latency_ms"], (int, float))
        self.assertEqual(len(run["config"]["targets"]), 2)
        self.assertEqual(run["config"]["modes"], ["single", "video_only"])
        self.assertEqual(detail["core_results"]["target_count"], 2)
        self.assertEqual(detail["core_results"]["started_at"], run["summary"]["started_at"])
        self.assertEqual(detail["core_results"]["ended_at"], run["summary"]["ended_at"])
        self.assertEqual(detail["core_results"]["total_latency_ms"], run["summary"]["total_latency_ms"])
        self.assertTrue(detail["core_results"]["targets"][0]["started_at"])
        self.assertTrue(detail["core_results"]["targets"][0]["ended_at"])
        self.assertIsInstance(detail["core_results"]["targets"][0]["total_latency_ms"], (int, float))
        self.assertEqual(
            set(detail["core_results"]["results_by_target_mode"]),
            {
                "mock__mock-vlm:single",
                "mock__mock-vlm:video_only",
                "mock__mock-alt:single",
                "mock__mock-alt:video_only",
            },
        )
        first_aggregate = next(iter(detail["core_results"]["results_by_target_mode"].values()))
        self.assertTrue(first_aggregate["started_at"])
        self.assertTrue(first_aggregate["ended_at"])
        self.assertIsInstance(first_aggregate["total_latency_ms"], (int, float))
        self.assertEqual(core_results.status_code, 200)
        self.assertIn("results_by_target_mode", core_results.json())
        self.assertTrue(core_results.json()["started_at"])
        self.assertTrue(core_results.json()["ended_at"])
        self.assertIsInstance(core_results.json()["total_latency_ms"], (int, float))
        self.assertEqual(paper_report.status_code, 200)
        self.assertIn("Gesture Intention Batch Evaluation Report", paper_report.text)
        self.assertIn("- Started:", paper_report.text)
        self.assertIn("- Ended:", paper_report.text)
        self.assertIn("- Total latency ms:", paper_report.text)
        self.assertEqual(analysis_json.status_code, 200)
        self.assertTrue(analysis_json.json()[0]["started_at"])
        self.assertTrue(analysis_json.json()[0]["ended_at"])
        self.assertIsInstance(analysis_json.json()[0]["total_latency_ms"], (int, float))
        self.assertEqual(analysis_csv.status_code, 200)
        self.assertIn("started_at,ended_at,total_latency_ms", analysis_csv.text.splitlines()[0])
        self.assertEqual(target_report["target_id"], "mock__mock-vlm")
        self.assertEqual(target_report["report"]["samples"][0]["screenshot"]["core_intent"], "select person card")

    def test_batch_evaluate_generates_aggregates_when_one_target_fails_setup(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.create_gesture_record(
                conn,
                user_id=self.user_id,
                screenshot_id=self.screenshot_id,
                video_path=str(self.video_path),
                self_gesture_description="points toward a person card",
                self_intent_description="select that person card",
            )
        finally:
            conn.close()

        created = self.client.post(
            "/api/evaluate/runs",
            json={
                "targets": [
                    {"provider": "mock", "model": "mock-vlm"},
                    {"provider": "unsupported-provider", "model": "bad-model"},
                ],
                "modes": ["single"],
                "judge_provider": "mock",
                "judge_model": "mock-judge",
                "screenshot_ids": [self.screenshot_id],
            },
        ).json()
        run = self.client.get(f"/api/evaluate/runs/{created['run_id']}").json()
        detail = self.client.get(f"/api/evaluate/runs/{created['run_id']}/detail").json()
        core_results = self.client.get(f"/api/evaluate/runs/{created['run_id']}/export/core-results").json()
        analysis_json = self.client.get(f"/api/evaluate/runs/{created['run_id']}/export/analysis?format=json").json()
        analysis_csv = self.client.get(f"/api/evaluate/runs/{created['run_id']}/export/analysis?format=csv")
        failed_target_id = "unsupported-provider__bad-model"
        error_path = self.root / "runs" / "web_eval" / created["run_id"] / "targets" / failed_target_id / "error.json"

        self.assertEqual(run["status"], "completed")
        self.assertEqual(run["summary"]["target_count"], 2)
        self.assertEqual(run["summary"]["failed_target_count"], 1)
        self.assertIn(f"{failed_target_id}:single", detail["core_results"]["results_by_target_mode"])
        failed_aggregate = detail["core_results"]["results_by_target_mode"][f"{failed_target_id}:single"]
        self.assertEqual(failed_aggregate["target_status"], "failed")
        self.assertIn("unsupported provider", failed_aggregate["target_error"])
        self.assertEqual(failed_aggregate["failed_target_calls"], 1)
        self.assertEqual(core_results["targets"][1]["status"], "failed")
        self.assertTrue(error_path.is_file())
        self.assertTrue(any(item["target_status"] == "failed" for item in analysis_json))
        self.assertIn("target_status,target_error", analysis_csv.text.splitlines()[0])
        self.assertIn("unsupported provider", analysis_csv.text)

    def test_batch_evaluate_marks_invalid_target_response_as_failed(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.create_gesture_record(
                conn,
                user_id=self.user_id,
                screenshot_id=self.screenshot_id,
                video_path=str(self.video_path),
                self_gesture_description="points toward a person card",
                self_intent_description="select that person card",
            )
        finally:
            conn.close()

        with patch("gesture_eval.web.app.build_model_client", return_value=LatencyOnlyClient()):
            created = self.client.post(
                "/api/evaluate/runs",
                json={
                    "targets": [{"provider": "mock", "model": "latency-only"}],
                    "modes": ["single"],
                    "judge_provider": "mock",
                    "judge_model": "mock-judge",
                    "screenshot_ids": [self.screenshot_id],
                },
            ).json()

        run = self.client.get(f"/api/evaluate/runs/{created['run_id']}").json()
        detail = self.client.get(f"/api/evaluate/runs/{created['run_id']}/detail").json()
        analysis_json = self.client.get(f"/api/evaluate/runs/{created['run_id']}/export/analysis?format=json").json()
        target_id = "mock__latency-only"
        aggregate = detail["core_results"]["results_by_target_mode"][f"{target_id}:single"]
        target_report = self.client.get(f"/api/evaluate/runs/{created['run_id']}/targets/{target_id}").json()
        sample_result = target_report["report"]["samples"][0]["results"]["single"]

        self.assertEqual(run["status"], "completed")
        self.assertEqual(run["summary"]["failed_target_count"], 1)
        self.assertEqual(detail["core_results"]["targets"][0]["status"], "failed")
        self.assertEqual(aggregate["target_status"], "failed")
        self.assertEqual(aggregate["failed_target_calls"], 1)
        self.assertIn("response does not contain a JSON object", aggregate["target_error"])
        self.assertEqual(sample_result["judge_call_request_id"], "")
        self.assertIsNone(sample_result.get("judge_call"))
        self.assertEqual(analysis_json[0]["target_status"], "failed")

    def test_repeated_evaluation_skips_completed_same_target_record_and_mode(self) -> None:
        conn = db.connect(self.db_path)
        try:
            record_id = db.create_gesture_record(
                conn,
                user_id=self.user_id,
                screenshot_id=self.screenshot_id,
                video_path=str(self.video_path),
                self_gesture_description="points toward a person card",
                self_intent_description="select that person card",
            )
        finally:
            conn.close()

        first = self.client.post(
            "/api/evaluate/runs",
            json={
                "targets": [{"provider": "mock", "model": "mock-vlm"}],
                "modes": ["single"],
                "judge_provider": "mock",
                "judge_model": "mock-judge",
                "screenshot_ids": [self.screenshot_id],
            },
        ).json()
        second = self.client.post(
            "/api/evaluate/runs",
            json={
                "targets": [{"provider": "mock", "model": "mock-vlm"}],
                "modes": ["single"],
                "judge_provider": "mock",
                "judge_model": "mock-judge",
                "screenshot_ids": [self.screenshot_id],
            },
        ).json()
        second_run = self.client.get(f"/api/evaluate/runs/{second['run_id']}").json()
        second_detail = self.client.get(f"/api/evaluate/runs/{second['run_id']}/detail").json()
        target_report = self.client.get(f"/api/evaluate/runs/{second['run_id']}/targets/mock__mock-vlm").json()
        call_logs_path = self.root / "runs" / "web_eval" / second["run_id"] / "targets" / "mock__mock-vlm" / "call_logs.jsonl"

        self.assertEqual(first["status"], "queued")
        self.assertEqual(second_run["status"], "completed")
        self.assertEqual(second_run["summary"]["total_results"], 1)
        self.assertEqual(second_run["summary"]["call_count"], 0)
        self.assertEqual(second_run["summary"]["skipped_results"], 1)
        aggregate = second_detail["core_results"]["results_by_target_mode"]["mock__mock-vlm:single"]
        self.assertEqual(aggregate["sample_count"], 1)
        self.assertEqual(aggregate["skipped_results"], 1)
        self.assertEqual(second_detail["core_results"]["targets"][0]["skipped_results"], 1)
        result = target_report["report"]["samples"][0]["results"]["single"]
        self.assertTrue(result["skipped"])
        self.assertEqual(result["source_run_id"], first["run_id"])
        self.assertEqual(target_report["report"]["samples"][0]["sample_id"], record_id)
        self.assertEqual(call_logs_path.read_text(encoding="utf-8"), "")

    def test_admin_panel_primary_workflow_endpoints(self) -> None:
        imported_record_id = f"record_{uuid.uuid4().hex[:8]}"
        imported_session_id = f"session_{uuid.uuid4().hex[:8]}"
        imported_user_id = f"user_{uuid.uuid4().hex[:8]}"
        package_bytes = _collection_package_zip(
            record_id=imported_record_id,
            session_id=imported_session_id,
            user_id=imported_user_id,
            screenshot_id=self.screenshot_id,
        )

        dashboard = self.client.get("/api/admin/dashboard")
        screenshots = self.client.get("/api/admin/screenshots")
        screenshot_detail = self.client.get(f"/api/admin/screenshots/{self.screenshot_id}")
        screenshot_update = self.client.put(
            f"/api/admin/screenshots/{self.screenshot_id}",
            json={"core_intent": "updated researcher intent", "collection_enabled": True},
        )
        config = self.client.put(
            "/api/admin/collection-config",
            json={
                "sampling_mode": "coverage_gap",
                "target_count": 3,
                "coverage_target_users": 2,
                "consent_version": "admin-workflow-v1",
                "consent_text_zh": "管理端工作流同意说明",
                "consent_text_en": "Admin workflow consent",
            },
        )
        preview = self.client.post(
            "/api/admin/collection-packages/preview",
            files={"package_file": ("collection.zip", package_bytes, "application/zip")},
        )
        imported = self.client.post(
            "/api/admin/collection-packages/import",
            files={"package_file": ("collection.zip", package_bytes, "application/zip")},
        )
        records = self.client.get("/api/admin/records")
        record_detail = self.client.get(f"/api/admin/records/{imported_record_id}")
        users = self.client.get("/api/admin/users")
        user_detail = self.client.get(f"/api/admin/users/{imported_user_id}")
        analysis = self.client.get("/api/admin/collection-analysis")
        analysis_csv = self.client.get("/api/admin/collection-analysis/export", params={"format": "csv"})
        analysis_json = self.client.get("/api/admin/collection-analysis/export", params={"format": "json"})
        screenshot_media = self.client.get(f"/api/admin/media/screenshots/{self.screenshot_id}")
        record_media = self.client.get(f"/api/admin/media/records/{imported_record_id}")
        models = self.client.get("/api/evaluate/models", params={"provider": "mock"})
        created = self.client.post(
            "/api/evaluate/runs",
            json={
                "targets": [{"provider": "mock", "model": "mock-vlm"}],
                "modes": ["single"],
                "judge_provider": "mock",
                "judge_model": "mock-judge",
                "screenshot_ids": [self.screenshot_id],
            },
        )
        run_id = created.json()["run_id"]
        runs = self.client.get("/api/evaluate/runs")
        run = self.client.get(f"/api/evaluate/runs/{run_id}")
        detail = self.client.get(f"/api/evaluate/runs/{run_id}/detail")
        target = self.client.get(f"/api/evaluate/runs/{run_id}/targets/mock__mock-vlm")
        core_export = self.client.get(f"/api/evaluate/runs/{run_id}/export/core-results")
        report_export = self.client.get(f"/api/evaluate/runs/{run_id}/export/paper-report")
        progress = self.client.get(f"/api/evaluate/runs/{run_id}/progress")

        for response in [
            dashboard,
            screenshots,
            screenshot_detail,
            screenshot_update,
            config,
            preview,
            imported,
            records,
            record_detail,
            users,
            user_detail,
            analysis,
            analysis_csv,
            analysis_json,
            screenshot_media,
            record_media,
            models,
            created,
            runs,
            run,
            detail,
            target,
            core_export,
            report_export,
            progress,
        ]:
            self.assertLess(response.status_code, 400, response.text)

        self.assertEqual(config.json()["target_count"], 3)
        self.assertTrue(preview.json()["ok"])
        self.assertEqual(imported.json()["imported"], 1)
        self.assertIn(imported_record_id, records.text)
        self.assertEqual(record_detail.json()["record_id"], imported_record_id)
        self.assertIn(imported_user_id, users.text)
        self.assertEqual(user_detail.json()["questionnaire_responses"][0]["answers"]["dominant_hand"], "right")
        self.assertIn("coverage_gap", analysis.text)
        self.assertIn("screenshot_id,system_os", analysis_csv.text)
        self.assertEqual(analysis_json.headers["content-type"].split(";")[0], "application/json")
        self.assertEqual(record_media.content, b"imported webm bytes")
        self.assertIn("mock-vlm", models.text)
        self.assertEqual(run.json()["status"], "completed")
        self.assertEqual(progress.json()["status"], "completed")
        self.assertEqual(progress.json()["target_count"], 1)
        self.assertEqual(progress.json()["completed_targets"], 1)
        self.assertEqual(progress.json()["sample_count"], 1)
        self.assertEqual(progress.json()["mode_count"], 1)
        self.assertIn("targets", progress.json())
        self.assertIn("results_by_target_mode", core_export.text)
        self.assertIn("Gesture Intention Batch Evaluation Report", report_export.text)

    def test_status_reports_missing_pid_file(self) -> None:
        missing_pid = self.root / "missing.pid"
        status = status_background(missing_pid)
        self.assertEqual(status, 1)


def _restore_env(key: str, value: str | None) -> None:
    if value is None:
        os.environ.pop(key, None)
    else:
        os.environ[key] = value


class _FakeCloudflaredStdout:
    def __init__(self, lines: list[str]) -> None:
        self._lines = list(lines)

    def readline(self) -> str:
        if self._lines:
            return self._lines.pop(0)
        return ""


class _FakeCloudflaredProcess:
    def __init__(self, lines: list[str]) -> None:
        self.pid = 4321
        self.stdout = _FakeCloudflaredStdout(lines)
        self.returncode: int | None = None
        self.terminated = False

    def poll(self) -> int | None:
        return self.returncode

    def terminate(self) -> None:
        self.terminated = True
        self.returncode = 0

    def wait(self, timeout: float | None = None) -> int:
        self.returncode = 0
        return 0

    def kill(self) -> None:
        self.returncode = -9


def _collection_package_zip(*, record_id: str, session_id: str, user_id: str, screenshot_id: str) -> bytes:
    manifest = {
        "collection_package_version": 2,
        "package_id": f"pkg_{uuid.uuid4().hex[:8]}",
        "session": {
            "session_id": session_id,
            "sampling_mode": "sequential",
            "target_count": 1,
            "status": "completed",
            "consent": {"version": "test", "accepted": True, "accepted_at": "2026-05-13T00:00:00Z"},
        },
        "user": {"user_id": user_id, "display_name": "imported researcher flow", "source_note": "test package"},
        "records": [
            {
                "record_id": record_id,
                "item_id": f"item_{uuid.uuid4().hex[:8]}",
                "item_order": 1,
                "screenshot_id": screenshot_id,
                "system_os": "windows",
                "video_path": f"media/videos/{record_id}.webm",
                "self_gesture_description": "points to the selected target",
                "self_intent_description": "open the selected target",
                "target_bbox": {"x": 0.0, "y": 0.0, "width": 0.333333, "height": 0.333333},
                "video_metadata": {"duration_ms": 3000, "file_size": 19, "mirrored": True},
                "quality_flags": [],
                "hand_detected": True,
                "is_active": True,
                "created_at": "2026-05-13T00:00:01Z",
                "updated_at": "2026-05-13T00:00:02Z",
            }
        ],
        "questionnaire": {
            "template_id": "default_v1",
            "template_name": "Default collection questionnaire",
            "answers": {"dominant_hand": "right"},
        },
        "screenshot_ids": [screenshot_id],
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("collection_package.json", json.dumps(manifest, ensure_ascii=False))
        archive.writestr(f"media/videos/{record_id}.webm", b"imported webm bytes")
    return buffer.getvalue()


def _final_submit_record(item: dict[str, Any], client_record_id: str, representation: str) -> dict[str, Any]:
    return {
        "client_record_id": client_record_id,
        "item_id": item["item_id"],
        "screenshot_id": item["screenshot_id"],
        "system_os": item.get("system_os", "windows"),
        "self_gesture_description": f"gesture {client_record_id}",
        "self_intent_description": f"intent {client_record_id}",
        "target_bbox": {"x": 0.1, "y": 0.2, "width": 0.3, "height": 0.4},
        "video_metadata": {"duration_ms": 3000, "file_size": 128},
        "hand_detected": True,
        "upload_representation": representation,
    }


class LatencyOnlyClient:
    provider = "mock"
    model = "latency-only"

    def infer(
        self,
        prompt: str,
        video_path: Path | None,
        screenshot_path: Path | None,
        role: str,
        prompt_version: str,
        metadata: dict[str, Any] | None = None,
    ) -> ModelCallResult:
        def call_fn() -> str:
            return "93.971 ms"

        return timed_prediction_call(
            provider=self.provider,
            model=self.model,
            prompt_version=prompt_version,
            role=role,
            metadata={
                "prompt": prompt,
                "video_path": str(video_path) if video_path else None,
                "screenshot_path": str(screenshot_path) if screenshot_path else None,
                **(metadata or {}),
            },
            call_fn=call_fn,
        )


if __name__ == "__main__":
    unittest.main()
