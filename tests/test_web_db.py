from pathlib import Path
import io
import json
import shutil
import unittest
import uuid
import zipfile

from gesture_eval.collection_package import inspect_package_bytes, merge_package_bytes
from gesture_eval.schema import load_dataset
from gesture_eval.web import db


class WebDatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(".tmp-tests") / f"web-db-{uuid.uuid4().hex}"
        self.root.mkdir(parents=True, exist_ok=False)
        self.db_path = self.root / "gesture_data.sqlite"
        self.screenshot_path = self.root / "screen.png"
        self.video_path = self.root / "gesture.mp4"
        self.screenshot_path.write_bytes(b"placeholder screenshot")
        self.video_path.write_bytes(b"placeholder video")

    def tearDown(self) -> None:
        if self.root.exists():
            shutil.rmtree(self.root)

    def test_create_multiple_records_for_same_user_and_screenshot(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            user_id = db.create_user(conn, "collector A", "pilot source")
            screenshot_id = db.create_screenshot(
                conn,
                screenshot_path=str(self.screenshot_path),
                ui_categories=["people_grid"],
                person_categories=["friend"],
                core_intent="select person",
            )
            first = db.create_gesture_record(
                conn,
                user_id=user_id,
                screenshot_id=screenshot_id,
                video_path=str(self.video_path),
                self_gesture_description="points to the first person",
                self_intent_description="select the first person",
            )
            second = db.create_gesture_record(
                conn,
                user_id=user_id,
                screenshot_id=screenshot_id,
                video_path=str(self.video_path),
                self_gesture_description="taps the first person",
                self_intent_description="open the first person",
            )

            groups = db.list_user_records_grouped(conn, user_id)
        finally:
            conn.close()

        self.assertNotEqual(first, second)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["core_intent"], "select person")
        self.assertEqual(len(groups[0]["records"]), 2)

    def test_collection_package_can_import_answers_style_questionnaire(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            user_id = db.create_user(conn, "collector A")
            screenshot_id = db.create_screenshot(
                conn,
                screenshot_path=str(self.screenshot_path),
                ui_categories=["people_grid"],
                person_categories=["friend"],
                collection_enabled=True,
            )
            record_id = db.create_gesture_record(
                conn,
                user_id=user_id,
                screenshot_id=screenshot_id,
                video_path=str(self.video_path),
                self_gesture_description="points first",
                self_intent_description="select first",
            )
            conn.execute("DELETE FROM gesture_records WHERE record_id = ?", (record_id,))
            conn.commit()
            package_bytes = self._build_package_bytes(user_id, screenshot_id, record_id)
            inspection = inspect_package_bytes(conn, package_bytes)
            result = merge_package_bytes(conn, package_bytes, self.root / "media")
            questionnaire = db.get_questionnaire(conn, user_id)
        finally:
            conn.close()

        self.assertTrue(inspection["ok"])
        self.assertEqual(result["imported"], 1)

    def test_collection_package_imports_v3_cross_evaluations(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            evaluator_id = db.create_user(conn, "cross evaluator", user_id="user_eval")
            source_user_id = db.create_user(conn, "source user", user_id="user_source")
            screenshot_id = db.create_screenshot(
                conn,
                screenshot_path=str(self.screenshot_path),
                ui_categories=[],
                person_categories=[],
                collection_enabled=True,
                screenshot_id="screen_cross",
            )
            source_record_id = db.create_gesture_record(
                conn,
                user_id=source_user_id,
                screenshot_id=screenshot_id,
                video_path=str(self.video_path),
                self_gesture_description="source gesture",
                self_intent_description="source intent",
                record_id="record_source",
            )
            package_bytes = self._build_package_bytes(evaluator_id, screenshot_id, "record_eval")
            with zipfile.ZipFile(io.BytesIO(package_bytes), "r") as archive:
                manifest = json.loads(archive.read("collection_package.json"))
                video_bytes = archive.read("media/videos/record_eval.webm")
            manifest["collection_package_version"] = 3
            manifest["cross_evaluations"] = [
                {
                    "task_id": "cross_pkg_1",
                    "session_id": manifest["session"]["session_id"],
                    "source_record_id": source_record_id,
                    "source_screenshot_id": screenshot_id,
                    "task_order": 1,
                    "status": "completed",
                    "gesture_description": "a pointing gesture",
                    "intent_guess": "select a card",
                    "skipped": False,
                    "client_metadata": {"viewport_width": 1200},
                    "created_at": "2026-05-19T00:00:00Z",
                    "completed_at": "2026-05-19T00:00:01Z",
                }
            ]
            rebuilt = io.BytesIO()
            with zipfile.ZipFile(rebuilt, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("collection_package.json", json.dumps(manifest, ensure_ascii=False))
                archive.writestr("media/videos/record_eval.webm", video_bytes)
            package_bytes = rebuilt.getvalue()
            result = merge_package_bytes(conn, package_bytes, self.root / "media")
            cross = db.list_cross_evaluations_for_session(conn, manifest["session"]["session_id"])
        finally:
            conn.close()

        self.assertEqual(result["imported"], 1)
        self.assertEqual(cross[0]["task_id"], "cross_pkg_1")
        self.assertEqual(cross[0]["gesture_description"], "a pointing gesture")
        self.assertEqual(cross[0]["intent_guess"], "select a card")

    def test_screenshots_core_intent_migrates_and_round_trips(self) -> None:
        conn = db.connect(self.db_path)
        try:
            conn.execute(
                """
                CREATE TABLE screenshots (
                    screenshot_id TEXT PRIMARY KEY,
                    screenshot_path TEXT NOT NULL,
                    ui_categories TEXT NOT NULL DEFAULT '[]',
                    person_categories TEXT NOT NULL DEFAULT '[]',
                    system_os TEXT NOT NULL DEFAULT 'windows',
                    collection_enabled INTEGER NOT NULL DEFAULT 0,
                    screen_source TEXT NOT NULL DEFAULT 'manual',
                    screen_generator_version TEXT,
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                INSERT INTO screenshots (
                    screenshot_id, screenshot_path, ui_categories, person_categories,
                    system_os, collection_enabled, screen_source, notes, created_at, updated_at
                )
                VALUES ('screen_legacy', ?, '[]', '[]', 'windows', 0, 'manual', '', 'now', 'now')
                """,
                (str(self.screenshot_path),),
            )
            db.init_db(conn)
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(screenshots)").fetchall()}
            migrated = db.get_screenshot(conn, "screen_legacy")

            screenshot_id = db.create_screenshot(
                conn,
                screenshot_path=str(self.screenshot_path),
                ui_categories=[],
                person_categories=[],
                core_intent="open profile",
            )
            created = db.get_screenshot(conn, screenshot_id)
            db.update_screenshot(
                conn,
                screenshot_id=screenshot_id,
                screenshot_path=str(self.screenshot_path),
                ui_categories=[],
                person_categories=[],
                core_intent="select profile",
                collection_enabled=True,
            )
            updated = db.get_screenshot(conn, screenshot_id)
        finally:
            conn.close()

        self.assertIn("core_intent", columns)
        self.assertEqual(migrated["core_intent"], "")
        self.assertEqual(created["core_intent"], "open profile")
        self.assertEqual(updated["core_intent"], "select profile")
        self.assertEqual(int(updated["collection_enabled"]), 1)

    def test_legacy_gesture_records_migrate_collection_client_index(self) -> None:
        conn = db.connect(self.db_path)
        try:
            conn.execute(
                """
                CREATE TABLE gesture_records (
                    record_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    screenshot_id TEXT NOT NULL,
                    video_path TEXT NOT NULL,
                    self_gesture_description TEXT NOT NULL,
                    self_intent_description TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            db.init_db(conn)
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(gesture_records)").fetchall()}
            indexes = {row["name"] for row in conn.execute("PRAGMA index_list(gesture_records)").fetchall()}
        finally:
            conn.close()

        self.assertIn("client_record_id", columns)
        self.assertIn("collection_session_id", columns)
        self.assertIn("collection_item_id", columns)
        self.assertIn("idx_gesture_records_collection_client", indexes)

    def test_delete_user_cascades_records(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            user_id = db.create_user(conn, "collector A")
            screenshot_id = db.create_screenshot(
                conn,
                screenshot_path=str(self.screenshot_path),
                ui_categories=[],
                person_categories=[],
            )
            db.create_gesture_record(
                conn,
                user_id=user_id,
                screenshot_id=screenshot_id,
                video_path=str(self.video_path),
                self_gesture_description="points",
                self_intent_description="select",
            )
            db.delete_user(conn, user_id)
            records = db.list_records(conn)
        finally:
            conn.close()

        self.assertEqual(records, [])

    def test_collection_session_sequential_and_questionnaire_flow(self) -> None:
        second_screenshot = self.root / "screen-2.png"
        second_screenshot.write_bytes(b"placeholder screenshot 2")
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            user_id = db.create_user(conn, "collector A")
            first = db.create_screenshot(
                conn,
                screenshot_path=str(self.screenshot_path),
                ui_categories=["people_grid"],
                person_categories=["friend"],
            )
            second = db.create_screenshot(
                conn,
                screenshot_path=str(second_screenshot),
                ui_categories=["people_grid"],
                person_categories=["team"],
            )
            session_id = db.create_collection_session(
                conn,
                user_id=user_id,
                sampling_mode="sequential",
                target_count=2,
            )
            session = db.get_collection_session(conn, session_id)
            current = db.get_current_collection_item(conn, session_id)
            self.assertIn(current["screenshot_id"], {first, second})
            self.assertTrue(session["access_token"].startswith("ct_"))
            progress = db.get_collection_progress(conn, session_id)
            self.assertEqual(progress["total_count"], 2)

            record_id = db.complete_collection_item(
                conn,
                session_id=session_id,
                item_id=current["item_id"],
                video_path=str(self.video_path),
                self_gesture_description="points",
                self_intent_description="select",
                target_bbox={"x": 0.1, "y": 0.2, "width": 0.3, "height": 0.4},
                video_metadata={"duration_ms": 3000, "file_size": 128},
                hand_detected=True,
            )
            records = db.list_records(conn)
            self.assertEqual(records[0]["record_id"], record_id)
            self.assertFalse(db.questionnaire_exists(conn, user_id))

            db.save_questionnaire(
                conn,
                user_id=user_id,
                computer_use_frequency="daily",
                vr_experience="none",
                gesture_device_experience="beginner",
                dominant_hand="right",
            )
            self.assertTrue(db.questionnaire_exists(conn, user_id))
            self.assertTrue((self.db_path.parent / "questionnaires" / f"{user_id}.json").is_file())
        finally:
            conn.close()

    def test_export_jsonl_is_compatible_with_dataset_loader(self) -> None:
        output_path = self.root / "exported.jsonl"
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            user_id = db.create_user(conn, "collector A")
            screenshot_id = db.create_screenshot(
                conn,
                screenshot_path=str(self.screenshot_path),
                ui_categories=["people_grid"],
                person_categories=["friend"],
                core_intent="select first person",
                screen_source="manual",
            )
            record_id = db.create_gesture_record(
                conn,
                user_id=user_id,
                screenshot_id=screenshot_id,
                video_path=str(self.video_path),
                self_gesture_description="points to the first person",
                self_intent_description="select the first person",
            )
            count = db.export_jsonl(conn, output_path)
            details = db.evaluation_sample_details(conn)
        finally:
            conn.close()

        samples = load_dataset(output_path)
        self.assertEqual(count, 1)
        self.assertEqual(samples[0].sample_id, record_id)
        self.assertEqual(samples[0].ground_truth_gesture_description, "points to the first person")
        self.assertEqual(samples[0].ground_truth_intent, "select the first person")
        self.assertEqual(samples[0].metadata["user_id"], user_id)
        self.assertEqual(samples[0].metadata["core_intent"], "select first person")
        self.assertEqual(details[record_id]["screenshot"]["core_intent"], "select first person")

    def test_export_jsonl_can_filter_record_ids(self) -> None:
        output_path = self.root / "filtered.jsonl"
        second_video = self.root / "gesture-2.mp4"
        second_video.write_bytes(b"placeholder video 2")
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            user_id = db.create_user(conn, "collector A")
            screenshot_id = db.create_screenshot(
                conn,
                screenshot_path=str(self.screenshot_path),
                ui_categories=["people_grid"],
                person_categories=["friend"],
            )
            first = db.create_gesture_record(
                conn,
                user_id=user_id,
                screenshot_id=screenshot_id,
                video_path=str(self.video_path),
                self_gesture_description="points first",
                self_intent_description="select first",
            )
            second = db.create_gesture_record(
                conn,
                user_id=user_id,
                screenshot_id=screenshot_id,
                video_path=str(second_video),
                self_gesture_description="points second",
                self_intent_description="select second",
                is_active=False,
            )
            count = db.export_jsonl(conn, output_path, record_ids=[second])
        finally:
            conn.close()

        self.assertEqual(count, 0)
        self.assertEqual(output_path.read_text(encoding="utf-8"), "")
        self.assertNotEqual(first, second)

    def test_find_user_by_display_name_is_case_insensitive(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            user_id = db.create_user(conn, "Collector A")
            found = db.find_user_by_display_name(conn, "collector a")
        finally:
            conn.close()

        self.assertIsNotNone(found)
        self.assertEqual(found["user_id"], user_id)

    def test_collection_session_all_uses_every_screenshot(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            user_id = db.create_user(conn, "collector A")
            for index in range(3):
                screenshot_path = self.root / f"screen-{index}.png"
                screenshot_path.write_bytes(f"placeholder {index}".encode("utf-8"))
                db.create_screenshot(
                    conn,
                    screenshot_path=str(screenshot_path),
                    ui_categories=["people_grid"],
                    person_categories=["friend"],
                )

            session_id = db.create_collection_session(
                conn,
                user_id=user_id,
                sampling_mode="coverage_gap",
                target_count="all",
            )
            progress = db.get_collection_progress(conn, session_id)
        finally:
            conn.close()

        self.assertEqual(progress["total_count"], 3)

    def test_collection_session_coverage_gap_prioritizes_undercovered_unseen_screenshots(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            target_user = db.create_user(conn, "target")
            other_user = db.create_user(conn, "other")
            screen_ids = []
            for index in range(3):
                path = self.root / f"coverage-{index}.png"
                path.write_bytes(b"screen")
                screen_ids.append(
                    db.create_screenshot(
                        conn,
                        screenshot_path=str(path),
                        ui_categories=[],
                        person_categories=[],
                        collection_enabled=True,
                    )
                )
            db.create_gesture_record(
                conn,
                user_id=target_user,
                screenshot_id=screen_ids[0],
                video_path=str(self.video_path),
                self_gesture_description="old",
                self_intent_description="old",
            )
            db.create_gesture_record(
                conn,
                user_id=other_user,
                screenshot_id=screen_ids[1],
                video_path=str(self.video_path),
                self_gesture_description="other",
                self_intent_description="other",
            )
            session_id = db.create_collection_session(
                conn,
                user_id=target_user,
                sampling_mode="coverage_gap",
                target_count=2,
                published_only=True,
            )
            rows = conn.execute(
                "SELECT screenshot_id FROM collection_session_items WHERE session_id = ? ORDER BY item_order",
                (session_id,),
            ).fetchall()
        finally:
            conn.close()

        selected = [row["screenshot_id"] for row in rows]
        self.assertIn(screen_ids[2], selected)
        self.assertNotIn(screen_ids[0], selected)

    def test_collection_session_coverage_gap_prioritizes_zero_active_even_if_user_repeated(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            target_user = db.create_user(conn, "target")
            other_user = db.create_user(conn, "other")
            screen_ids = []
            for index in range(3):
                path = self.root / f"zero-coverage-{index}.png"
                path.write_bytes(b"screen")
                screen_ids.append(
                    db.create_screenshot(
                        conn,
                        screenshot_path=str(path),
                        ui_categories=[],
                        person_categories=[],
                        collection_enabled=True,
                    )
                )
            db.create_gesture_record(
                conn,
                user_id=target_user,
                screenshot_id=screen_ids[0],
                video_path=str(self.video_path),
                self_gesture_description="old same user",
                self_intent_description="old same user",
            )
            db.create_gesture_record(
                conn,
                user_id=other_user,
                screenshot_id=screen_ids[1],
                video_path=str(self.video_path),
                self_gesture_description="old other user",
                self_intent_description="old other user",
            )
            session_id = db.create_collection_session(
                conn,
                user_id=target_user,
                sampling_mode="coverage_gap",
                target_count=1,
                published_only=True,
            )
            item = db.get_current_collection_item(conn, session_id)
        finally:
            conn.close()

        self.assertEqual(item["screenshot_id"], screen_ids[2])

    def test_coverage_gap_avoids_pending_assignments_when_candidates_are_equal(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            target_user = db.create_user(conn, "pending target")
            other_user = db.create_user(conn, "pending other")
            screen_ids = []
            for index in range(2):
                path = self.root / f"pending-spread-{index}.png"
                path.write_bytes(b"screen")
                screen_ids.append(
                    db.create_screenshot(
                        conn,
                        screenshot_path=str(path),
                        ui_categories=[],
                        person_categories=[],
                        collection_enabled=True,
                        screenshot_id=f"screen_pending_spread_{index:02d}",
                    )
                )
            conn.execute(
                """
                INSERT INTO collection_sessions (
                    session_id, user_id, access_token, sampling_mode, target_count, status,
                    consent_version, consent_accepted, consent_accepted_at, created_at
                )
                VALUES ('session_pending_other', ?, 'ct_pending', 'coverage_gap', 1, 'active', '', 0, NULL, '2026-05-21T00:00:00Z')
                """,
                (other_user,),
            )
            conn.execute(
                """
                INSERT INTO collection_session_items (item_id, session_id, screenshot_id, item_order, status, created_at)
                VALUES ('item_pending_other', 'session_pending_other', ?, 1, 'pending', '2026-05-21T00:00:00Z')
                """,
                (screen_ids[0],),
            )
            conn.commit()
            selected = db._select_coverage_gap_screenshots(
                conn,
                user_id=target_user,
                screenshots=[{"screenshot_id": screen_ids[0]}, {"screenshot_id": screen_ids[1]}],
                count=1,
                shuffle_key="",
            )
        finally:
            conn.close()

        self.assertEqual(selected[0]["screenshot_id"], screen_ids[1])

    def test_collection_session_coverage_gap_spreads_equal_priority_screenshots_across_users(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            first_user = db.create_user(conn, "target one")
            second_user = db.create_user(conn, "target two")
            for index in range(12):
                path = self.root / f"spread-{index}.png"
                path.write_bytes(b"screen")
                db.create_screenshot(
                    conn,
                    screenshot_path=str(path),
                    ui_categories=[],
                    person_categories=[],
                    collection_enabled=True,
                    screenshot_id=f"screen_spread_{index:02d}",
                )
            first_session = db.create_collection_session(
                conn,
                user_id=first_user,
                sampling_mode="coverage_gap",
                target_count=4,
                published_only=True,
                session_id="session_spread_first",
            )
            second_session = db.create_collection_session(
                conn,
                user_id=second_user,
                sampling_mode="coverage_gap",
                target_count=4,
                published_only=True,
                session_id="session_spread_second",
            )
            first_rows = conn.execute(
                "SELECT screenshot_id FROM collection_session_items WHERE session_id = ? ORDER BY item_order",
                (first_session,),
            ).fetchall()
            second_rows = conn.execute(
                "SELECT screenshot_id FROM collection_session_items WHERE session_id = ? ORDER BY item_order",
                (second_session,),
            ).fetchall()
        finally:
            conn.close()

        first_selected = {str(row["screenshot_id"]) for row in first_rows}
        second_selected = {str(row["screenshot_id"]) for row in second_rows}
        self.assertEqual(len(first_selected), 4)
        self.assertEqual(len(second_selected), 4)
        self.assertNotEqual(first_selected, second_selected)

    def test_collection_session_random_spreads_screenshots_across_users(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            first_user = db.create_user(conn, "random target one")
            second_user = db.create_user(conn, "random target two")
            for index in range(12):
                path = self.root / f"random-spread-{index}.png"
                path.write_bytes(b"screen")
                db.create_screenshot(
                    conn,
                    screenshot_path=str(path),
                    ui_categories=[],
                    person_categories=[],
                    collection_enabled=True,
                    screenshot_id=f"screen_random_spread_{index:02d}",
                )
            first_session = db.create_collection_session(
                conn,
                user_id=first_user,
                sampling_mode="random",
                target_count=4,
                published_only=True,
                session_id="session_random_first",
            )
            second_session = db.create_collection_session(
                conn,
                user_id=second_user,
                sampling_mode="random",
                target_count=4,
                published_only=True,
                session_id="session_random_second",
            )
            first_rows = conn.execute(
                "SELECT screenshot_id FROM collection_session_items WHERE session_id = ? ORDER BY item_order",
                (first_session,),
            ).fetchall()
            second_rows = conn.execute(
                "SELECT screenshot_id FROM collection_session_items WHERE session_id = ? ORDER BY item_order",
                (second_session,),
            ).fetchall()
        finally:
            conn.close()

        first_selected = {str(row["screenshot_id"]) for row in first_rows}
        second_selected = {str(row["screenshot_id"]) for row in second_rows}
        self.assertEqual(len(first_selected), 4)
        self.assertEqual(len(second_selected), 4)
        self.assertNotEqual(first_selected, second_selected)

    def test_skip_collection_item_appends_replacement_without_creating_record(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            user_id = db.create_user(conn, "collector skip")
            screen_ids = []
            for index in range(3):
                path = self.root / f"skip-{index}.png"
                path.write_bytes(b"screen")
                screen_ids.append(
                    db.create_screenshot(
                        conn,
                        screenshot_path=str(path),
                        ui_categories=[],
                        person_categories=[],
                        collection_enabled=True,
                    )
                )
            session_id = db.create_collection_session(
                conn,
                user_id=user_id,
                sampling_mode="coverage_gap",
                target_count=2,
                published_only=True,
            )
            first = db.get_current_collection_item(conn, session_id)
            result = db.skip_collection_item(conn, session_id=session_id, item_id=first["item_id"])
            rows = conn.execute(
                "SELECT status, record_id FROM collection_session_items WHERE session_id = ? ORDER BY item_order",
                (session_id,),
            ).fetchall()
            records = db.list_records(conn)
            progress = db.get_collection_progress(conn, session_id)
        finally:
            conn.close()

        self.assertEqual(rows[0]["status"], "skipped")
        self.assertIsNone(rows[0]["record_id"])
        self.assertEqual(len(rows), 3)
        self.assertEqual(len(records), 0)
        self.assertEqual(progress["completed_count"], 0)
        self.assertEqual(progress["skipped_count"], 1)
        self.assertIsNotNone(result["next_item"])

    def test_skip_collection_item_replacement_spreads_equal_priority_candidates_across_users(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            first_user = db.create_user(conn, "skip target one")
            second_user = db.create_user(conn, "skip target two")
            for index in range(12):
                path = self.root / f"replacement-spread-{index}.png"
                path.write_bytes(b"screen")
                db.create_screenshot(
                    conn,
                    screenshot_path=str(path),
                    ui_categories=[],
                    person_categories=[],
                    collection_enabled=True,
                    screenshot_id=f"screen_replacement_spread_{index:02d}",
                )
            first_session = db.create_collection_session(
                conn,
                user_id=first_user,
                sampling_mode="coverage_gap",
                target_count=1,
                published_only=True,
                session_id="session_replacement_first",
            )
            second_session = db.create_collection_session(
                conn,
                user_id=second_user,
                sampling_mode="coverage_gap",
                target_count=1,
                published_only=True,
                session_id="session_replacement_second",
            )
            first_item = db.get_current_collection_item(conn, first_session)
            second_item = db.get_current_collection_item(conn, second_session)
            first_result = db.skip_collection_item(conn, session_id=first_session, item_id=first_item["item_id"])
            second_result = db.skip_collection_item(conn, session_id=second_session, item_id=second_item["item_id"])
        finally:
            conn.close()

        self.assertIsNotNone(first_result["next_item"])
        self.assertIsNotNone(second_result["next_item"])
        self.assertNotEqual(
            first_result["next_item"]["screenshot_id"],
            second_result["next_item"]["screenshot_id"],
        )

    def test_cross_evaluation_task_uses_other_active_video_records_and_does_not_count_as_collection_target(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            evaluator_id = db.create_user(conn, "cross evaluator")
            source_user_id = db.create_user(conn, "source user")
            same_user_path = self.root / "same-user.webm"
            replaced_path = self.root / "replaced.webm"
            landmarks_path = self.root / "landmarks.json"
            missing_path = self.root / "missing-source.webm"
            valid_path = self.root / "valid-source.webm"
            for path in [same_user_path, replaced_path, landmarks_path, valid_path]:
                path.write_bytes(b"video")
            screenshot_id = db.create_screenshot(
                conn,
                screenshot_path=str(self.screenshot_path),
                ui_categories=[],
                person_categories=[],
                collection_enabled=True,
            )
            same_user_record = db.create_gesture_record(
                conn,
                user_id=evaluator_id,
                screenshot_id=screenshot_id,
                video_path=str(same_user_path),
                self_gesture_description="same user",
                self_intent_description="same user intent",
            )
            db.create_gesture_record(
                conn,
                user_id=source_user_id,
                screenshot_id=screenshot_id,
                video_path=str(replaced_path),
                self_gesture_description="replaced",
                self_intent_description="replaced intent",
                is_active=False,
            )
            db.create_gesture_record(
                conn,
                user_id=source_user_id,
                screenshot_id=screenshot_id,
                video_path=str(landmarks_path),
                self_gesture_description="landmarks",
                self_intent_description="landmarks intent",
                video_metadata={"representation": "landmarks_json"},
            )
            db.create_gesture_record(
                conn,
                user_id=source_user_id,
                screenshot_id=screenshot_id,
                video_path=str(missing_path),
                self_gesture_description="missing",
                self_intent_description="missing intent",
            )
            valid_record = db.create_gesture_record(
                conn,
                user_id=source_user_id,
                screenshot_id=screenshot_id,
                video_path=str(valid_path),
                self_gesture_description="valid source gesture",
                self_intent_description="valid source intent",
            )
            session_id = db.create_collection_session(
                conn,
                user_id=evaluator_id,
                sampling_mode="sequential",
                target_count=1,
                published_only=True,
            )
            item = db.get_current_collection_item(conn, session_id)
            db.complete_collection_item(
                conn,
                session_id=session_id,
                item_id=item["item_id"],
                video_path=str(self.video_path),
                self_gesture_description="points",
                self_intent_description="select",
                target_bbox={"x": 0.1, "y": 0.2, "width": 0.3, "height": 0.4},
                video_metadata={"duration_ms": 3000, "file_size": 128},
                hand_detected=True,
            )
            task = db.maybe_create_cross_evaluation_task(conn, session_id=session_id, interval=1, max_per_session=3)
            progress = db.get_collection_progress(conn, session_id)
            source_ids = [record["record_id"] for record in db.list_cross_evaluation_source_candidates(conn, session_id)]
        finally:
            conn.close()

        self.assertIsNotNone(task)
        self.assertEqual(task["source_record_id"], valid_record)
        self.assertNotIn(same_user_record, source_ids)
        self.assertEqual(progress["completed_count"], 1)
        self.assertEqual(progress["cross_evaluation_pending_count"], 1)

    def test_cross_evaluation_submit_and_skip_record_status(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            evaluator_id = db.create_user(conn, "cross evaluator")
            source_user_id = db.create_user(conn, "source user")
            video_path = self.root / "source.webm"
            video_path.write_bytes(b"video")
            screenshot_id = db.create_screenshot(
                conn,
                screenshot_path=str(self.screenshot_path),
                ui_categories=[],
                person_categories=[],
                collection_enabled=True,
            )
            source_record = db.create_gesture_record(
                conn,
                user_id=source_user_id,
                screenshot_id=screenshot_id,
                video_path=str(video_path),
                self_gesture_description="source gesture",
                self_intent_description="source intent",
            )
            session_id = db.create_collection_session(
                conn,
                user_id=evaluator_id,
                sampling_mode="sequential",
                target_count=1,
                published_only=True,
            )
            task_id = db.create_cross_evaluation_task(
                conn,
                session_id=session_id,
                evaluator_user_id=evaluator_id,
                source_record_id=source_record,
                source_screenshot_id=screenshot_id,
            )
            submitted = db.submit_cross_evaluation_response(
                conn,
                task_id=task_id,
                gesture_description="a small wave",
                intent_guess="open the target",
                client_metadata={"viewport_width": 1200},
            )
            second_task_id = db.create_cross_evaluation_task(
                conn,
                session_id=session_id,
                evaluator_user_id=evaluator_id,
                source_record_id=source_record,
                source_screenshot_id=screenshot_id,
            )
            skipped = db.skip_cross_evaluation_task(conn, task_id=second_task_id)
            analysis = db.collection_analysis(conn)
        finally:
            conn.close()

        self.assertEqual(submitted["status"], "completed")
        self.assertEqual(submitted["gesture_description"], "a small wave")
        self.assertEqual(submitted["intent_guess"], "open the target")
        self.assertFalse(submitted["skipped"])
        self.assertEqual(skipped["status"], "skipped")
        self.assertTrue(skipped["skipped"])
        self.assertEqual(analysis["summary"]["cross_evaluation_tasks"], 2)
        self.assertEqual(analysis["summary"]["cross_evaluation_completed"], 1)
        self.assertEqual(analysis["summary"]["cross_evaluation_skipped"], 1)

    def test_retake_marks_old_record_inactive_and_analysis_counts_active_users(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            user_id = db.create_user(conn, "collector A")
            db.create_screenshot(
                conn,
                screenshot_path=str(self.screenshot_path),
                ui_categories=[],
                person_categories=[],
                collection_enabled=True,
            )
            session_id = db.create_collection_session(conn, user_id=user_id, sampling_mode="sequential", target_count=1, published_only=True)
            item = db.get_current_collection_item(conn, session_id)
            assert item is not None
            old_record = db.complete_collection_item(
                conn,
                session_id=session_id,
                item_id=item["item_id"],
                video_path=str(self.video_path),
                self_gesture_description="old gesture",
                self_intent_description="old intent",
                target_bbox={"x": 0.1, "y": 0.1, "width": 0.2, "height": 0.2},
                video_metadata={"duration_ms": 3000, "file_size": 128},
                hand_detected=True,
            )
            new_record = db.retake_collection_item(
                conn,
                session_id=session_id,
                item_id=item["item_id"],
                video_path=str(self.video_path),
                self_gesture_description="new gesture",
                self_intent_description="new intent",
                target_bbox={"x": 0.2, "y": 0.2, "width": 0.3, "height": 0.3},
                video_metadata={"duration_ms": 3000, "file_size": 128},
                hand_detected=True,
            )
            old = db.get_record(conn, old_record)
            new = db.get_record(conn, new_record)
            analysis = db.collection_analysis(conn)
        finally:
            conn.close()

        self.assertFalse(old["is_active"])
        self.assertEqual(old["replaced_by_record_id"], new_record)
        self.assertTrue(new["is_active"])
        self.assertEqual(analysis["summary"]["active_records"], 1)
        self.assertEqual(analysis["summary"]["replaced_records"], 1)
        self.assertEqual(analysis["screenshots"][0]["active_user_count"], 1)

    def test_screenshot_collection_enabled_defaults_off_and_filters_collection_sessions(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            user_id = db.create_user(conn, "collector A")
            private_path = self.root / "private.png"
            public_path = self.root / "public.png"
            private_path.write_bytes(b"private")
            public_path.write_bytes(b"public")
            private_id = db.create_screenshot(
                conn,
                screenshot_path=str(private_path),
                ui_categories=[],
                person_categories=[],
            )
            public_id = db.create_screenshot(
                conn,
                screenshot_path=str(public_path),
                ui_categories=[],
                person_categories=[],
                collection_enabled=True,
            )

            screenshots = {item["screenshot_id"]: item for item in db.list_screenshots(conn)}
            session_id = db.create_collection_session(
                conn,
                user_id=user_id,
                sampling_mode="sequential",
                target_count="all",
                published_only=True,
            )
            current = db.get_current_collection_item(conn, session_id)
            progress = db.get_collection_progress(conn, session_id)
        finally:
            conn.close()

        self.assertEqual(int(screenshots[private_id]["collection_enabled"]), 0)
        self.assertEqual(int(screenshots[public_id]["collection_enabled"]), 1)
        self.assertEqual(progress["total_count"], 1)
        self.assertEqual(current["screenshot_id"], public_id)

    def test_evaluation_run_lifecycle(self) -> None:
        conn = db.connect(self.db_path)
        try:
            db.init_db(conn)
            run_id = db.create_evaluation_run(
                conn,
                config={"provider": "mock", "target_model": "mock-vlm", "mode": "both", "judge_provider": "mock"},
                output_dir="runs/web_eval/test",
                run_id="eval_test",
            )
            self.assertEqual(run_id, "eval_test")

            run = db.get_evaluation_run(conn, run_id)
            self.assertEqual(run["status"], "queued")
            self.assertEqual(run["config"]["provider"], "mock")

            db.update_evaluation_run(conn, run_id=run_id, status="running")
            db.update_evaluation_run(conn, run_id=run_id, status="completed", summary={"total_results": 2})
            runs = db.list_evaluation_runs(conn)

            self.assertEqual(runs[0]["run_id"], run_id)
            self.assertEqual(runs[0]["status"], "completed")
            self.assertEqual(runs[0]["summary"]["total_results"], 2)
        finally:
            conn.close()

    def _build_package_bytes(self, user_id: str, screenshot_id: str, record_id: str) -> bytes:
        manifest = {
            "collection_package_version": 1,
            "package_id": "pkg_test",
            "session": {
                "session_id": "session_test",
                "sampling_mode": "sequential",
                "target_count": 1,
                "status": "completed",
                "created_at": "now",
                "completed_at": "now",
            },
            "user": {
                "user_id": user_id,
                "display_name": "collector A",
                "source_note": "created_from_collection",
            },
            "records": [
                {
                    "record_id": record_id,
                    "item_id": "item_test",
                    "item_order": 1,
                    "screenshot_id": screenshot_id,
                    "system_os": "windows",
                    "video_path": f"media/videos/{record_id}.webm",
                    "self_gesture_description": "points first",
                    "self_intent_description": "select first",
                    "notes": "",
                    "created_at": "now",
                    "updated_at": "now",
                }
            ],
            "questionnaire": {
                "response_id": "response_test",
                "user_id": user_id,
                "template_id": "default_participant_questionnaire",
                "template_name": "default_participant_questionnaire",
                "display_name": "collector A",
                "answers": {
                    "dominant_hand": "right",
                    "notes": "local",
                },
            },
            "screenshot_ids": [screenshot_id],
        }

        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("collection_package.json", json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True))
            archive.writestr(f"media/videos/{record_id}.webm", self.video_path.read_bytes())
        return buffer.getvalue()


if __name__ == "__main__":
    unittest.main()
