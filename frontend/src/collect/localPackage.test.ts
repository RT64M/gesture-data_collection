import "fake-indexeddb/auto";
import { IDBFactory } from "fake-indexeddb";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  buildCollectionManifest,
  deleteLocalRecordForReview,
  finalSubmitLocalSession,
  getLocalReviewPreview,
  getLocalCrossEvaluations,
  saveLocalCrossEvaluation,
  saveLocalRecord,
  saveLocalSession,
  syncLocalSessionUploads,
} from "./localPackage";

describe("buildCollectionManifest", () => {
  it("includes the locked session language", () => {
    const manifest = buildCollectionManifest(
      {
        session_id: "session_1",
        user_id: "user_1",
        display_name: "alice",
        sampling_mode: "coverage_gap",
        target_count: 1,
        language: "en",
      },
      [
        {
          session_id: "session_1",
          user_id: "user_1",
          item_id: "item_1",
          item_order: 1,
          record_id: "record_1",
          screenshot_id: "screen_1",
          video_path: "media/videos/record_1.webm",
          video: new Blob(["video"], { type: "video/webm" }),
          self_gesture_description: "points",
          self_intent_description: "selects",
          target_bbox: { x: 0.1, y: 0.2, width: 0.3, height: 0.4 },
          video_metadata: {},
          hand_detected: true,
          uploaded: true,
          created_at: "2026-05-12T00:00:00Z",
          updated_at: "2026-05-12T00:00:00Z",
        },
      ],
      null,
      "2026-05-12T00:00:00Z",
    );

    expect(manifest.session.language).toBe("en");
  });

  it("exports cross-evaluation responses in v3 manifests", async () => {
    vi.stubGlobal("indexedDB", new IDBFactory());
    await saveLocalCrossEvaluation({
      session_id: "session_1",
      task_id: "cross_1",
      source_record_id: "record_source_1",
      source_screenshot_id: "screen_source_1",
      task_order: 1,
      status: "completed",
      gesture_description: "a pointing gesture",
      intent_guess: "select a card",
      skipped: false,
      client_metadata: { viewport_width: 1200 },
    });
    const manifest = buildCollectionManifest(
      {
        session_id: "session_1",
        user_id: "user_1",
        display_name: "alice",
        sampling_mode: "coverage_gap",
        target_count: 1,
      },
      [
        {
          session_id: "session_1",
          user_id: "user_1",
          item_id: "item_1",
          item_order: 1,
          record_id: "record_1",
          screenshot_id: "screen_1",
          video_path: "media/videos/record_1.webm",
          video: new Blob(["video"], { type: "video/webm" }),
          self_gesture_description: "points",
          self_intent_description: "selects",
          target_bbox: { x: 0.1, y: 0.2, width: 0.3, height: 0.4 },
          video_metadata: {},
          hand_detected: true,
          uploaded: true,
          created_at: "2026-05-12T00:00:00Z",
          updated_at: "2026-05-12T00:00:00Z",
        },
      ],
      null,
      "2026-05-12T00:00:00Z",
      await getLocalCrossEvaluations("session_1"),
    );

    expect(manifest.collection_package_version).toBe(3);
    expect(manifest.cross_evaluations).toHaveLength(1);
    expect(manifest.cross_evaluations[0].gesture_description).toBe("a pointing gesture");
    expect(manifest.screenshot_ids).toEqual(["screen_1", "screen_source_1"]);
  });
});

describe("syncLocalSessionUploads", () => {
  beforeEach(async () => {
    vi.stubGlobal("indexedDB", new IDBFactory());
    const storage = new Map<string, string>([["gesture_atlas.collect_token.session_retry", "token_retry"]]);
    vi.stubGlobal("localStorage", {
      getItem: (key: string) => storage.get(key) || null,
      setItem: (key: string, value: string) => storage.set(key, value),
      removeItem: (key: string) => storage.delete(key),
      clear: () => storage.clear(),
    });
    vi.stubGlobal("fetch", vi.fn());
  });

  it("keeps and retries a pending record even when the server current item has advanced", async () => {
    await saveLocalSession({ session_id: "session_retry", user_id: "user_1" });
    await saveLocalRecord({
      session_id: "session_retry",
      user_id: "user_1",
      item_id: "item_1",
      item_order: 1,
      record_id: "local_record_1",
      screenshot_id: "screen_1",
      video: new Blob(["video"], { type: "video/webm" }),
      self_gesture_description: "points",
      self_intent_description: "selects",
      target_bbox: { x: 0.1, y: 0.2, width: 0.3, height: 0.4 },
      video_metadata: {},
      hand_detected: true,
      uploaded: false,
      client_record_id: "client_record_1",
    });
    const fetchMock = vi.mocked(fetch);
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ record_id: "record_server_1" }), { status: 200 }));

    const result = await syncLocalSessionUploads("session_retry");

    expect(result).toEqual({ synced: 1, skipped: 0 });
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/collect/sessions/session_retry/items/item_1/submit",
      expect.objectContaining({ method: "POST" }),
    );
  });

  it("keeps a pending record when retry upload does not receive a server receipt", async () => {
    await saveLocalSession({ session_id: "session_retry", user_id: "user_1" });
    await saveLocalRecord({
      session_id: "session_retry",
      user_id: "user_1",
      item_id: "item_1",
      item_order: 1,
      record_id: "local_record_1",
      screenshot_id: "screen_1",
      video: new Blob(["video"], { type: "video/webm" }),
      self_gesture_description: "points",
      self_intent_description: "selects",
      target_bbox: { x: 0.1, y: 0.2, width: 0.3, height: 0.4 },
      video_metadata: {},
      hand_detected: true,
      uploaded: false,
      client_record_id: "client_record_1",
    });
    const fetchMock = vi.mocked(fetch);
    fetchMock.mockRejectedValueOnce(new Error("network unavailable"));

    const first = await syncLocalSessionUploads("session_retry");
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ record_id: "record_server_1" }), { status: 200 }));
    const second = await syncLocalSessionUploads("session_retry");

    expect(first).toEqual({ synced: 0, skipped: 1 });
    expect(second).toEqual({ synced: 1, skipped: 0 });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});

describe("deleteLocalRecordForReview", () => {
  beforeEach(async () => {
    vi.stubGlobal("indexedDB", new IDBFactory());
  });

  it("removes a matching pending record by local or client record id", async () => {
    await saveLocalSession({ session_id: "session_delete", user_id: "user_1" });
    await saveLocalRecord({
      session_id: "session_delete",
      user_id: "user_1",
      item_id: "item_1",
      item_order: 1,
      record_id: "local_record_1",
      screenshot_id: "screen_1",
      video: new Blob(["video"], { type: "video/webm" }),
      self_gesture_description: "points",
      self_intent_description: "selects",
      target_bbox: { x: 0.1, y: 0.2, width: 0.3, height: 0.4 },
      video_metadata: {},
      hand_detected: true,
      uploaded: false,
      client_record_id: "client_record_1",
    });

    await deleteLocalRecordForReview("session_delete", { record_id: "server_record_1", client_record_id: "client_record_1", item_id: "item_1" });
    const preview = await getLocalReviewPreview("session_delete");

    expect(preview?.records).toEqual([]);
  });
});

describe("finalSubmitLocalSession", () => {
  beforeEach(async () => {
    vi.stubGlobal("indexedDB", new IDBFactory());
    const storage = new Map<string, string>([["gesture_atlas.collect_token.session_retry", "token_retry"]]);
    vi.stubGlobal("localStorage", {
      getItem: (key: string) => storage.get(key) || null,
      setItem: (key: string, value: string) => storage.set(key, value),
      removeItem: (key: string) => storage.delete(key),
      clear: () => storage.clear(),
    });
    vi.stubGlobal("fetch", vi.fn());
  });

  it("submits a whole session with the selected representation", async () => {
    await saveLocalSession({ session_id: "session_retry", user_id: "user_1" });
    await saveLocalRecord({
      session_id: "session_retry",
      user_id: "user_1",
      item_id: "item_1",
      item_order: 1,
      record_id: "local_record_1",
      screenshot_id: "screen_1",
      video: new Blob(["video"], { type: "video/webm" }),
      self_gesture_description: "points",
      self_intent_description: "selects",
      target_bbox: { x: 0.1, y: 0.2, width: 0.3, height: 0.4 },
      video_metadata: {},
      hand_detected: true,
      uploaded: false,
      client_record_id: "client_record_1",
      landmarks: [{ t: 0, hands: [[{ x: 0.5, y: 0.5, z: 0 }]] }],
    });
    const fetchMock = vi.mocked(fetch);
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ imported: 1, skipped: 0, records: [] }), { status: 200 }));

    const result = await finalSubmitLocalSession("session_retry", "landmarks_json");
    const form = fetchMock.mock.calls[0][1]?.body as FormData;
    const records = JSON.parse(String(form.get("records_json")));

    expect(result).toEqual({ imported: 1, skipped: 0, records: [] });
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/collect/sessions/session_retry/final-submit",
      expect.objectContaining({ method: "POST" }),
    );
    expect(records[0].upload_representation).toBe("landmarks_json");
    expect(records[0].landmarks).toHaveLength(1);
    expect(form.getAll("video_files")).toHaveLength(0);
  });
});
