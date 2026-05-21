<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref } from "vue";
import { ElMessage } from "element-plus/es/components/message/index";
import { ElMessageBox } from "element-plus/es/components/message-box/index";
import { useRoute, useRouter } from "vue-router";
import { api, collectTokenHeader } from "@/api/client";
import { gridCellsToBbox, isUsableBbox, type NormalizedBbox } from "@/collect/bbox";
import { saveLocalCrossEvaluation, saveLocalRecord, saveLocalSession } from "@/collect/localPackage";
import { applySessionLanguage } from "@/collect/sessionLanguage";
import { t } from "@/i18n";

type MediaPipeConfig = {
  module_url: string;
  wasmRoot: string;
  modelPath: string;
};

type HandLandmarker = {
  detectForVideo: (video: HTMLVideoElement, timestamp: number) => { landmarks?: Array<Array<{ x: number; y: number }>> };
};

const HAND_CONNECTIONS = [
  [0, 1], [1, 2], [2, 3], [3, 4],
  [0, 5], [5, 6], [6, 7], [7, 8],
  [5, 9], [9, 10], [10, 11], [11, 12],
  [9, 13], [13, 14], [14, 15], [15, 16],
  [13, 17], [17, 18], [18, 19], [19, 20],
  [0, 17],
];

const route = useRoute();
const router = useRouter();
const session = ref<Record<string, unknown> | null>(null);
const item = ref<Record<string, unknown> | null>(null);
const progress = ref<Record<string, number> | null>(null);
const nextTask = ref<Record<string, unknown> | null>(null);
const crossEvaluation = ref<Record<string, unknown> | null>(null);
const crossGesture = ref("");
const crossIntent = ref("");
const isCrossSubmitting = ref(false);
const isCrossSkipping = ref(false);
const gesture = ref("");
const intent = ref("");
const recordedBlob = ref<Blob | null>(null);
const recordedVideoUrl = ref("");
const targetBbox = ref<NormalizedBbox | null>(null);
const selectedGridCells = ref<number[]>([]);
const isRecording = ref(false);
const isSubmitting = ref(false);
const isSkipping = ref(false);
const isStopping = ref(false);
const cameraReady = ref(false);
const handDetected = ref(false);
const mediapipeStatus = ref(t("mediapipeLoading"));
const recordingStatus = ref(t("cameraPreparing"));
const recordingPhase = ref<"idle" | "countdown" | "recording" | "recorded">("idle");
const entryStep = ref<"record" | "describe">("record");
const countdownValue = ref(0);
const cameraError = ref("");
const videoRef = ref<HTMLVideoElement | null>(null);
const overlayRef = ref<HTMLCanvasElement | null>(null);
const GRID_SIZE = 4;
const CAPTURE_WINDOW_MS = 4000;
const PERSISTED_WINDOW_MS = CAPTURE_WINDOW_MS;
const PERSISTED_OFFSET_MS = 0;
const MEDIA_RECORDER_TIMESLICE_MS = 250;
const allGridCells = Array.from({ length: GRID_SIZE * GRID_SIZE }, (_, index) => index);
const allGridSelected = computed(() => selectedGridCells.value.length === allGridCells.length);
const regionControlsEnabled = computed(() => Boolean(entryStep.value === "describe" && recordedBlob.value && handDetected.value && !isRecording.value));
const currentRecordNumber = computed(() => {
  const completed = Number(progress.value?.completed_count ?? item.value?.completed_count ?? 0);
  return Math.max(1, completed + 1);
});
const targetRecordCount = computed(() => {
  const total = Number(progress.value?.total_count ?? item.value?.total_count ?? session.value?.target_count ?? 0);
  return Math.max(total, currentRecordNumber.value);
});
const skippedCount = computed(() => Number(progress.value?.skipped_count || 0));
const isCrossEvaluationMode = computed(() => nextTask.value?.type === "cross_evaluation" && crossEvaluation.value);
const progressLabel = computed(() => {
  if (t("progressRecordPrefix") === "Record") {
    return `Record ${currentRecordNumber.value} of ${targetRecordCount.value}`;
  }
  return `${t("progressRecordPrefix")} ${currentRecordNumber.value} ${t("progressRecordOf")} ${targetRecordCount.value}`;
});
const stepItems = computed(() => [
  `1. ${t("recordStep")}`,
  `2. ${t("describeStep")}`,
  `3. ${t("submitStep")}`,
]);
const recordingCueVisible = computed(
  () =>
    recordingPhase.value === "countdown" ||
    recordingPhase.value === "recording",
);
const canSubmitRecord = computed(
  () =>
    Boolean(recordedBlob.value) &&
    handDetected.value &&
    isUsableBbox(targetBbox.value) &&
    Boolean(gesture.value.trim()) &&
    Boolean(intent.value.trim()) &&
    !isRecording.value &&
    !isSubmitting.value,
);

let stream: MediaStream | null = null;
let mediaRecorder: MediaRecorder | null = null;
let handLandmarker: HandLandmarker | null = null;
let animationFrame = 0;
let stopTimer = 0;
let countdownTimer = 0;
let persistedStartTimer = 0;
let persistedStopTimer = 0;
let uiRecordedTimer = 0;
let recordingStartedAt = 0;
let recordingDurationMs = 0;
let recordingVideoWidth = 0;
let recordingVideoHeight = 0;
let recordingMirrored = false;
let mirroredRecordingStream: MediaStream | null = null;
let mirroredRecordingFrame = 0;
let mirroredRecordingCanvas: HTMLCanvasElement | null = null;
let recordingGeneration = 0;
let capturedLandmarkFrames: Array<Record<string, unknown>> = [];

async function load() {
  await applySessionLanguage(String(route.params.sessionId || ""));
  const itemId = String(route.params.itemId || "");
  const crossTaskId = String(route.params.taskId || "");
  if (crossTaskId) {
    const sessionPayload = await api<{ session: Record<string, unknown>; item: Record<string, unknown> | null; next_task?: Record<string, unknown>; progress?: Record<string, number> }>(`/api/collect/sessions/${route.params.sessionId}`);
    session.value = sessionPayload.session;
    item.value = null;
    nextTask.value = { type: "cross_evaluation", task_id: crossTaskId };
    progress.value = sessionPayload.progress || null;
    await loadCrossEvaluation(crossTaskId);
    return;
  }
  const url = itemId
    ? `/api/collect/sessions/${route.params.sessionId}/items/${itemId}`
    : `/api/collect/sessions/${route.params.sessionId}`;
  const payload = await api<{ session: Record<string, unknown>; item: Record<string, unknown> | null; next_task?: Record<string, unknown>; progress?: Record<string, number> }>(url);
  session.value = payload.session;
  item.value = payload.item;
  nextTask.value = payload.next_task || null;
  progress.value = payload.progress || null;
  crossEvaluation.value = null;
  crossGesture.value = "";
  crossIntent.value = "";
  resetRecordingState({ clearDescriptions: true });
  clearTargetRegion();
  try {
    await saveLocalSession({
      session_id: String(payload.session.session_id || route.params.sessionId),
      user_id: String(payload.session.user_id || ""),
      display_name: String(payload.session.display_name || payload.session.user_id || ""),
      sampling_mode: String(payload.session.sampling_mode || ""),
      target_count: Number(payload.session.target_count || 0),
      upload_timing: String(payload.session.upload_timing || "final_review"),
      allowed_representations: Array.isArray(payload.session.allowed_representations)
        ? (payload.session.allowed_representations as any)
        : ["original_video", "hand_crop_video", "landmarks_json"],
      status: String(payload.session.status || "active"),
      created_at: String(payload.session.created_at || ""),
      completed_at: String(payload.session.completed_at || ""),
    });
  } catch (error) {
    console.warn(error);
  }
  if (!item.value && nextTask.value?.type === "cross_evaluation" && !itemId) {
    await loadCrossEvaluation(String(nextTask.value.task_id || ""));
    return;
  }
  if (!item.value && !itemId) {
    await router.push(`/collect/review/${route.params.sessionId}`);
    return;
  }
  if (item.value && cameraReady.value) resetManualRecordingPrompt();
}

async function loadCrossEvaluation(taskId: string) {
  if (!taskId) return;
  crossEvaluation.value = await api(`/api/collect/sessions/${route.params.sessionId}/cross-evaluations/${taskId}`);
}

async function initMediaPipe() {
  try {
    const config = await api<MediaPipeConfig>("/api/collect/mediapipe-config");
    const module = await import(/* @vite-ignore */ config.module_url);
    const vision = await module.FilesetResolver.forVisionTasks(config.wasmRoot);
    handLandmarker = await module.HandLandmarker.createFromOptions(vision, {
      baseOptions: { modelAssetPath: config.modelPath },
      runningMode: "VIDEO",
      numHands: 2,
      minHandDetectionConfidence: 0.5,
      minHandPresenceConfidence: 0.5,
      minTrackingConfidence: 0.5,
    });
    mediapipeStatus.value = t("mediapipeReady");
  } catch (error) {
    console.error(error);
    mediapipeStatus.value = t("mediapipeFailed");
  }
}

async function ensureStream() {
  if (!stream || !stream.getTracks().some((track) => track.readyState === "live")) {
    stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
  }
  await nextTick();
  const video = videoRef.value;
  if (!video) return;
  video.srcObject = stream;
  video.muted = true;
  await video.play();
}

async function prepareCamera() {
  try {
    await ensureStream();
    cameraReady.value = true;
    recordingStatus.value = t("cameraReady");
    startLandmarkLoop();
    resetManualRecordingPrompt();
  } catch (error) {
    console.error(error);
    cameraReady.value = false;
    cameraError.value = t("cameraOpenFailed");
    recordingStatus.value = t("cameraUnavailable");
  }
}

async function startRecordingFlow(expectedGeneration?: number | Event) {
  const generationGuard = typeof expectedGeneration === "number" ? expectedGeneration : undefined;
  if (generationGuard !== undefined && generationGuard !== recordingGeneration) return;
  if (isRecording.value) return;
  const attemptGeneration = advanceRecordingGeneration();
  window.clearInterval(countdownTimer);
  window.clearTimeout(stopTimer);
  resetRecordedVideo();
  recordedBlob.value = null;
  handDetected.value = false;
  clearTargetRegion();
  try {
    await ensureStream();
    cameraReady.value = true;
    if (attemptGeneration !== recordingGeneration) return;
    startCountdown(attemptGeneration);
  } catch (error) {
    console.error(error);
    cameraReady.value = false;
    cameraError.value = t("cameraOpenFailed");
    recordingStatus.value = t("cameraUnavailable");
    recordingPhase.value = "idle";
  }
}

function startCountdown(generation: number) {
  let remaining = 3;
  recordingPhase.value = "countdown";
  countdownValue.value = remaining;
  recordingStatus.value = `${t("countdownPrefix")} ${remaining}`;
  countdownTimer = window.setInterval(() => {
    if (generation !== recordingGeneration) {
      window.clearInterval(countdownTimer);
      return;
    }
    remaining -= 1;
    countdownValue.value = remaining;
    if (remaining <= 0) {
      window.clearInterval(countdownTimer);
      void startRecording(generation);
      return;
    }
    recordingStatus.value = `${t("countdownPrefix")} ${remaining}`;
  }, 1000);
}

async function startRecording(generation: number) {
  if (generation !== recordingGeneration) return;
  if (!stream) return;
  const mimeType = MediaRecorder.isTypeSupported("video/webm") ? "video/webm" : "";
  const chunks: BlobPart[] = [];
  const recordingStream = createMirroredRecordingStream();
  if (!recordingStream) {
    recordingPhase.value = "idle";
    recordingStatus.value = t("recordingUnsupported");
    cameraError.value = t("recordingUnsupported");
    return;
  }
  const recorder = new MediaRecorder(recordingStream, mimeType ? { mimeType } : undefined);
  mediaRecorder = recorder;
  let persistedStopped = false;
  let captureWindowComplete = false;
  recorder.ondataavailable = (event) => {
    if (event.data.size > 0) chunks.push(event.data);
  };
  recorder.onstop = () => {
    if (generation !== recordingGeneration) return;
    persistedStopped = true;
    if (!captureWindowComplete) return;
    finalizeRecording(generation, recorder, chunks);
  };
  const finishCaptureWindow = () => {
    if (generation !== recordingGeneration) return;
    captureWindowComplete = true;
    if (recorder.state === "recording") {
      recorder.requestData();
      recorder.stop();
      return;
    }
    if (persistedStopped) finalizeRecording(generation, recorder, chunks);
  };
  isRecording.value = true;
  capturedLandmarkFrames = [];
  recordingPhase.value = "recording";
  recordingStartedAt = performance.now();
  recordingStatus.value = t("recordingThreeSeconds");
  recorder.start(MEDIA_RECORDER_TIMESLICE_MS);
  window.clearTimeout(stopTimer);
  uiRecordedTimer = window.setTimeout(finishCaptureWindow, CAPTURE_WINDOW_MS);
}

function finalizeRecording(generation: number, recorder: MediaRecorder, chunks: BlobPart[]) {
  if (generation !== recordingGeneration) return;
  if (!isRecording.value && recordingPhase.value === "recorded") return;
    recordingDurationMs = PERSISTED_WINDOW_MS;
    stopMirroredRecordingStream();
    recordedBlob.value = new Blob(chunks, { type: "video/webm" });
    recordedVideoUrl.value = URL.createObjectURL(recordedBlob.value);
    isRecording.value = false;
    recordingPhase.value = "recorded";
    recordingStatus.value = handDetected.value ? t("videoRecorded") : t("handMissingAfterRecord");
    clearOverlay();
    if (mediaRecorder === recorder) mediaRecorder = null;
}

function createMirroredRecordingStream() {
  stopMirroredRecordingStream();
  const video = videoRef.value;
  if (!video) return null;
  const captureStream = (HTMLCanvasElement.prototype as HTMLCanvasElement & {
    captureStream?: (frameRate?: number) => MediaStream;
  }).captureStream;
  if (!captureStream) return null;
  const width = video.videoWidth || 640;
  const height = video.videoHeight || 480;
  recordingVideoWidth = width;
  recordingVideoHeight = height;
  recordingMirrored = true;

  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  mirroredRecordingCanvas = canvas;

  const drawMirroredFrame = () => {
    if (!mirroredRecordingCanvas) return;
    ctx.clearRect(0, 0, width, height);
    if (video.readyState >= 2) {
      ctx.save();
      ctx.translate(width, 0);
      ctx.scale(-1, 1);
      ctx.drawImage(video, 0, 0, width, height);
      ctx.restore();
    }
    mirroredRecordingFrame = window.requestAnimationFrame(drawMirroredFrame);
  };
  drawMirroredFrame();
  mirroredRecordingStream = captureStream.call(canvas, 30);
  return mirroredRecordingStream;
}

function stopMirroredRecordingStream() {
  if (mirroredRecordingFrame) {
    window.cancelAnimationFrame(mirroredRecordingFrame);
    mirroredRecordingFrame = 0;
  }
  mirroredRecordingStream?.getTracks().forEach((track) => track.stop());
  mirroredRecordingStream = null;
  mirroredRecordingCanvas = null;
}

function stopRecording(expectedGeneration?: number) {
  if (expectedGeneration !== undefined && expectedGeneration !== recordingGeneration) return;
  window.clearTimeout(persistedStartTimer);
  window.clearTimeout(persistedStopTimer);
  window.clearTimeout(uiRecordedTimer);
  if (mediaRecorder?.state === "recording") {
    mediaRecorder.stop();
  }
}

function startLandmarkLoop() {
  if (animationFrame) return;
  const loop = () => {
    detectHands();
    animationFrame = window.requestAnimationFrame(loop);
  };
  animationFrame = window.requestAnimationFrame(loop);
}

function detectHands() {
  const video = videoRef.value;
  if (!video || !handLandmarker || video.readyState < 2) return;
  let result: { landmarks?: Array<Array<{ x: number; y: number }>> };
  try {
    result = handLandmarker.detectForVideo(video, performance.now());
  } catch (error) {
    console.warn(error);
    return;
  }
  const landmarks = result.landmarks || [];
  if (landmarks.length) {
    drawLandmarks(landmarks);
    if (isRecording.value) {
      const timestamp = recordingStartedAt ? Math.round(performance.now() - recordingStartedAt) : 0;
      if (timestamp >= PERSISTED_OFFSET_MS && timestamp <= PERSISTED_OFFSET_MS + PERSISTED_WINDOW_MS) {
        handDetected.value = true;
        capturedLandmarkFrames.push({
          t: timestamp - PERSISTED_OFFSET_MS,
          hands: landmarks,
        });
      }
    }
    return;
  }
  clearOverlay();
}

function drawLandmarks(landmarks: Array<Array<{ x: number; y: number }>>) {
  const canvas = overlayRef.value;
  const video = videoRef.value;
  if (!canvas || !video) return;
  resizeCanvas(canvas, video);
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.lineWidth = 3;
  ctx.strokeStyle = "#00a38f";
  ctx.fillStyle = "#d94f3d";
  for (const hand of landmarks) {
    for (const [start, end] of HAND_CONNECTIONS) {
      const a = hand[start];
      const b = hand[end];
      if (!a || !b) continue;
      ctx.beginPath();
      ctx.moveTo(a.x * canvas.width, a.y * canvas.height);
      ctx.lineTo(b.x * canvas.width, b.y * canvas.height);
      ctx.stroke();
    }
    for (const point of hand) {
      ctx.beginPath();
      ctx.arc(point.x * canvas.width, point.y * canvas.height, 4, 0, Math.PI * 2);
      ctx.fill();
    }
  }
}

function resizeCanvas(canvas: HTMLCanvasElement, anchor: HTMLElement) {
  const rect = anchor.getBoundingClientRect();
  const width = Math.max(1, Math.floor(rect.width));
  const height = Math.max(1, Math.floor(rect.height));
  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width;
    canvas.height = height;
  }
}

function clearOverlay() {
  const canvas = overlayRef.value;
  const ctx = canvas?.getContext("2d");
  if (canvas && ctx) ctx.clearRect(0, 0, canvas.width, canvas.height);
}

function toggleGridCell(index: number) {
  if (!regionControlsEnabled.value) return;
  selectedGridCells.value = selectedGridCells.value.includes(index)
    ? selectedGridCells.value.filter((cell) => cell !== index)
    : [...selectedGridCells.value, index].sort((a, b) => a - b);
  syncTargetBboxFromGrid();
}

function selectAllGridCells() {
  if (!regionControlsEnabled.value) return;
  selectedGridCells.value = [...allGridCells];
  syncTargetBboxFromGrid();
}

function toggleGridRow(rowIndex: number) {
  if (!regionControlsEnabled.value) return;
  toggleGridGroup(Array.from({ length: GRID_SIZE }, (_, columnIndex) => rowIndex * GRID_SIZE + columnIndex));
}

function toggleGridColumn(columnIndex: number) {
  if (!regionControlsEnabled.value) return;
  toggleGridGroup(Array.from({ length: GRID_SIZE }, (_, rowIndex) => rowIndex * GRID_SIZE + columnIndex));
}

function toggleGridGroup(cells: number[]) {
  const selected = new Set(selectedGridCells.value);
  const allSelected = cells.every((cell) => selected.has(cell));
  for (const cell of cells) {
    if (allSelected) selected.delete(cell);
    else selected.add(cell);
  }
  selectedGridCells.value = Array.from(selected).sort((a, b) => a - b);
  syncTargetBboxFromGrid();
}

function clearTargetRegion() {
  selectedGridCells.value = [];
  targetBbox.value = null;
}

function syncTargetBboxFromGrid() {
  targetBbox.value = gridCellsToBbox(selectedGridCells.value, GRID_SIZE, GRID_SIZE);
}

function bboxStyle(bbox: NormalizedBbox | null) {
  if (!bbox) return {};
  return {
    left: `${bbox.x * 100}%`,
    top: `${bbox.y * 100}%`,
    width: `${bbox.width * 100}%`,
    height: `${bbox.height * 100}%`,
  };
}

function screenshotSrc(row: Record<string, unknown> | null) {
  if (!row) return "";
  return `/api/collect/media/screenshots/${row.screenshot_id}`;
}

function videoMetadata() {
  const video = videoRef.value;
  return {
    browser: browserFamily(),
    platform: navigator.platform || "",
    viewport_width: window.innerWidth,
    viewport_height: window.innerHeight,
    video_width: recordingVideoWidth || video?.videoWidth || 0,
    video_height: recordingVideoHeight || video?.videoHeight || 0,
    duration_ms: recordingDurationMs,
    capture_window_ms: CAPTURE_WINDOW_MS,
    persisted_window_ms: PERSISTED_WINDOW_MS,
    persisted_offset_ms: PERSISTED_OFFSET_MS,
    file_size: recordedBlob.value?.size || 0,
    mirrored: recordingMirrored,
    target_grid_cells: selectedGridCells.value.map((cell) => cell + 1),
  };
}

function browserFamily() {
  const ua = navigator.userAgent;
  if (ua.includes("Firefox")) return "firefox";
  if (ua.includes("Edg/")) return "edge";
  if (ua.includes("Chrome/")) return "chrome";
  if (ua.includes("Safari/")) return "safari";
  return "unknown";
}

async function submit() {
  if (!recordedBlob.value || !item.value || isSubmitting.value || isSkipping.value) return;
  if (!handDetected.value) {
    ElMessage.warning(t("handMissingAfterRecord"));
    return;
  }
  if (!isUsableBbox(targetBbox.value)) {
    ElMessage.warning(t("bboxRequired"));
    return;
  }
  if (!gesture.value.trim() || !intent.value.trim()) {
    ElMessage.warning(t("gestureIntentRequired"));
    return;
  }
  isSubmitting.value = true;
  const clientRecordId = `local_${route.params.sessionId}_${item.value.item_id}_${Date.now().toString(36)}`;
  const isRetake = Boolean(route.params.itemId);
  const metadata = videoMetadata();
  const handCropBlob = await buildHandCropVideo();
  const localRecord = {
    session_id: String(route.params.sessionId),
    user_id: String(session.value?.user_id || ""),
    item_id: String(item.value.item_id),
    item_order: Number(item.value.item_order || 0),
    record_id: clientRecordId,
    screenshot_id: String(item.value.screenshot_id),
    system_os: String(item.value.system_os || ""),
    video: recordedBlob.value,
    hand_crop_video: handCropBlob || undefined,
    landmarks: capturedLandmarkFrames,
    self_gesture_description: gesture.value,
    self_intent_description: intent.value,
    target_bbox: targetBbox.value,
    video_metadata: metadata,
    hand_detected: true,
    quality_flags: [],
    is_active: true,
    client_record_id: clientRecordId,
    upload_kind: isRetake ? "retake" : "submit",
    uploaded: false,
  };
  try {
    const uploadTiming = String(session.value?.upload_timing || "final_review");
    const localSaved = await savePendingLocalRecord(localRecord, { quiet: true });
    const endpoint = isRetake
      ? `/api/collect/sessions/${route.params.sessionId}/items/${item.value.item_id}/retake`
      : uploadTiming === "per_record" || !localSaved
        ? `/api/collect/sessions/${route.params.sessionId}/items/${item.value.item_id}/submit`
        : `/api/collect/sessions/${route.params.sessionId}/items/${item.value.item_id}/defer`;
    const response = isRetake
      ? await submitRetakeRecord(endpoint, metadata, clientRecordId)
      : uploadTiming === "per_record" || !localSaved
        ? await submitRecordFile(endpoint, metadata, clientRecordId)
        : await fetch(endpoint, {
            method: "POST",
            headers: collectTokenHeader(route.params.sessionId),
          });
    const payload = await readJsonPayload(response);
    if (!response.ok) {
      ElMessage.error(String(payload.detail || t("submitFailed")));
      return;
    }
    if (payload.record_id) {
      await saveUploadedLocalRecord(localRecord, String(payload.record_id));
    }
    if (isRetake) {
      await router.push(`/collect/review/${route.params.sessionId}`);
      return;
    }
    if (payload.next === "questionnaire") {
      await router.push(`/collect/questionnaire/${payload.user_id}?session=${route.params.sessionId}`);
      return;
    }
    if (payload.next_task?.type === "cross_evaluation") {
      nextTask.value = payload.next_task as Record<string, unknown>;
      item.value = null;
      progress.value = payload.progress as Record<string, number>;
      recordedBlob.value = null;
      resetRecordedVideo();
      handDetected.value = false;
      clearTargetRegion();
      gesture.value = "";
      intent.value = "";
      await loadCrossEvaluation(String(payload.next_task.task_id || ""));
      return;
    }
    if (payload.progress) {
      progress.value = payload.progress as Record<string, number>;
    }
    if (payload.next === "review") {
      await router.push(`/collect/review/${route.params.sessionId}`);
      return;
    }
    recordedBlob.value = null;
    resetRecordedVideo();
    handDetected.value = false;
    clearTargetRegion();
    gesture.value = "";
    intent.value = "";
    await load();
  } catch (error) {
    console.error(error);
    ElMessage.error(error instanceof Error && error.message ? error.message : t("submitFailed"));
  } finally {
    isSubmitting.value = false;
  }
}

async function submitRetakeRecord(endpoint: string, metadata: Record<string, unknown>, clientRecordId: string) {
  return submitRecordFile(endpoint, metadata, clientRecordId);
}

async function submitRecordFile(endpoint: string, metadata: Record<string, unknown>, clientRecordId: string) {
  const form = new FormData();
  form.append("hand_detected", handDetected.value ? "true" : "false");
  form.append("self_gesture_description", gesture.value);
  form.append("self_intent_description", intent.value);
  form.append("target_bbox", JSON.stringify(targetBbox.value));
  form.append("video_metadata", JSON.stringify(metadata));
  form.append("client_record_id", clientRecordId);
  if (recordedBlob.value) form.append("video_file", recordedBlob.value, "gesture.webm");
  return fetch(endpoint, {
    method: "POST",
    headers: collectTokenHeader(route.params.sessionId),
    body: form,
  });
}

async function savePendingLocalRecord(localRecord: any, options: { quiet?: boolean } = {}) {
  try {
    await saveLocalRecord(localRecord);
    if (!options.quiet) ElMessage.warning(t("serverUploadSavedLocal"));
    return true;
  } catch (error) {
    console.warn(error);
    ElMessage.warning(t("localCacheFailed"));
    return false;
  }
}

async function skipCurrentItem() {
  if (!item.value || isSkipping.value || isSubmitting.value) return;
  isSkipping.value = true;
  const skippedItemId = String(item.value.item_id || "");
  resetRecordingState({ clearDescriptions: true });
  try {
    const response = await fetch(`/api/collect/sessions/${route.params.sessionId}/items/${skippedItemId}/skip`, {
      method: "POST",
      headers: collectTokenHeader(route.params.sessionId),
    });
    const payload = await readJsonPayload(response);
    if (!response.ok) {
      ElMessage.error(String(payload.detail || t("skipFailed")));
      return;
    }
    if (payload.next === "questionnaire") {
      await router.push(`/collect/questionnaire/${payload.user_id}?session=${route.params.sessionId}`);
      return;
    }
    if (payload.next_task?.type === "cross_evaluation") {
      nextTask.value = payload.next_task as Record<string, unknown>;
      item.value = null;
      progress.value = payload.progress as Record<string, number>;
      await loadCrossEvaluation(String(payload.next_task.task_id || ""));
      return;
    }
    if (payload.next === "review") {
      await router.push(`/collect/review/${route.params.sessionId}`);
      return;
    }
    await load();
  } catch (error) {
    console.error(error);
    ElMessage.error(error instanceof Error && error.message ? error.message : t("skipFailed"));
  } finally {
    isSkipping.value = false;
  }
}

async function stopCollection() {
  if (isStopping.value || isSubmitting.value) return;
  try {
    await ElMessageBox.confirm(
      t("stopCollectionConfirmMessage"),
      t("stopCollectionConfirmTitle"),
      {
        confirmButtonText: t("stopCollectionConfirmAction"),
        cancelButtonText: t("cancel"),
        type: "warning",
        confirmButtonClass: "el-button--danger",
      },
    );
  } catch {
    return;
  }
  isStopping.value = true;
  resetRecordingState({ clearDescriptions: true });
  try {
    const response = await fetch(`/api/collect/sessions/${route.params.sessionId}/stop`, {
      method: "POST",
      headers: collectTokenHeader(route.params.sessionId),
    });
    const payload = await readJsonPayload(response);
    if (!response.ok) {
      ElMessage.error(String(payload.detail || t("stopCollectionFailed")));
      return;
    }
    ElMessage.success(t("stopCollectionDone"));
    if (payload.next === "questionnaire") {
      await router.push(`/collect/questionnaire/${payload.user_id}?session=${route.params.sessionId}`);
      return;
    }
    if (payload.next_task?.type === "cross_evaluation") {
      nextTask.value = payload.next_task as Record<string, unknown>;
      item.value = null;
      progress.value = payload.progress as Record<string, number>;
      await loadCrossEvaluation(String(payload.next_task.task_id || ""));
      return;
    }
    await router.push(`/collect/review/${route.params.sessionId}`);
  } catch (error) {
    console.error(error);
    ElMessage.error(error instanceof Error && error.message ? error.message : t("stopCollectionFailed"));
  } finally {
    isStopping.value = false;
  }
}

async function submitCrossEvaluation() {
  if (!crossEvaluation.value || isCrossSubmitting.value || isCrossSkipping.value) return;
  if (!crossGesture.value.trim() || !crossIntent.value.trim()) {
    ElMessage.warning(t("crossEvaluationRequired"));
    return;
  }
  isCrossSubmitting.value = true;
  try {
    const response = await fetch(`/api/collect/sessions/${route.params.sessionId}/cross-evaluations/${crossEvaluation.value.task_id}/submit`, {
      method: "POST",
      headers: {
        ...collectTokenHeader(route.params.sessionId),
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        gesture_description: crossGesture.value,
        intent_guess: crossIntent.value,
        client_metadata: {
          viewport_width: window.innerWidth,
          viewport_height: window.innerHeight,
          language: document.documentElement.lang || "",
        },
      }),
    });
    const payload = await readJsonPayload(response);
    if (!response.ok) {
      ElMessage.error(String(payload.detail || t("crossEvaluationSubmitFailed")));
      return;
    }
    await saveCrossEvaluationLocal(false);
    await routeAfterCrossEvaluation(payload);
  } catch (error) {
    console.error(error);
    ElMessage.error(error instanceof Error && error.message ? error.message : t("crossEvaluationSubmitFailed"));
  } finally {
    isCrossSubmitting.value = false;
  }
}

async function skipCrossEvaluation() {
  if (!crossEvaluation.value || isCrossSubmitting.value || isCrossSkipping.value) return;
  isCrossSkipping.value = true;
  try {
    const response = await fetch(`/api/collect/sessions/${route.params.sessionId}/cross-evaluations/${crossEvaluation.value.task_id}/skip`, {
      method: "POST",
      headers: collectTokenHeader(route.params.sessionId),
    });
    const payload = await readJsonPayload(response);
    if (!response.ok) {
      ElMessage.error(String(payload.detail || t("crossEvaluationSkipFailed")));
      return;
    }
    await saveCrossEvaluationLocal(true);
    await routeAfterCrossEvaluation(payload);
  } catch (error) {
    console.error(error);
    ElMessage.error(error instanceof Error && error.message ? error.message : t("crossEvaluationSkipFailed"));
  } finally {
    isCrossSkipping.value = false;
  }
}

async function saveCrossEvaluationLocal(skipped: boolean) {
  if (!crossEvaluation.value) return;
  try {
    await saveLocalCrossEvaluation({
      session_id: String(route.params.sessionId),
      task_id: String(crossEvaluation.value.task_id || ""),
      source_record_id: String(crossEvaluation.value.source_record_id || ""),
      source_screenshot_id: String(crossEvaluation.value.source_screenshot_id || ""),
      task_order: Number(crossEvaluation.value.task_order || 0),
      status: skipped ? "skipped" : "completed",
      gesture_description: skipped ? "" : crossGesture.value,
      intent_guess: skipped ? "" : crossIntent.value,
      skipped,
      client_metadata: {
        viewport_width: window.innerWidth,
        viewport_height: window.innerHeight,
      },
    });
  } catch (error) {
    console.warn(error);
  }
}

async function routeAfterCrossEvaluation(payload: Record<string, any>) {
  if (payload.next === "questionnaire") {
    await router.push(`/collect/questionnaire/${payload.user_id}?session=${route.params.sessionId}`);
    return;
  }
  if (payload.next === "review") {
    await router.push(`/collect/review/${route.params.sessionId}`);
    return;
  }
  await load();
}

async function buildHandCropVideo(): Promise<Blob | null> {
  if (!recordedBlob.value) return null;
  const bbox = handCropBbox();
  const captureStream = (HTMLCanvasElement.prototype as HTMLCanvasElement & {
    captureStream?: (frameRate?: number) => MediaStream;
  }).captureStream;
  if (!bbox || !captureStream || typeof MediaRecorder === "undefined") {
    return recordedBlob.value;
  }

  const video = document.createElement("video");
  video.src = URL.createObjectURL(recordedBlob.value);
  video.muted = true;
  video.playsInline = true;
  video.preload = "auto";
  try {
    if (video.readyState < 1) {
      await new Promise<void>((resolve) => {
        const timeout = window.setTimeout(() => resolve(), 800);
        video.onloadedmetadata = () => {
          window.clearTimeout(timeout);
          resolve();
        };
        video.onerror = () => {
          window.clearTimeout(timeout);
          resolve();
        };
      });
    }
    const sourceWidth = video.videoWidth || recordingVideoWidth || 640;
    const sourceHeight = video.videoHeight || recordingVideoHeight || 480;
    const sourceX = Math.max(0, Math.floor(bbox.x * sourceWidth));
    const sourceY = Math.max(0, Math.floor(bbox.y * sourceHeight));
    const cropWidth = Math.max(96, Math.min(sourceWidth - sourceX, Math.ceil(bbox.width * sourceWidth)));
    const cropHeight = Math.max(96, Math.min(sourceHeight - sourceY, Math.ceil(bbox.height * sourceHeight)));
    const canvas = document.createElement("canvas");
    canvas.width = cropWidth;
    canvas.height = cropHeight;
    const ctx = canvas.getContext("2d");
    if (!ctx) return recordedBlob.value;
    const outputStream = captureStream.call(canvas, 30);
    const recorder = new MediaRecorder(outputStream, MediaRecorder.isTypeSupported("video/webm") ? { mimeType: "video/webm" } : undefined);
    const chunks: BlobPart[] = [];
    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) chunks.push(event.data);
    };
    const stopped = new Promise<void>((resolve) => {
      recorder.onstop = () => resolve();
    });
    const draw = () => {
      if (video.paused || video.ended) return;
      ctx.clearRect(0, 0, cropWidth, cropHeight);
      ctx.drawImage(video, sourceX, sourceY, cropWidth, cropHeight, 0, 0, cropWidth, cropHeight);
      window.requestAnimationFrame(draw);
    };
    recorder.start();
    await video.play();
    draw();
    if (Number.isFinite(video.duration) && video.duration > 0) {
      await new Promise<void>((resolve) => {
        const timeout = window.setTimeout(() => resolve(), Math.min(6000, Math.ceil(video.duration * 1000) + 500));
        video.onended = () => {
          window.clearTimeout(timeout);
          resolve();
        };
      });
    }
    if (recorder.state === "recording") recorder.stop();
    await stopped;
    outputStream.getTracks().forEach((track) => track.stop());
    if (chunks.length) return new Blob(chunks, { type: "video/webm" });
  } catch (error) {
    console.warn(error);
  } finally {
    URL.revokeObjectURL(video.src);
  }
  return recordedBlob.value;
}

function handCropBbox(): NormalizedBbox | null {
  const points: Array<{ x: number; y: number }> = [];
  for (const frame of capturedLandmarkFrames) {
    const hands = Array.isArray(frame.hands) ? frame.hands : [];
    for (const hand of hands) {
      if (!Array.isArray(hand)) continue;
      for (const point of hand) {
        const x = Number((point as { x?: number }).x);
        const y = Number((point as { y?: number }).y);
        if (Number.isFinite(x) && Number.isFinite(y)) points.push({ x, y });
      }
    }
  }
  if (!points.length) return null;
  const xs = points.map((point) => point.x);
  const ys = points.map((point) => point.y);
  const margin = 0.18;
  const minX = Math.max(0, Math.min(...xs) - margin);
  const maxX = Math.min(1, Math.max(...xs) + margin);
  const minY = Math.max(0, Math.min(...ys) - margin);
  const maxY = Math.min(1, Math.max(...ys) + margin);
  if (recordingMirrored) {
    return {
      x: Math.max(0, 1 - maxX),
      y: minY,
      width: Math.min(1, maxX - minX),
      height: Math.min(1, maxY - minY),
    };
  }
  return {
    x: minX,
    y: minY,
    width: Math.min(1, maxX - minX),
    height: Math.min(1, maxY - minY),
  };
}

async function readJsonPayload(response: Response): Promise<Record<string, any>> {
  const text = await response.text();
  if (!text) return {};
  try {
    return JSON.parse(text) as Record<string, any>;
  } catch {
    return { detail: text };
  }
}

async function saveUploadedLocalRecord(localRecord: any, recordId: string) {
  try {
    await saveLocalRecord({
      ...localRecord,
      record_id: recordId,
      uploaded: true,
    });
  } catch (error) {
    console.warn(error);
  }
}

function confirmVideoStep() {
  if (!recordedBlob.value) return;
  if (!handDetected.value) {
    ElMessage.warning(t("handMissingAfterRecord"));
    return;
  }
  entryStep.value = "describe";
}

function resetRecordingState(options: { clearDescriptions?: boolean } = {}) {
  advanceRecordingGeneration();
  window.clearTimeout(stopTimer);
  window.clearTimeout(persistedStartTimer);
  window.clearTimeout(persistedStopTimer);
  window.clearTimeout(uiRecordedTimer);
  window.clearInterval(countdownTimer);
  const recorder = mediaRecorder;
  mediaRecorder = null;
  if (recorder?.state === "recording") {
    recorder.stop();
  }
  resetRecordedVideo();
  recordedBlob.value = null;
  handDetected.value = false;
  isRecording.value = false;
  isSubmitting.value = false;
  recordingPhase.value = "idle";
  entryStep.value = "record";
  countdownValue.value = 0;
  recordingStatus.value = cameraError.value ? t("cameraUnavailable") : cameraReady.value ? t("cameraReady") : t("cameraPreparing");
  recordingDurationMs = 0;
  recordingVideoWidth = 0;
  recordingVideoHeight = 0;
  recordingMirrored = false;
  recordingStartedAt = 0;
  capturedLandmarkFrames = [];
  stopMirroredRecordingStream();
  clearOverlay();
  if (options.clearDescriptions) {
    gesture.value = "";
    intent.value = "";
  }
}

function resetManualRecordingPrompt() {
  if (!item.value || cameraError.value || recordedBlob.value || isRecording.value) return;
  recordingPhase.value = "idle";
  countdownValue.value = 0;
  recordingStatus.value = t("recordingWarmup");
}

function advanceRecordingGeneration() {
  recordingGeneration += 1;
  return recordingGeneration;
}

function resetRecordedVideo() {
  if (recordedVideoUrl.value) {
    URL.revokeObjectURL(recordedVideoUrl.value);
    recordedVideoUrl.value = "";
  }
}

function cleanup() {
  window.clearTimeout(stopTimer);
  window.clearTimeout(persistedStartTimer);
  window.clearTimeout(persistedStopTimer);
  window.clearTimeout(uiRecordedTimer);
  window.clearInterval(countdownTimer);
  resetRecordedVideo();
  if (animationFrame) window.cancelAnimationFrame(animationFrame);
  animationFrame = 0;
  advanceRecordingGeneration();
  const recorder = mediaRecorder;
  mediaRecorder = null;
  if (recorder?.state === "recording") recorder.stop();
  stopMirroredRecordingStream();
  stream?.getTracks().forEach((track) => track.stop());
  stream = null;
}

onMounted(async () => {
  await load();
  if (isCrossEvaluationMode.value) return;
  await Promise.all([initMediaPipe(), prepareCamera()]);
});

onUnmounted(() => {
  cleanup();
});
</script>

<template>
  <div v-if="session && isCrossEvaluationMode" class="atlas-grid" style="gap: 18px;">
    <el-card shadow="never" style="border-radius: 8px;">
      <template #header>
        <div class="session-receipt-bar">
          <div>
            <span>{{ t("crossEvaluationTitle") }}</span>
            <div class="session-progress-line">
              <strong>{{ t("crossEvaluationProgress").replace("{index}", String(crossEvaluation?.task_order || 1)) }}</strong>
              <span>{{ t("localBackupReady") }}</span>
            </div>
          </div>
        </div>
      </template>
      <div class="cross-evaluation-layout">
        <div class="cross-evaluation-media">
          <div class="atlas-kicker">{{ t("crossEvaluationScreenshot") }}</div>
          <div class="atlas-media-preview cross-evaluation-screenshot">
            <img :src="`/api/collect/media/screenshots/${crossEvaluation?.source_screenshot_id}`" :alt="t('crossEvaluationScreenshotAlt')" />
          </div>
        </div>
        <div class="cross-evaluation-media">
          <div class="atlas-kicker">{{ t("crossEvaluationVideo") }}</div>
          <div class="atlas-media-preview cross-evaluation-video">
            <video
              :src="`/api/collect/media/records/${crossEvaluation?.source_record_id}?session_id=${route.params.sessionId}`"
              controls
              playsinline
            />
          </div>
        </div>
        <div class="cross-evaluation-form">
          <div>
            <div class="atlas-kicker">{{ t("crossEvaluationPrompt") }}</div>
            <p class="atlas-subtle">{{ t("crossEvaluationNote") }}</p>
          </div>
          <el-input v-model="crossGesture" :placeholder="t('crossEvaluationGesturePlaceholder')" />
          <el-input v-model="crossIntent" :placeholder="t('crossEvaluationIntentPlaceholder')" />
          <div class="record-actions">
            <el-button :loading="isCrossSkipping" :disabled="isCrossSubmitting" @click="skipCrossEvaluation">
              {{ isCrossSkipping ? t("skippingCrossEvaluation") : t("skipCrossEvaluation") }}
            </el-button>
            <el-button type="primary" :loading="isCrossSubmitting" :disabled="isCrossSkipping" @click="submitCrossEvaluation">
              {{ isCrossSubmitting ? t("submittingCrossEvaluation") : t("submitCrossEvaluation") }}
            </el-button>
          </div>
        </div>
      </div>
    </el-card>
  </div>
  <div v-if="session && item" class="atlas-grid" style="gap: 18px;">
    <el-card shadow="never" style="border-radius: 8px;">
      <template #header>
        <div class="session-receipt-bar">
          <div>
            <span>{{ t("collecting") }}</span>
            <div class="session-progress-line">
              <strong>{{ progressLabel }}</strong>
              <span v-if="skippedCount">{{ t("progressSkipped") }} {{ skippedCount }}</span>
              <span>{{ t("localBackupReady") }}</span>
            </div>
          </div>
          <div class="session-steps">
            <span v-for="step in stepItems" :key="step" :class="{ 'session-step--active': step.includes(entryStep === 'record' ? t('recordStep') : t('describeStep')) }">
              {{ step }}
            </span>
          </div>
        </div>
      </template>
      <div class="record-stage-layout">
        <div class="record-stage-target">
          <div class="record-stage-target__head">
            <div class="atlas-kicker">{{ t("targetScreenshot") }}</div>
            <div v-if="entryStep === 'describe'" class="region-toolbar">
              <el-button size="small" :disabled="!regionControlsEnabled || allGridSelected" @click="selectAllGridCells">
                {{ t("selectAllRegions") }}
              </el-button>
              <el-button size="small" :disabled="!selectedGridCells.length" @click="clearTargetRegion">
                {{ t("clearRegions") }}
              </el-button>
            </div>
          </div>
          <div class="atlas-media-preview collect-target" :class="{ 'collect-target--locked': !regionControlsEnabled }">
            <div
              class="collect-target-frame"
              :class="{ 'collect-target-frame--ready': regionControlsEnabled }"
            >
              <img :src="screenshotSrc(item)" alt="target screenshot" />
              <template v-if="entryStep === 'describe'">
              <div class="collect-grid-column-controls" aria-hidden="true">
                <button
                  v-for="columnIndex in GRID_SIZE"
                  :key="`column-${columnIndex}`"
                  type="button"
                  class="collect-grid-column-button"
                  :disabled="!regionControlsEnabled"
                  @click="toggleGridColumn(columnIndex - 1)"
                >
                  {{ t("selectColumn").replace("{index}", String(columnIndex)) }}
                </button>
              </div>
              <div class="collect-grid-row-controls" aria-hidden="true">
                <button
                  v-for="rowIndex in GRID_SIZE"
                  :key="`row-${rowIndex}`"
                  type="button"
                  class="collect-grid-row-button"
                  :disabled="!regionControlsEnabled"
                  @click="toggleGridRow(rowIndex - 1)"
                >
                  {{ t("selectRow").replace("{index}", String(rowIndex)) }}
                </button>
              </div>
              <div class="collect-grid-layer" :aria-label="t('targetRegionGrid')">
                <button
                  v-for="index in GRID_SIZE * GRID_SIZE"
                  :key="index"
                  type="button"
                  class="collect-grid-cell"
                  :class="{ 'collect-grid-cell--selected': selectedGridCells.includes(index - 1) }"
                  :disabled="!regionControlsEnabled"
                  :aria-pressed="selectedGridCells.includes(index - 1)"
                  @click="toggleGridCell(index - 1)"
                >
                  <span>{{ index }}</span>
                </button>
                <div v-if="targetBbox" class="collect-bbox" :style="bboxStyle(targetBbox)" />
              </div>
              </template>
            </div>
          </div>
          <p v-if="entryStep === 'describe'" class="atlas-subtle collect-target-hint">{{ t("drawBboxHint") }}</p>
        </div>
        <div class="record-stage-capture">
          <div class="collect-camera">
            <video
              ref="videoRef"
              class="live-video"
              :class="{ 'live-video--hidden': recordedVideoUrl && !isRecording }"
              playsinline
              autoplay
              muted
            />
            <video
              v-if="recordedVideoUrl && !isRecording"
              class="recorded-inline-video"
              :src="recordedVideoUrl"
              controls
              playsinline
            />
            <canvas
              ref="overlayRef"
              :class="{ 'collect-overlay--hidden': recordedVideoUrl && !isRecording }"
            />
          </div>
          <div
            v-if="recordingCueVisible"
            class="recording-cue"
            :class="`recording-cue--${recordingPhase}`"
          >
            <div class="recording-cue__label">{{ recordingStatus }}</div>
            <div v-if="recordingPhase === 'countdown'" class="recording-cue__count">{{ countdownValue }}</div>
            <div v-else-if="recordingPhase === 'recording'" class="recording-cue__count recording-cue__count--recording">REC</div>
            <div class="recording-cue__hint">{{ t("autoRecordingHint") }}</div>
          </div>
          <el-alert v-if="cameraError" type="error" :closable="false" :title="cameraError" />
          <div class="collect-status-row">
            <el-tag :type="handDetected ? 'success' : 'info'">{{ handDetected ? t("handDetected") : t("waitingHandDetection") }}</el-tag>
            <span class="atlas-subtle">{{ mediapipeStatus }}</span>
          </div>
          <p class="atlas-subtle record-status-copy">{{ recordingStatus }}</p>
          <div class="record-actions">
            <el-button :disabled="recordingPhase === 'countdown' || isRecording || isSkipping || !!cameraError" @click="startRecordingFlow">
              {{ recordedBlob ? t("recordAgainThreeSeconds") : t("recordThreeSeconds") }}
            </el-button>
            <el-button
              type="primary"
              :disabled="!recordedBlob || !handDetected || isRecording || isSkipping"
              @click="confirmVideoStep"
            >
              {{ t("confirmVideo") }}
            </el-button>
            <el-button
              :loading="isSkipping"
              :disabled="isSubmitting"
              @click="skipCurrentItem"
            >
              {{ isSkipping ? t("skippingScreenshot") : t("skipCurrentScreenshot") }}
            </el-button>
            <el-button
              type="danger"
              :loading="isStopping"
              :disabled="isSubmitting || isSkipping"
              @click="stopCollection"
            >
              {{ isStopping ? t("stoppingCollection") : t("stopCollection") }}
            </el-button>
          </div>
          <div v-if="entryStep === 'describe'" class="describe-panel">
            <div>
              <div class="atlas-kicker">{{ t("describeGestureIntent") }}</div>
              <p class="atlas-subtle describe-panel__note">{{ t("describeStepNote") }}</p>
            </div>
            <el-input v-model="gesture" :disabled="!regionControlsEnabled" :placeholder="t('gesturePlaceholder')" />
            <el-input v-model="intent" :disabled="!regionControlsEnabled" :placeholder="t('intentPlaceholder')" />
            <el-button
              type="primary"
              :loading="isSubmitting"
              :disabled="!canSubmitRecord"
              @click="submit"
            >
              {{ isSubmitting ? t("submittingRecord") : t("submitRecord") }}
            </el-button>
          </div>
        </div>
      </div>
    </el-card>
  </div>
</template>

<style scoped>
.record-stage-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(320px, 360px);
  gap: 16px;
  align-items: stretch;
}

.cross-evaluation-layout {
  display: grid;
  grid-template-columns: minmax(260px, 0.9fr) minmax(300px, 1fr) minmax(300px, 0.9fr);
  gap: 14px;
  align-items: start;
}

.cross-evaluation-media,
.cross-evaluation-form {
  display: grid;
  gap: 10px;
}

.cross-evaluation-screenshot,
.cross-evaluation-video {
  aspect-ratio: 16 / 10;
}

.cross-evaluation-video video,
.cross-evaluation-screenshot img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.cross-evaluation-form {
  align-content: start;
}

.session-receipt-bar {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  align-items: flex-start;
  flex-wrap: wrap;
}

.session-progress-line,
.session-steps {
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
}

.session-progress-line {
  margin-top: 6px;
  color: var(--atlas-muted);
  font-size: 12px;
}

.session-progress-line strong {
  color: var(--atlas-ink);
  font-weight: 700;
}

.session-steps span {
  padding: 6px 10px;
  border: 1px solid var(--atlas-line);
  border-radius: 8px;
  color: var(--atlas-muted);
  background: #fffdf8;
  font-size: 12px;
}

.session-step--active {
  color: #fff !important;
  border-color: var(--atlas-accent) !important;
  background: var(--atlas-accent) !important;
}

.record-stage-target {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr) auto;
  min-height: 0;
  min-width: 0;
}

.record-stage-capture {
  display: grid;
  gap: 10px;
  min-width: 0;
  align-content: start;
}

.record-stage-target__head {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  align-items: center;
  flex-wrap: wrap;
}

.collect-target {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  max-width: none;
  min-height: 0;
  margin-top: 8px;
  user-select: none;
  touch-action: manipulation;
}

.collect-target-frame {
  position: relative;
  display: inline-block;
  max-width: 100%;
  max-height: calc(100vh - 190px);
  padding: 28px 0 0 34px;
}

.collect-target-frame--ready {
  cursor: pointer;
}

.collect-target img {
  display: block;
  width: auto;
  max-width: 100%;
  max-height: calc(100vh - 190px);
  height: auto;
  object-fit: contain;
  background: #fffdf8;
}

.collect-grid-layer {
  position: absolute;
  left: 34px;
  right: 0;
  top: 28px;
  bottom: 0;
  z-index: 2;
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  grid-template-rows: repeat(4, 1fr);
}

.collect-grid-cell {
  position: relative;
  z-index: 2;
  display: grid;
  place-items: center;
  min-height: 54px;
  border: 1px solid rgba(255, 255, 255, 0.78);
  background: rgba(6, 12, 18, 0.1);
  color: rgba(255, 255, 255, 0.88);
  font: inherit;
  font-weight: 800;
  cursor: pointer;
  transition: background-color 0.16s ease, box-shadow 0.16s ease, color 0.16s ease;
}

.collect-grid-column-controls,
.collect-grid-row-controls {
  position: absolute;
  z-index: 3;
  display: grid;
  gap: 4px;
}

.collect-grid-column-controls {
  left: 34px;
  right: 0;
  top: 0;
  height: 24px;
  grid-template-columns: repeat(4, 1fr);
}

.collect-grid-row-controls {
  left: 0;
  top: 28px;
  bottom: 0;
  width: 30px;
  grid-template-rows: repeat(4, 1fr);
}

.collect-grid-column-button,
.collect-grid-row-button {
  min-width: 0;
  min-height: 0;
  padding: 0;
  border: 1px solid rgba(0, 127, 111, 0.38);
  border-radius: 6px;
  background: rgba(0, 127, 111, 0.12);
  color: #005c51;
  font-size: 0;
  cursor: pointer;
}

.collect-grid-column-button::after,
.collect-grid-row-button::after {
  font-size: 12px;
  font-weight: 800;
}

.collect-grid-column-button::after {
  content: "|";
}

.collect-grid-row-button::after {
  content: "—";
}

.collect-grid-column-button:disabled,
.collect-grid-row-button:disabled {
  opacity: 0.38;
  cursor: not-allowed;
}

.collect-grid-cell:disabled {
  cursor: not-allowed;
  color: transparent;
  background: rgba(6, 12, 18, 0.04);
}

.collect-grid-cell span {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 8px;
  background: rgba(6, 12, 18, 0.46);
}

.collect-grid-cell:not(:disabled):hover,
.collect-grid-cell--selected {
  background: rgba(0, 127, 111, 0.34);
  box-shadow: inset 0 0 0 2px rgba(0, 127, 111, 0.96);
  color: #fff;
}

.collect-bbox {
  position: absolute;
  border: 2px solid #d94f3d;
  background: rgba(217, 79, 61, 0.12);
  box-shadow: 0 0 0 1px rgba(255, 255, 255, 0.88);
  pointer-events: none;
}

.region-toolbar {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.collect-camera {
  position: relative;
  aspect-ratio: 4 / 3;
  overflow: hidden;
  border: 1px solid var(--atlas-line);
  border-radius: 8px;
  background: #111;
}

.recording-cue {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  grid-template-areas:
    "label count"
    "hint count";
  gap: 4px 14px;
  align-items: center;
  min-height: 58px;
  padding: 10px 12px;
  color: #fff;
  border: 1px solid rgba(255, 255, 255, 0.14);
  border-radius: 8px;
  background: #18222a;
  box-shadow: 0 12px 26px rgba(6, 12, 18, 0.12);
}

.recording-cue__label {
  grid-area: label;
  min-width: 0;
  font-size: 15px;
  font-weight: 800;
  line-height: 1.3;
}

.recording-cue__count {
  grid-area: count;
  min-width: 46px;
  min-height: 46px;
  display: grid;
  place-items: center;
  border: 2px solid rgba(255, 255, 255, 0.92);
  border-radius: 8px;
  background: rgba(217, 79, 61, 0.92);
  box-shadow: 0 10px 24px rgba(0, 0, 0, 0.24);
  font-size: 24px;
  font-weight: 900;
  line-height: 1;
}

.recording-cue__count--recording {
  min-width: 70px;
  font-size: 19px;
  letter-spacing: 0;
  animation: recordPulse 0.9s ease-in-out infinite alternate;
}

.recording-cue__hint {
  grid-area: hint;
  min-width: 0;
  color: rgba(255, 255, 255, 0.88);
  font-size: 12px;
  line-height: 1.45;
}

.recording-cue--countdown {
  background: #18222a;
}

.recording-cue--recording {
  background: #7d2f2a;
}

.describe-panel {
  display: grid;
  gap: 8px;
  padding: 12px;
  border: 1px solid var(--atlas-line);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.72);
}

.describe-panel__note {
  margin: 6px 0 0;
}

.record-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.record-status-copy,
.collect-target-hint {
  margin: 0;
}

.collect-target-hint {
  margin-top: 8px;
}

.collect-camera .live-video,
.collect-camera .recorded-inline-video,
.collect-camera canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}

.collect-camera .live-video {
  object-fit: cover;
  transform: scaleX(-1);
}

.live-video--hidden {
  opacity: 0;
  pointer-events: none;
}

.collect-camera .recorded-inline-video {
  z-index: 2;
  background: #111;
  object-fit: contain;
  transform: none;
}

.collect-camera canvas {
  z-index: 1;
  pointer-events: none;
  transform: scaleX(-1);
}

.collect-overlay--hidden {
  opacity: 0;
}

.collect-status-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

@keyframes recordPulse {
  from {
    transform: scale(1);
    box-shadow: 0 18px 44px rgba(0, 0, 0, 0.36);
  }
  to {
    transform: scale(1.05);
    box-shadow: 0 22px 58px rgba(217, 79, 61, 0.48);
  }
}

@media (max-width: 860px) {
  .record-stage-layout {
    grid-template-columns: 1fr;
  }

  .recording-cue__label {
    font-size: 20px;
  }

  .recording-cue__count {
    min-width: 92px;
    min-height: 92px;
    font-size: 46px;
  }
}
</style>
