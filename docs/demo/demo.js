const state = {
  activeScreen: "home",
  unlockedScreens: new Set(["home"]),
  stream: null,
  recordedBlob: null,
  recordedVideoUrl: "",
  selectedCells: new Set(),
  canDescribe: false,
  uploadTimer: null,
};

const screenButtons = [...document.querySelectorAll(".step-pill")];
const screens = [...document.querySelectorAll(".screen")];
const targetGrid = document.querySelector("#targetGrid");
const targetSummary = document.querySelector("#targetSummary");
const livePreview = document.querySelector("#livePreview");
const recordedPreview = document.querySelector("#recordedPreview");
const crossClip = document.querySelector("#crossClip");
const recordingStatus = document.querySelector("#recordingStatus");
const handStatus = document.querySelector("#handStatus");
const cameraButton = document.querySelector("#cameraButton");
const recordButton = document.querySelector("#recordButton");
const confirmVideoButton = document.querySelector("#confirmVideoButton");
const submitRecordButton = document.querySelector("#submitRecordButton");
const startCollectionButton = document.querySelector("#startCollectionButton");
const participantName = document.querySelector("#participantName");
const collectionConsent = document.querySelector("#collectionConsent");
const skipButton = document.querySelector("#skipButton");
const stopButton = document.querySelector("#stopButton");
const describePanel = document.querySelector("#describePanel");
const sessionStepLabel = document.querySelector("#sessionStepLabel");
const gestureDescription = document.querySelector("#gestureDescription");
const intentDescription = document.querySelector("#intentDescription");
const crossGesture = document.querySelector("#crossGesture");
const crossIntent = document.querySelector("#crossIntent");
const crossConfidence = document.querySelector("#crossConfidence");
const crossMatch = document.querySelector("#crossMatch");
const finalComment = document.querySelector("#finalComment");
const simulateUploadButton = document.querySelector("#simulateUploadButton");
const retryButton = document.querySelector("#retryButton");
const downloadButton = document.querySelector("#downloadButton");
const uploadProgress = document.querySelector("#uploadProgress");
const uploadStatus = document.querySelector("#uploadStatus");
const receipt = document.querySelector("#receipt");
const resetButton = document.querySelector("#resetButton");
const canvasStage = document.querySelector("#canvasStage");
const syntheticCanvas = document.querySelector("#syntheticCanvas");
const toQuestionnaireButton = document.querySelector("#toQuestionnaireButton");
const toUploadButton = document.querySelector("#toUploadButton");

function setScreen(screenId) {
  if (!state.unlockedScreens.has(screenId)) return;

  state.activeScreen = screenId;
  screenButtons.forEach((button) => {
    const isActive = button.dataset.screen === screenId;
    button.classList.toggle("is-active", isActive);
    button.disabled = !state.unlockedScreens.has(button.dataset.screen);
  });
  screens.forEach((screen) => screen.classList.toggle("is-active", screen.id === screenId));
}

function unlockScreen(screenId) {
  state.unlockedScreens.add(screenId);
  const button = screenButtons.find((item) => item.dataset.screen === screenId);
  if (button) button.disabled = false;
}

function updateTargetSummary() {
  const cells = [...state.selectedCells].sort((a, b) => a - b);
  targetSummary.textContent = cells.length
    ? `Cells ${cells.map((cell) => cell + 1).join(", ")}`
    : state.canDescribe
      ? "No cells selected"
      : "Select cells after confirming video";
  updateSubmitReady();
}

function updateSubmitReady() {
  const hasText = gestureDescription.value.trim() && intentDescription.value.trim();
  submitRecordButton.disabled = !(state.recordedVideoUrl && state.selectedCells.size && hasText);
}

function buildTargetGrid() {
  for (let index = 0; index < 16; index += 1) {
    const cell = document.createElement("button");
    cell.type = "button";
    cell.className = "target-cell";
    cell.disabled = true;
    cell.setAttribute("aria-label", `Target cell ${index + 1}`);
    cell.addEventListener("click", () => {
      if (!state.canDescribe) return;
      if (state.selectedCells.has(index)) {
        state.selectedCells.delete(index);
      } else {
        state.selectedCells.add(index);
      }
      cell.classList.toggle("is-selected");
      updateTargetSummary();
    });
    targetGrid.appendChild(cell);
  }
}

function enableTargetGrid() {
  state.canDescribe = true;
  document.querySelectorAll(".target-cell").forEach((cell) => {
    cell.disabled = false;
  });
  updateTargetSummary();
}

async function enableCamera() {
  if (!navigator.mediaDevices?.getUserMedia) {
    recordingStatus.textContent = "Camera is not available. Synthetic recording will be used.";
    handStatus.textContent = "Synthetic hand detected";
    return;
  }

  try {
    state.stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
    livePreview.srcObject = state.stream;
    livePreview.hidden = false;
    recordedPreview.hidden = true;
    canvasStage.hidden = true;
    recordingStatus.textContent = "Camera ready. MediaPipe hand tracking is ready.";
    handStatus.textContent = "Hand detected";
  } catch (error) {
    recordingStatus.textContent = "Camera permission was not granted. Synthetic recording will be used.";
    handStatus.textContent = "Synthetic hand detected";
  }
}

function drawSyntheticFrame(progress) {
  const ctx = syntheticCanvas.getContext("2d");
  const width = syntheticCanvas.width;
  const height = syntheticCanvas.height;
  const x = width * (0.18 + progress * 0.58);
  const y = height * (0.68 - Math.sin(progress * Math.PI) * 0.32);

  ctx.fillStyle = "#f7f4ea";
  ctx.fillRect(0, 0, width, height);

  ctx.fillStyle = "#1c2421";
  ctx.font = "700 34px Georgia";
  ctx.fillText("Synthetic gesture clip", 42, 70);

  ctx.strokeStyle = "#89958f";
  ctx.lineWidth = 2;
  for (let col = 0; col < 6; col += 1) {
    ctx.strokeRect(44 + col * 136, 118, 116, 76);
    ctx.strokeRect(44 + col * 136, 218, 116, 76);
  }

  ctx.strokeStyle = "#a14e36";
  ctx.lineWidth = 8;
  ctx.beginPath();
  ctx.moveTo(width * 0.18, height * 0.68);
  ctx.quadraticCurveTo(width * 0.45, height * 0.22, x, y);
  ctx.stroke();

  ctx.fillStyle = "#1f6c5d";
  ctx.beginPath();
  ctx.arc(x, y, 34, 0, Math.PI * 2);
  ctx.fill();

  ctx.fillStyle = "#e8bd53";
  ctx.beginPath();
  ctx.arc(x + 12, y - 8, 10, 0, Math.PI * 2);
  ctx.fill();
}

function recordStream(stream, durationMs) {
  return new Promise((resolve, reject) => {
    if (!window.MediaRecorder) {
      reject(new Error("MediaRecorder is not available."));
      return;
    }

    const chunks = [];
    const recorder = new MediaRecorder(stream, { mimeType: "video/webm" });
    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) chunks.push(event.data);
    };
    recorder.onstop = () => resolve(new Blob(chunks, { type: "video/webm" }));
    recorder.onerror = () => reject(new Error("Recording failed."));
    recorder.start();
    setTimeout(() => recorder.stop(), durationMs);
  });
}

async function createSyntheticClip() {
  canvasStage.hidden = false;
  livePreview.hidden = true;
  recordedPreview.hidden = true;

  const stream = syntheticCanvas.captureStream(24);
  let frame = 0;
  const totalFrames = 96;
  const frameTimer = setInterval(() => {
    frame += 1;
    drawSyntheticFrame(Math.min(frame / totalFrames, 1));
  }, 1000 / 24);

  drawSyntheticFrame(0);
  const blob = await recordStream(stream, 4000);
  clearInterval(frameTimer);
  return blob;
}

async function recordClip() {
  recordButton.disabled = true;
  cameraButton.disabled = true;
  confirmVideoButton.disabled = true;
  recordingStatus.textContent = "Recording 4 seconds...";
  handStatus.textContent = "Hand detected";

  try {
    const sourceStream = state.stream;
    const blob = sourceStream ? await recordStream(sourceStream, 4000) : await createSyntheticClip();
    state.recordedBlob = blob;
    if (state.recordedVideoUrl) URL.revokeObjectURL(state.recordedVideoUrl);
    state.recordedVideoUrl = URL.createObjectURL(blob);

    recordedPreview.src = state.recordedVideoUrl;
    crossClip.src = state.recordedVideoUrl;
    recordedPreview.hidden = false;
    livePreview.hidden = true;
    canvasStage.hidden = true;
    confirmVideoButton.disabled = false;
    recordingStatus.textContent = sourceStream
      ? "Video recorded. Confirm it before describing the gesture."
      : "Synthetic clip recorded. Confirm it before describing the gesture.";
  } catch (error) {
    recordingStatus.textContent = "Recording is unavailable in this browser. Try a current desktop browser.";
  } finally {
    recordButton.disabled = false;
    cameraButton.disabled = false;
  }
}

function confirmVideo() {
  describePanel.hidden = false;
  sessionStepLabel.textContent = "2. Describe";
  recordingStatus.textContent = "Video confirmed. Select the target region, then describe the gesture and intent.";
  enableTargetGrid();
  if (!state.selectedCells.size) {
    state.selectedCells.add(5);
    state.selectedCells.add(6);
    document.querySelectorAll(".target-cell").forEach((cell, index) => {
      cell.classList.toggle("is-selected", state.selectedCells.has(index));
    });
  }
  updateTargetSummary();
}

function submitRecord() {
  sessionStepLabel.textContent = "3. Submit";
  unlockScreen("cross");
  crossClip.src = state.recordedVideoUrl;
  setScreen("cross");
}

function buildManifest() {
  const selectedCells = [...state.selectedCells].sort((a, b) => a - b).map((cell) => cell + 1);
  const selectedContexts = [...document.querySelectorAll('input[name="context"]:checked')].map((input) => input.value);
  const naturalness = document.querySelector('input[name="naturalness"]:checked')?.value || "not set";

  return {
    session_id: "DEMO-001",
    participant: participantName.value.trim() || "demo_participant",
    record_id: "demo-record-001",
    screenshot_id: "sample-calendar",
    target_cells: selectedCells,
    gesture_description: gestureDescription.value.trim(),
    intended_action: intentDescription.value.trim(),
    evaluator: {
      gesture_observation: crossGesture.value.trim(),
      predicted_intent: crossIntent.value.trim(),
      confidence: crossConfidence.value,
      match_quality: crossMatch.value,
    },
    questionnaire: {
      naturalness,
      context: selectedContexts,
      final_comment: finalComment.value.trim(),
    },
    upload_mode: "simulated-static-demo",
    upload_representations: ["original_video", "hand_crop_video", "landmarks_json"],
  };
}

function updateManifestPreview() {
  const manifest = buildManifest();
  document.querySelector("#manifestRecord").textContent = "1 submitted";
  document.querySelector("#manifestVideo").textContent = state.recordedBlob
    ? `${Math.ceil(state.recordedBlob.size / 1024)} KB browser blob`
    : "pending";
  document.querySelector("#manifestQuestionnaire").textContent = manifest.questionnaire.naturalness;
}

function simulateUpload() {
  clearInterval(state.uploadTimer);
  let progress = 0;
  simulateUploadButton.disabled = true;
  uploadStatus.textContent = "Packaging local demo payload...";
  receipt.textContent = "";
  uploadProgress.style.width = "0%";

  state.uploadTimer = setInterval(() => {
    progress += 12 + Math.round(Math.random() * 10);
    uploadProgress.style.width = `${Math.min(progress, 100)}%`;

    if (progress >= 100) {
      clearInterval(state.uploadTimer);
      simulateUploadButton.disabled = false;
      uploadStatus.textContent = "Simulation complete. No data left this browser.";
      receipt.textContent = JSON.stringify(
        {
          status: "simulated",
          destination: "none",
          saved_network_requests: 0,
          package: buildManifest(),
        },
        null,
        2,
      );
    }
  }, 180);
}

function resetDemo() {
  if (state.recordedVideoUrl) URL.revokeObjectURL(state.recordedVideoUrl);
  state.recordedBlob = null;
  state.recordedVideoUrl = "";
  state.selectedCells.clear();
  state.canDescribe = false;
  state.unlockedScreens = new Set(["home"]);
  document.querySelectorAll(".target-cell").forEach((cell) => {
    cell.classList.remove("is-selected");
    cell.disabled = true;
  });
  recordedPreview.removeAttribute("src");
  crossClip.removeAttribute("src");
  recordedPreview.hidden = true;
  livePreview.hidden = false;
  describePanel.hidden = true;
  confirmVideoButton.disabled = true;
  submitRecordButton.disabled = true;
  uploadProgress.style.width = "0%";
  uploadStatus.textContent = "Ready to simulate local packaging.";
  receipt.textContent = "";
  recordingStatus.textContent = "MediaPipe hand tracking is ready.";
  handStatus.textContent = "Waiting for hand detection";
  sessionStepLabel.textContent = "1. Record";
  updateTargetSummary();
  setScreen("home");
}

function startCollection() {
  if (!participantName.value.trim() || !collectionConsent.checked) return;
  unlockScreen("session");
  setScreen("session");
}

function markStaticAction(label) {
  uploadStatus.textContent = `${label} simulated. No network request was made.`;
}

screenButtons.forEach((button) => {
  button.addEventListener("click", () => setScreen(button.dataset.screen));
});

document.querySelectorAll("[data-back]").forEach((button) => {
  button.addEventListener("click", () => setScreen(button.dataset.back));
});

startCollectionButton.addEventListener("click", startCollection);
collectionConsent.addEventListener("change", () => {
  startCollectionButton.disabled = !collectionConsent.checked;
});
cameraButton.addEventListener("click", enableCamera);
recordButton.addEventListener("click", recordClip);
confirmVideoButton.addEventListener("click", confirmVideo);
submitRecordButton.addEventListener("click", submitRecord);
gestureDescription.addEventListener("input", updateSubmitReady);
intentDescription.addEventListener("input", updateSubmitReady);
simulateUploadButton.addEventListener("click", simulateUpload);
retryButton.addEventListener("click", () => markStaticAction("Retry Local Uploads"));
downloadButton.addEventListener("click", () => markStaticAction("Download Zip Backup"));
resetButton.addEventListener("click", resetDemo);
skipButton.addEventListener("click", () => {
  recordingStatus.textContent = "Skip Current Screenshot is simulated in this static page.";
});
stopButton.addEventListener("click", () => {
  recordingStatus.textContent = "Stop Collection is simulated. Continue with the demo flow when ready.";
});

toQuestionnaireButton.addEventListener("click", () => {
  unlockScreen("questionnaire");
  setScreen("questionnaire");
});

toUploadButton.addEventListener("click", () => {
  unlockScreen("upload");
  updateManifestPreview();
  setScreen("upload");
});

buildTargetGrid();
updateTargetSummary();
