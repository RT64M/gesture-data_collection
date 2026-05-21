import { collectTokenHeader } from "@/api/client";
import { t, type Language } from "@/i18n";
import type { NormalizedBbox } from "./bbox";

import { buildStoredZip } from "./zip";

const DB_NAME = "gesture-atlas-collection";
const DB_VERSION = 4;
const SESSION_STORE = "sessions";
const RECORD_STORE = "records";
const QUESTIONNAIRE_STORE = "questionnaires";
const CROSS_EVALUATION_STORE = "crossEvaluations";
const PACKAGE_VERSION = 3;

export type LocalSession = {
  session_id: string;
  user_id: string;
  display_name?: string;
  sampling_mode?: string;
  target_count?: number;
  upload_timing?: "final_review" | "per_record" | string;
  allowed_representations?: UploadRepresentation[];
  cross_evaluation_enabled?: boolean;
  status?: string;
  created_at?: string;
  completed_at?: string;
  language?: Language;
  consent?: {
    accepted: boolean;
    accepted_at: string;
  };
};

export type LocalRecordInput = {
  session_id: string;
  user_id: string;
  item_id: string;
  item_order?: number;
  record_id: string;
  screenshot_id: string;
  system_os?: string;
  video: Blob;
  hand_crop_video?: Blob;
  landmarks?: Array<Record<string, unknown>>;
  self_gesture_description: string;
  self_intent_description: string;
  target_bbox: NormalizedBbox;
  video_metadata: Record<string, unknown>;
  hand_detected: boolean;
  quality_flags?: string[];
  is_active?: boolean;
  replaced_by_record_id?: string;
  client_record_id?: string;
  upload_kind?: "submit" | "retake";
  upload_representation?: UploadRepresentation;
  uploaded: boolean;
};

export type UploadRepresentation = "original_video" | "hand_crop_video" | "landmarks_json";

type LocalRecord = LocalRecordInput & {
  video_path: string;
  created_at: string;
  updated_at: string;
};

type LocalQuestionnaire = {
  session_id: string;
  user_id: string;
  questionnaire: Record<string, unknown>;
  saved_at: string;
};

export type LocalCrossEvaluation = {
  session_id: string;
  task_id: string;
  source_record_id: string;
  source_screenshot_id: string;
  task_order?: number;
  status: "completed" | "skipped";
  gesture_description: string;
  intent_guess: string;
  skipped: boolean;
  client_metadata?: Record<string, unknown>;
  created_at?: string;
  completed_at?: string;
};

type LocalManifestRecord = LocalRecordInput & {
  video_path: string;
  created_at: string;
  updated_at: string;
};

type LocalReviewRecord = {
  record_id: string;
  client_record_id?: string;
  screenshot_id: string;
  item_id: string;
  item_order: number;
  self_gesture_description: string;
  self_intent_description: string;
  target_bbox: NormalizedBbox;
  quality_flags: string[];
  uploaded: boolean;
  video_url: string;
  upload_representation?: UploadRepresentation;
};

export async function saveLocalSession(session: LocalSession) {
  const previous = await get<LocalSession>(SESSION_STORE, session.session_id);
  await put(SESSION_STORE, {
    ...previous,
    ...session,
    status: session.status || previous?.status || "active",
    language: session.language || previous?.language,
  });
}

export async function saveLocalRecord(input: LocalRecordInput) {
  const now = new Date().toISOString();
  const representation = input.upload_representation || "original_video";
  await put(RECORD_STORE, {
    ...input,
    video_path: representation === "landmarks_json" ? `media/landmarks/${input.record_id}.json` : `media/videos/${input.record_id}.webm`,
    upload_representation: representation,
    created_at: now,
    updated_at: now,
  });
  await updateSessionStatus(input.session_id, "active");
}

export async function deleteLocalRecord(recordId: string) {
  const db = await openDb();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(RECORD_STORE, "readwrite");
    tx.objectStore(RECORD_STORE).delete(recordId);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

export async function deleteLocalRecordForReview(
  sessionId: string,
  row: { record_id?: string; client_record_id?: string; item_id?: string },
) {
  const db = await openDb();
  const records = await getRecords(sessionId);
  const keys = new Set([String(row.record_id || ""), String(row.client_record_id || "")].filter(Boolean));
  const itemId = String(row.item_id || "");
  const matches = records.filter((record) => {
    if (keys.has(record.record_id) || keys.has(record.client_record_id || "")) return true;
    return Boolean(itemId && record.item_id === itemId && record.uploaded === false);
  });
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(RECORD_STORE, "readwrite");
    const store = tx.objectStore(RECORD_STORE);
    for (const record of matches) {
      store.delete(record.record_id);
    }
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

export async function saveLocalQuestionnaire(sessionId: string, userId: string, questionnaire: Record<string, unknown>) {
  await put(QUESTIONNAIRE_STORE, {
    session_id: sessionId,
    user_id: userId,
    questionnaire,
    saved_at: new Date().toISOString(),
  });
}

export async function saveLocalCrossEvaluation(input: LocalCrossEvaluation) {
  const now = new Date().toISOString();
  await put(CROSS_EVALUATION_STORE, {
    ...input,
    created_at: input.created_at || now,
    completed_at: input.completed_at || now,
  });
}

export async function getLocalCrossEvaluations(sessionId: string): Promise<LocalCrossEvaluation[]> {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(CROSS_EVALUATION_STORE, "readonly");
    const index = tx.objectStore(CROSS_EVALUATION_STORE).index("session_id");
    const request = index.getAll(sessionId);
    request.onerror = () => reject(request.error);
    request.onsuccess = () => resolve((request.result as LocalCrossEvaluation[]).sort((a, b) => Number(a.task_order || 0) - Number(b.task_order || 0)));
  });
}

export async function buildLocalCollectionZip(sessionId: string): Promise<Blob> {
  const session = await get<LocalSession>(SESSION_STORE, sessionId);
  if (!session) throw new Error(t("localSessionMissingZip"));
  const records = await getRecords(sessionId);
  if (!records.length) throw new Error(t("localRecordsMissing"));
  const questionnaire = await get<LocalQuestionnaire>(QUESTIONNAIRE_STORE, sessionId);
  const crossEvaluations = await getLocalCrossEvaluations(sessionId);
  const completedAt = session.completed_at || new Date().toISOString();
  const manifest = buildCollectionManifest(session, records, questionnaire, completedAt, crossEvaluations);

  await updateSessionStatus(sessionId, "completed", completedAt);
  const files: Array<{ path: string; data: Blob | string }> = [
    { path: "collection_package.json", data: JSON.stringify(manifest, null, 2) },
    ...records.map((record) => {
      if ((record.upload_representation || "original_video") === "landmarks_json") {
        return { path: record.video_path, data: JSON.stringify(record.landmarks || [], null, 2) };
      }
      const data = record.upload_representation === "hand_crop_video" && record.hand_crop_video ? record.hand_crop_video : record.video;
      return { path: record.video_path, data };
    }),
  ];
  if (questionnaire) {
    files.push({
      path: `questionnaires/${session.user_id}.json`,
      data: JSON.stringify(questionnaire.questionnaire, null, 2),
    });
  }
  return buildStoredZip(files);
}

export function buildCollectionManifest(
  session: LocalSession,
  records: LocalManifestRecord[],
  questionnaire: LocalQuestionnaire | null | undefined,
  completedAt: string,
  crossEvaluations: LocalCrossEvaluation[] = [],
) {
  const screenshotIds = Array.from(
    new Set([
      ...records.map((record) => record.screenshot_id),
      ...crossEvaluations.map((item) => item.source_screenshot_id),
    ]),
  ).sort();
  return {
    collection_package_version: PACKAGE_VERSION,
    package_id: `pkg_local_${Date.now().toString(36)}`,
    session: {
      session_id: session.session_id,
      sampling_mode: session.sampling_mode || "",
      target_count: session.target_count || records.length,
      upload_timing: session.upload_timing || "final_review",
      allowed_representations: session.allowed_representations || ["original_video", "hand_crop_video", "landmarks_json"],
      status: "completed",
      created_at: session.created_at || "",
      completed_at: completedAt,
      language: session.language || undefined,
      consent: session.consent || null,
    },
    user: {
      user_id: session.user_id,
      display_name: session.display_name || session.user_id,
      source_note: "created_from_collection",
    },
    records: records.map((record) => {
      const representation = record.upload_representation || "original_video";
      return {
        record_id: record.record_id,
        item_id: record.item_id,
        item_order: record.item_order || 0,
        screenshot_id: record.screenshot_id,
        system_os: record.system_os || "",
        video_path: representation === "landmarks_json" ? `media/landmarks/${record.record_id}.json` : `media/videos/${record.record_id}.webm`,
        self_gesture_description: record.self_gesture_description,
        self_intent_description: record.self_intent_description,
        target_bbox: record.target_bbox,
        video_metadata: {
          ...(record.video_metadata || {}),
          representation,
        },
        upload_representation: representation,
        quality_flags: record.quality_flags || [],
        hand_detected: Boolean(record.hand_detected),
        is_active: record.is_active !== false,
        replaced_by_record_id: record.replaced_by_record_id || "",
        client_record_id: record.client_record_id || record.record_id,
        notes: `local_uploaded=${record.uploaded ? "true" : "false"}`,
        created_at: record.created_at,
        updated_at: record.updated_at,
      };
    }),
    cross_evaluations: crossEvaluations.map((item) => ({
      task_id: item.task_id,
      session_id: item.session_id,
      evaluator_user_id: session.user_id,
      source_record_id: item.source_record_id,
      source_screenshot_id: item.source_screenshot_id,
      task_order: item.task_order || 0,
      status: item.status,
      gesture_description: item.gesture_description,
      intent_guess: item.intent_guess,
      skipped: Boolean(item.skipped),
      client_metadata: item.client_metadata || {},
      created_at: item.created_at || "",
      completed_at: item.completed_at || "",
    })),
    questionnaire: questionnaire?.questionnaire || null,
    screenshot_ids: screenshotIds,
  };
}

export async function getLocalReviewPreview(sessionId: string): Promise<Record<string, unknown> | null> {
  const session = await get<LocalSession>(SESSION_STORE, sessionId);
  if (!session) return null;
  const records = await getRecords(sessionId);
  const questionnaire = await get<LocalQuestionnaire>(QUESTIONNAIRE_STORE, sessionId);
  return {
    session: {
      session_id: session.session_id,
      user_id: session.user_id,
      display_name: session.display_name || session.user_id,
      sampling_mode: session.sampling_mode || "",
      target_count: session.target_count || records.length,
      upload_timing: session.upload_timing || "final_review",
      allowed_representations: session.allowed_representations || ["original_video", "hand_crop_video", "landmarks_json"],
      status: session.status || "completed",
      created_at: session.created_at || "",
      completed_at: session.completed_at || "",
      language: session.language || undefined,
    },
    records: records.map((record): LocalReviewRecord => ({
      record_id: record.record_id,
      client_record_id: record.client_record_id || record.record_id,
      screenshot_id: record.screenshot_id,
      self_gesture_description: record.self_gesture_description,
      self_intent_description: record.self_intent_description,
      target_bbox: record.target_bbox,
      quality_flags: record.quality_flags || [],
      uploaded: record.uploaded,
      item_id: record.item_id,
      item_order: record.item_order || 0,
      video_url: URL.createObjectURL(record.video),
      upload_representation: record.upload_representation || "original_video",
    })),
    questionnaire: questionnaire?.questionnaire || null,
  };
}

export async function finalSubmitLocalSession(sessionId: string, representation: UploadRepresentation): Promise<Record<string, unknown>> {
  const session = await get<LocalSession>(SESSION_STORE, sessionId);
  if (!session) {
    throw new Error(t("localSessionMissing"));
  }
  const records = await getRecords(sessionId);
  const normalizedRecords = records.map((record) => ({
    ...record,
    upload_representation: representation,
    video_path: representation === "landmarks_json" ? `media/landmarks/${record.record_id}.json` : `media/videos/${record.record_id}.webm`,
  }));
  const form = new FormData();
  const payload = normalizedRecords.map((record) => ({
    client_record_id: record.client_record_id || record.record_id,
    item_id: record.item_id,
    screenshot_id: record.screenshot_id,
    system_os: record.system_os || "",
    self_gesture_description: record.self_gesture_description,
    self_intent_description: record.self_intent_description,
    target_bbox: record.target_bbox,
    video_metadata: {
      ...(record.video_metadata || {}),
      representation,
    },
    hand_detected: Boolean(record.hand_detected),
    upload_representation: representation,
    landmarks: representation === "landmarks_json" ? record.landmarks || [] : [],
  }));
  form.append("records_json", JSON.stringify(payload));
  if (representation !== "landmarks_json") {
    for (const record of normalizedRecords) {
      const blob = representation === "hand_crop_video" && record.hand_crop_video ? record.hand_crop_video : record.video;
      form.append("video_files", await ensureUploadBlob(blob), `${record.client_record_id || record.record_id}.webm`);
    }
  }
  const response = await fetch(`/api/collect/sessions/${sessionId}/final-submit`, {
    method: "POST",
    headers: collectTokenHeader(sessionId),
    body: form,
  });
  const text = await response.text();
  const result = text ? JSON.parse(text) : {};
  if (!response.ok) {
    throw new Error(String(result.detail || t("submitFailed")));
  }
  for (const record of normalizedRecords) {
    await put(RECORD_STORE, {
      ...record,
      uploaded: true,
      updated_at: new Date().toISOString(),
    });
  }
  return result;
}

export async function syncLocalSessionUploads(sessionId: string): Promise<{ synced: number; skipped: number }> {
  const session = await get<LocalSession>(SESSION_STORE, sessionId);
  if (!session) {
    throw new Error(t("localSessionMissing"));
  }
  const pending = await getPendingRecords(sessionId);
  if (!pending.length) {
    return { synced: 0, skipped: 0 };
  }
  const headers = collectTokenHeader(sessionId);
  let synced = 0;
  let skipped = 0;
  for (const record of pending) {
    const form = new FormData();
    form.append("hand_detected", "true");
    form.append("self_gesture_description", record.self_gesture_description);
    form.append("self_intent_description", record.self_intent_description);
    form.append("target_bbox", JSON.stringify(record.target_bbox));
    form.append("video_metadata", JSON.stringify(record.video_metadata || {}));
    form.append("client_record_id", record.client_record_id || record.record_id);
    form.append("video_file", await ensureUploadBlob(record.video), `${record.record_id}.webm`);
    const action = record.upload_kind === "retake" ? "retake" : "submit";
    let response: Response;
    try {
      response = await fetch(`/api/collect/sessions/${sessionId}/items/${record.item_id}/${action}`, {
        method: "POST",
        headers,
        body: form,
      });
    } catch {
      skipped += 1;
      continue;
    }
    if (!response.ok) {
      skipped += 1;
      continue;
    }
    const payload = await response.json();
    if (payload.record_id) {
      await deleteLocalRecord(record.record_id);
      await put(RECORD_STORE, {
        ...record,
        record_id: String(payload.record_id),
        video_path: `media/videos/${String(payload.record_id)}.webm`,
        uploaded: true,
        updated_at: new Date().toISOString(),
      });
      synced += 1;
    } else {
      skipped += 1;
    }
  }
  return { synced, skipped };
}

export async function downloadServerCollectionZip(sessionId: string): Promise<Blob> {
  const response = await fetch(`/api/collect/sessions/${encodeURIComponent(sessionId)}/package.zip`, {
    headers: collectTokenHeader(sessionId),
    credentials: "same-origin",
  });
  if (!response.ok) {
    throw new Error("server zip download failed");
  }
  return response.blob();
}

export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function getLocalSession(sessionId: string): Promise<LocalSession | null> {
  return get<LocalSession>(SESSION_STORE, sessionId);
}

async function getRecords(sessionId: string): Promise<LocalRecord[]> {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(RECORD_STORE, "readonly");
    const index = tx.objectStore(RECORD_STORE).index("session_id");
    const request = index.getAll(sessionId);
    request.onerror = () => reject(request.error);
    request.onsuccess = () => resolve((request.result as LocalRecord[]).sort((a, b) => (a.item_order || 0) - (b.item_order || 0)));
  });
}

async function getPendingRecords(sessionId: string): Promise<LocalRecord[]> {
  return (await getRecords(sessionId)).filter((record) => !record.uploaded);
}

async function ensureUploadBlob(value: Blob): Promise<Blob> {
  if (value instanceof Blob) {
    return value;
  }
  const blobLike = value as Blob & { arrayBuffer?: () => Promise<ArrayBuffer>; type?: string };
  if (typeof blobLike.arrayBuffer === "function") {
    return new Blob([await blobLike.arrayBuffer()], { type: blobLike.type || "video/webm" });
  }
  return new Blob([value as BlobPart], { type: "video/webm" });
}

async function updateSessionStatus(sessionId: string, status: string, completedAt = "") {
  const session = await get<LocalSession>(SESSION_STORE, sessionId);
  if (!session) return;
  await put(SESSION_STORE, {
    ...session,
    status,
    completed_at: completedAt || session.completed_at || "",
  });
}

async function put(storeName: string, value: unknown) {
  const db = await openDb();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(storeName, "readwrite");
    tx.objectStore(storeName).put(value);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

async function get<T>(storeName: string, key: IDBValidKey): Promise<T | null> {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, "readonly");
    const request = tx.objectStore(storeName).get(key);
    request.onerror = () => reject(request.error);
    request.onsuccess = () => resolve((request.result as T | undefined) || null);
  });
}

let dbPromise: Promise<IDBDatabase> | null = null;

function openDb(): Promise<IDBDatabase> {
  if (dbPromise) return dbPromise;
  dbPromise = new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, DB_VERSION);
    request.onerror = () => reject(request.error);
    request.onupgradeneeded = () => {
      const db = request.result;
      if (!db.objectStoreNames.contains(SESSION_STORE)) {
        db.createObjectStore(SESSION_STORE, { keyPath: "session_id" });
      }
      if (!db.objectStoreNames.contains(RECORD_STORE)) {
        const store = db.createObjectStore(RECORD_STORE, { keyPath: "record_id" });
        store.createIndex("session_id", "session_id", { unique: false });
      } else {
        const store = request.transaction?.objectStore(RECORD_STORE);
        if (store && !store.indexNames.contains("session_id")) {
          store.createIndex("session_id", "session_id", { unique: false });
        }
      }
      if (!db.objectStoreNames.contains(QUESTIONNAIRE_STORE)) {
        db.createObjectStore(QUESTIONNAIRE_STORE, { keyPath: "session_id" });
      }
      if (!db.objectStoreNames.contains(CROSS_EVALUATION_STORE)) {
        const store = db.createObjectStore(CROSS_EVALUATION_STORE, { keyPath: "task_id" });
        store.createIndex("session_id", "session_id", { unique: false });
      } else {
        const store = request.transaction?.objectStore(CROSS_EVALUATION_STORE);
        if (store && !store.indexNames.contains("session_id")) {
          store.createIndex("session_id", "session_id", { unique: false });
        }
      }
    };
    request.onsuccess = () => resolve(request.result);
  });
  return dbPromise;
}
