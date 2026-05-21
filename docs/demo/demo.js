const state = {
  activeStep: "collect",
  unlockedSteps: new Set(["collect"]),
  stream: null,
  recordedBlob: null,
  recordedVideoUrl: "",
  selectedCells: new Set(),
  uploadTimer: null,
};

const steps = ["collect", "cross", "questionnaire", "upload"];
const stepButtons = [...document.querySelectorAll(".step-pill")];
const panels = [...document.querySelectorAll(".panel")];
const targetGrid = document.querySelector("#targetGrid");
const targetSummary = document.querySelector("#targetSummary");
const livePreview = document.querySelector("#livePreview");
const recordedPreview = document.querySelector("#recordedPreview");
const crossClip = document.querySelector("#crossClip");
const recordingStatus = document.querySelector("#recordingStatus");
const cameraButton = document.querySelector("#cameraButton");
const recordButton = document.querySelector("#recordButton");
const toCrossButton = document.querySelector("#toCrossButton");
const toQuestionnaireButton = document.querySelector("#toQuestionnaireButton");
const toUploadButton = document.querySelector("#toUploadButton");
const gestureDescription = document.querySelector("#gestureDescription");
const intentDescription = document.querySelector("#intentDescription");
const crossGesture = document.querySelector("#crossGesture");
const crossIntent = document.querySelector("#crossIntent");
const crossConfidence = document.querySelector("#crossConfidence");
const crossMatch = document.querySelector("#crossMatch");
const finalComment = document.querySelector("#finalComment");
const simulateUploadButton = document.querySelector("#simulateUploadButton");
const uploadProgress = document.querySelector("#uploadProgress");
const uploadStatus = document.querySelector("#uploadStatus");
const receipt = document.querySelector("#receipt");
const resetButton = document.querySelector("#resetButton");
const canvasStage = document.querySelector("#canvasStage");
const syntheticCanvas = document.querySelector("#syntheticCanvas");

function setStep(step) {
  if (!state.unlockedSteps.has(step)) return;

  state.activeStep = step;
  stepButtons.forEach((button) => {
    const isActive = button.dataset.step === step;
    button.classList.toggle("is-active", isActive);
    button.disabled = !state.unlockedSteps.has(button.dataset.step);
  });
  panels.forEach((panel) => panel.classList.toggle("is-active", panel.id === step));
}

function unlockStep(step) {
  state.unlockedSteps.add(step);
  const button = stepButtons.find((item) => item.dataset.step === step);
  if (button) button.disabled = false;
}

function updateTargetSummary() {
  const cells = [...state.selectedCells].sort((a, b) => a - b);
  targetSummary.textContent = cells.length ? `Cells ${cells.map((cell) => cell + 1).join(", ")}` : "No cells selected";
  updateCollectionReady();
}

function updateCollectionReady() {
  const hasText = gestureDescription.value.trim() && intentDescription.value.trim();
  toCrossButton.disabled = !(state.recordedVideoUrl && state.selectedCells.size && hasText);
}

function updateCrossReady() {
  const hasText = crossGesture.value.trim() && crossIntent.value.trim();
  toQuestionnaireButton.disabled = !hasText;
}

function buildTargetGrid() {
  for (let index = 0; index < 16; index += 1) {
    const cell = document.createElement("button");
    cell.type = "button";
    cell.className = "target-cell";
    cell.setAttribute("aria-label", `Target cell ${index + 1}`);
    cell.addEventListener("click", () => {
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

async function enableCamera() {
  if (!navigator.mediaDevices?.getUserMedia) {
    recordingStatus.textContent = "Camera is not available. Synthetic recording will be used.";
    return;
  }

  try {
    state.stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
    livePreview.srcObject = state.stream;
    livePreview.hidden = false;
    recordedPreview.hidden = true;
    canvasStage.hidden = true;
    recordingStatus.textContent = "Camera ready. Record a short gesture clip.";
  } catch (error) {
    recordingStatus.textContent = "Camera permission was not granted. Synthetic recording will be used.";
  }
}

function drawSyntheticFrame(progress) {
  const ctx = syntheticCanvas.getContext("2d");
  const width = syntheticCanvas.width;
  const height = syntheticCanvas.height;
  const x = width * (0.18 + progress * 0.58);
  const y = height * (0.68 - Math.sin(progress * Math.PI) * 0.32);

  ctx.fillStyle = "#f7f5ef";
  ctx.fillRect(0, 0, width, height);

  ctx.fillStyle = "#1a2421";
  ctx.font = "700 34px Georgia";
  ctx.fillText("Synthetic gesture clip", 42, 70);

  ctx.strokeStyle = "#8e9b91";
  ctx.lineWidth = 2;
  for (let col = 0; col < 6; col += 1) {
    ctx.strokeRect(44 + col * 136, 118, 116, 76);
    ctx.strokeRect(44 + col * 136, 218, 116, 76);
  }

  ctx.strokeStyle = "#a54f34";
  ctx.lineWidth = 8;
  ctx.beginPath();
  ctx.moveTo(width * 0.18, height * 0.68);
  ctx.quadraticCurveTo(width * 0.45, height * 0.22, x, y);
  ctx.stroke();

  ctx.fillStyle = "#206c5d";
  ctx.beginPath();
  ctx.arc(x, y, 34, 0, Math.PI * 2);
  ctx.fill();

  ctx.fillStyle = "#e7b94e";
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
  recordingStatus.textContent = "Recording 4 seconds...";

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
    recordingStatus.textContent = sourceStream
      ? "Recorded from camera. This clip stays in the browser."
      : "Synthetic clip recorded. This clip stays in the browser.";
  } catch (error) {
    recordingStatus.textContent = "Recording is unavailable in this browser. Try a current desktop browser.";
  } finally {
    recordButton.disabled = false;
    cameraButton.disabled = false;
    updateCollectionReady();
  }
}

function buildManifest() {
  const selectedCells = [...state.selectedCells].sort((a, b) => a - b).map((cell) => cell + 1);
  const selectedContexts = [...document.querySelectorAll('input[name="context"]:checked')].map((input) => input.value);
  const naturalness = document.querySelector('input[name="naturalness"]:checked')?.value || "not set";

  return {
    session_id: "DEMO-001",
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
  };
}

function updateManifestPreview() {
  const manifest = buildManifest();
  document.querySelector("#manifestRecord").textContent = manifest.record_id;
  document.querySelector("#manifestVideo").textContent = state.recordedBlob
    ? `${Math.ceil(state.recordedBlob.size / 1024)} KB browser blob`
    : "pending";
  document.querySelector("#manifestEval").textContent = manifest.evaluator.predicted_intent ? "completed" : "pending";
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
  state.unlockedSteps = new Set(["collect"]);
  document.querySelectorAll(".target-cell").forEach((cell) => cell.classList.remove("is-selected"));
  document.querySelectorAll("input[type='text'], textarea").forEach((field) => {
    field.value = "";
  });
  recordedPreview.removeAttribute("src");
  crossClip.removeAttribute("src");
  recordedPreview.hidden = true;
  livePreview.hidden = false;
  uploadProgress.style.width = "0%";
  uploadStatus.textContent = "Ready to simulate local packaging.";
  receipt.textContent = "";
  recordingStatus.textContent = "Camera is optional for this static demo.";
  updateTargetSummary();
  updateCrossReady();
  setStep("collect");
}

stepButtons.forEach((button) => {
  button.addEventListener("click", () => setStep(button.dataset.step));
});

document.querySelectorAll("[data-back]").forEach((button) => {
  button.addEventListener("click", () => setStep(button.dataset.back));
});

cameraButton.addEventListener("click", enableCamera);
recordButton.addEventListener("click", recordClip);
gestureDescription.addEventListener("input", updateCollectionReady);
intentDescription.addEventListener("input", updateCollectionReady);
crossGesture.addEventListener("input", updateCrossReady);
crossIntent.addEventListener("input", updateCrossReady);
simulateUploadButton.addEventListener("click", simulateUpload);
resetButton.addEventListener("click", resetDemo);

toCrossButton.addEventListener("click", () => {
  unlockStep("cross");
  crossClip.src = state.recordedVideoUrl;
  setStep("cross");
});

toQuestionnaireButton.addEventListener("click", () => {
  unlockStep("questionnaire");
  setStep("questionnaire");
});

toUploadButton.addEventListener("click", () => {
  unlockStep("upload");
  updateManifestPreview();
  setStep("upload");
});

buildTargetGrid();
updateTargetSummary();
updateCrossReady();
