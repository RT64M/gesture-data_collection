<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { ElMessage } from "element-plus/es/components/message/index";
import { useRoute, useRouter } from "vue-router";
import { api, collectTokenFor } from "@/api/client";
import type { NormalizedBbox } from "@/collect/bbox";
import { buildLocalCollectionZip, deleteLocalRecordForReview, downloadBlob, downloadServerCollectionZip, finalSubmitLocalSession, getLocalReviewPreview, type UploadRepresentation } from "@/collect/localPackage";
import { applySessionLanguage } from "@/collect/sessionLanguage";
import { t } from "@/i18n";

const route = useRoute();
const router = useRouter();
const preview = ref<Record<string, any> | null>(null);
const exporting = ref(false);
const selectedRepresentation = ref<UploadRepresentation>("original_video");
const loading = ref(true);
const loadError = ref("");
const deleteDialogVisible = ref(false);
const deleteTarget = ref<Record<string, any> | null>(null);
const deletingRecord = ref(false);
const localObjectUrls: string[] = [];
const lastSyncResult = ref<{ synced: number; skipped: number } | null>(null);
const records = computed(() => (Array.isArray(preview.value?.records) ? preview.value?.records : []) as Array<Record<string, any>>);
const submittedCount = computed(() => records.value.length);
const pendingUploadCount = computed(() => records.value.filter((row) => row.uploaded === false || String(row.record_id || "").startsWith("local_")).length);
const syncedCount = computed(() => Math.max(0, submittedCount.value - pendingUploadCount.value));
const targetCount = computed(() => Number(preview.value?.session?.target_count || submittedCount.value || 0));
const representationOptions: Array<{ value: UploadRepresentation; labelKey: string; noteKey: string }> = [
  { value: "original_video", labelKey: "uploadOriginalVideo", noteKey: "uploadOriginalVideoNote" },
  { value: "hand_crop_video", labelKey: "uploadHandCropVideo", noteKey: "uploadHandCropVideoNote" },
  { value: "landmarks_json", labelKey: "uploadLandmarksJson", noteKey: "uploadLandmarksJsonNote" },
];
const visibleRepresentationOptions = computed(() => {
  const allowed = Array.isArray(preview.value?.session?.allowed_representations)
    ? new Set(preview.value.session.allowed_representations)
    : null;
  const options = allowed ? representationOptions.filter((option) => allowed.has(option.value)) : representationOptions;
  return options.length ? options : representationOptions;
});

function recordMediaUrl(recordId: string) {
  const sessionId = String(route.params.sessionId || "");
  const token = collectTokenFor(sessionId);
  return `/api/collect/media/records/${recordId}?session_id=${encodeURIComponent(sessionId)}&token=${encodeURIComponent(token)}`;
}

function screenshotSrc(row: Record<string, any>) {
  return row.screenshot_url || `/api/collect/media/screenshots/${row.screenshot_id}`;
}

onMounted(async () => {
  await loadReview();
});

onUnmounted(() => {
  for (const url of localObjectUrls) URL.revokeObjectURL(url);
});

async function loadReview() {
  await applySessionLanguage(String(route.params.sessionId || ""));
  loading.value = true;
  loadError.value = "";
  const sessionId = String(route.params.sessionId || "");
  try {
    const serverPreview = await api<Record<string, any>>(`/api/collect/sessions/${route.params.sessionId}/review`);
    const localPreview = await getLocalReviewPreview(sessionId);
    preview.value = mergeServerAndLocalPreview(serverPreview, localPreview);
  } catch {
    preview.value = await getLocalReviewPreview(sessionId);
  }
  normalizeSelectedRepresentation();
  trackLocalObjectUrls();
  if (!preview.value) {
    loadError.value = t("reviewUnavailable");
  }
  loading.value = false;
}

function normalizeSelectedRepresentation() {
  const first = visibleRepresentationOptions.value[0]?.value || "original_video";
  if (!visibleRepresentationOptions.value.some((option) => option.value === selectedRepresentation.value)) {
    selectedRepresentation.value = first;
  }
}

async function exportZip() {
  exporting.value = true;
  try {
    const sessionId = String(route.params.sessionId || "");
    const blob = await buildDownloadZip(sessionId);
    downloadBlob(blob, `collection-${sessionId}.zip`);
    ElMessage.success(t("localZipGenerated"));
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : t("zipFailed"));
  } finally {
    exporting.value = false;
  }
}

async function buildDownloadZip(sessionId: string): Promise<Blob> {
  if (pendingUploadCount.value > 0) {
    return buildLocalCollectionZip(sessionId);
  }
  try {
    return await downloadServerCollectionZip(sessionId);
  } catch (error) {
    console.warn(error);
    return buildLocalCollectionZip(sessionId);
  }
}

async function finalSubmit() {
  exporting.value = true;
  try {
    const result = await finalSubmitLocalSession(String(route.params.sessionId), selectedRepresentation.value);
    lastSyncResult.value = { synced: Number(result.imported || 0), skipped: Number(result.skipped || 0) };
    ElMessage.success(t("finalSubmitDone"));
    await loadReview();
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : t("submitFailed"));
  } finally {
    exporting.value = false;
  }
}

function mergeServerAndLocalPreview(serverPreview: Record<string, any>, localPreview: Record<string, any> | null): Record<string, any> {
  if (!localPreview?.records?.length) return serverPreview;
  const serverRecords = (serverPreview.records || []).map((record: Record<string, any>) => ({ ...record, uploaded: record.uploaded ?? true }));
  const seen = new Set(
    serverRecords
      .flatMap((record: Record<string, any>) => [
        String(record.record_id || ""),
        String(record.client_record_id || ""),
      ])
      .filter(Boolean),
  );
  const localOnly = localPreview.records.filter((record: Record<string, any>) => {
    if (record.uploaded !== false) return false;
    const keys = [String(record.record_id || ""), String(record.client_record_id || "")].filter(Boolean);
    return keys.length > 0 && keys.every((key) => !seen.has(key));
  });
  return {
    ...serverPreview,
    records: [...serverRecords, ...localOnly].sort((a, b) => Number(a.item_order || 0) - Number(b.item_order || 0)),
    questionnaire: serverPreview.questionnaire || localPreview.questionnaire || null,
  };
}

function trackLocalObjectUrls() {
  localObjectUrls.splice(0).forEach((url) => URL.revokeObjectURL(url));
  for (const row of preview.value?.records || []) {
    if (row.video_url) localObjectUrls.push(row.video_url);
  }
}

function bboxStyle(bbox: NormalizedBbox | null | undefined) {
  if (!bbox) return {};
  return {
    left: `${bbox.x * 100}%`,
    top: `${bbox.y * 100}%`,
    width: `${bbox.width * 100}%`,
    height: `${bbox.height * 100}%`,
  };
}

async function retake(row: Record<string, any>) {
  await router.push(`/collect/retake/${route.params.sessionId}/${row.item_id}`);
}

function openDeleteDialog(row: Record<string, any>) {
  deleteTarget.value = row;
  deleteDialogVisible.value = true;
}

async function deleteReviewRecord(mode: "delete" | "retake") {
  const row = deleteTarget.value;
  if (!row || deletingRecord.value) return;
  const sessionId = String(route.params.sessionId || "");
  deletingRecord.value = true;
  try {
    await deleteLocalRecordForReview(sessionId, row);
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : t("reviewDeleteLocalFailed"));
    deletingRecord.value = false;
    return;
  }
  try {
    if (!isLocalPendingRecord(row)) {
      await api(`/api/collect/sessions/${sessionId}/items/${row.item_id}/delete-record`, { method: "POST" });
    }
    ElMessage.success(t("reviewRecordDeleted"));
    deleteDialogVisible.value = false;
    deleteTarget.value = null;
    if (mode === "retake") {
      await router.push(`/collect/retake/${sessionId}/${row.item_id}`);
      return;
    }
    await loadReview();
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : t("reviewDeleteServerFailed"));
  } finally {
    deletingRecord.value = false;
  }
}

function isLocalPendingRecord(row: Record<string, any>) {
  return row.uploaded === false || String(row.record_id || "").startsWith("local_");
}
</script>

<template>
  <el-card v-if="loading || loadError" shadow="never" style="border-radius: 8px;">
    <p class="atlas-subtle">{{ loading ? t("loadingReview") : loadError }}</p>
  </el-card>
  <el-card v-if="preview" shadow="never" style="border-radius: 8px;">
    <template #header>
      <div class="collect-review-header">
        <div>
          <span>{{ t("submissionReceipt") }}</span>
          <div class="review-status-line">
            <strong>{{ submittedCount }} {{ t("submittedCount") }}</strong>
            <span>{{ syncedCount }} {{ t("syncedStatus") }}</span>
            <span>{{ pendingUploadCount }} {{ t("pendingUploadCount") }}</span>
            <span>{{ t("zipBackupAvailable") }}</span>
          </div>
        </div>
        <div style="display:flex; gap:10px; flex-wrap:wrap;">
          <el-button type="primary" :loading="exporting" @click="finalSubmit">{{ t("confirmAndUpload") }}</el-button>
          <el-button type="primary" :loading="exporting" @click="exportZip">{{ t("downloadZipBackup") }}</el-button>
        </div>
      </div>
    </template>
    <section class="review-representation-row">
      <button
        v-for="option in visibleRepresentationOptions"
        :key="option.value"
        type="button"
        class="review-representation"
        :class="{ 'review-representation--selected': selectedRepresentation === option.value }"
        @click="selectedRepresentation = option.value"
      >
        <strong>{{ t(option.labelKey) }}</strong>
        <span>{{ t(option.noteKey) }}</span>
      </button>
    </section>
    <section class="review-receipt-summary">
      <article>
        <span>{{ t("submittedCount") }}</span>
        <strong>{{ submittedCount }} / {{ targetCount }}</strong>
      </article>
      <article>
        <span>{{ t("syncedStatus") }}</span>
        <strong>{{ syncedCount }}</strong>
      </article>
      <article>
        <span>{{ t("pendingUploadStatus") }}</span>
        <strong>{{ pendingUploadCount }}</strong>
      </article>
    </section>
    <p class="atlas-subtle review-note">{{ t("collectionReviewNote") }}</p>
    <section v-if="records.length" class="review-record-grid">
      <article v-for="row in records" :key="row.record_id" class="review-record-card">
        <div class="review-card-media">
          <div class="review-screenshot">
            <img :src="screenshotSrc(row)" alt="screenshot" />
            <div v-if="row.target_bbox" class="review-bbox" :style="bboxStyle(row.target_bbox)" />
          </div>
          <div class="review-video">
            <video
              v-if="selectedRepresentation !== 'landmarks_json'"
              :src="row.video_url || recordMediaUrl(row.record_id)"
              controls
              preload="metadata"
            />
            <div v-else class="review-landmarks-placeholder">
              <strong>{{ t("landmarksOnlyRecord") }}</strong>
              <span>{{ t("landmarksOnlyRecordNote") }}</span>
            </div>
          </div>
        </div>
        <div class="review-card-body">
          <div class="review-card-head">
            <strong>{{ row.record_id }}</strong>
            <el-tag :type="row.uploaded === false || String(row.record_id || '').startsWith('local_') ? 'warning' : 'success'">
              {{ row.uploaded === false || String(row.record_id || '').startsWith('local_') ? t("pendingUploadStatus") : t("syncedStatus") }}
            </el-tag>
          </div>
          <p><span>{{ t("gestureDescription") }}</span>{{ row.self_gesture_description }}</p>
          <p><span>{{ t("intentDescription") }}</span>{{ row.self_intent_description }}</p>
          <div class="review-card-actions">
            <el-tag v-if="!(row.quality_flags || []).length" type="success">OK</el-tag>
            <el-tag v-else type="warning">{{ (row.quality_flags || []).length }} warning</el-tag>
            <el-button size="small" @click="retake(row)">{{ t("retake") }}</el-button>
            <el-button size="small" type="danger" plain @click="openDeleteDialog(row)">{{ t("delete") }}</el-button>
          </div>
        </div>
      </article>
    </section>
    <section v-else class="review-empty-state">
      <strong>{{ t("emptyReviewRecords") }}</strong>
    </section>
  </el-card>
  <el-dialog v-model="deleteDialogVisible" :title="t('reviewDeleteTitle')" width="480px">
    <p class="atlas-subtle review-delete-copy">{{ t("reviewDeleteMessage") }}</p>
    <template #footer>
      <div class="review-delete-actions">
        <el-button :disabled="deletingRecord" @click="deleteDialogVisible = false">{{ t("cancel") }}</el-button>
        <el-button type="danger" plain :loading="deletingRecord" @click="deleteReviewRecord('delete')">{{ t("reviewDeleteOnly") }}</el-button>
        <el-button type="danger" :loading="deletingRecord" @click="deleteReviewRecord('retake')">{{ t("reviewDeleteAndRetake") }}</el-button>
      </div>
    </template>
  </el-dialog>
</template>

<style scoped>
.collect-review-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.review-status-line {
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
  margin-top: 6px;
  color: var(--atlas-muted);
  font-size: 12px;
}

.review-status-line strong {
  color: var(--atlas-ink);
}

.review-receipt-summary {
  display: grid;
  grid-template-columns: repeat(3, minmax(120px, 1fr));
  gap: 10px;
  margin-bottom: 12px;
}

.review-representation-row {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  margin-bottom: 14px;
}

.review-representation {
  display: grid;
  gap: 6px;
  min-height: 92px;
  padding: 12px;
  text-align: left;
  border: 1px solid var(--atlas-line);
  border-radius: 8px;
  background: var(--atlas-panel);
  color: var(--atlas-ink);
  cursor: pointer;
}

.review-representation span {
  color: var(--atlas-muted);
  font-size: 12px;
  line-height: 1.35;
}

.review-representation--selected {
  border-color: var(--atlas-accent);
  box-shadow: 0 0 0 3px var(--atlas-accent-soft);
}

.review-receipt-summary article {
  padding: 12px;
  border: 1px solid var(--atlas-line);
  border-radius: 8px;
  background: #fffdf8;
}

.review-receipt-summary span {
  display: block;
  color: var(--atlas-muted);
  font-size: 12px;
}

.review-receipt-summary strong {
  display: block;
  margin-top: 4px;
  font-size: 22px;
}

.review-note {
  margin: 0 0 12px;
}

.review-bbox {
  position: absolute;
  border: 2px solid #d94f3d;
  background: rgba(217, 79, 61, 0.12);
  pointer-events: none;
}

.review-record-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 12px;
}

.review-empty-state {
  display: grid;
  place-items: center;
  min-height: 120px;
  padding: 18px;
  border: 1px dashed var(--atlas-line);
  border-radius: 8px;
  background: #fffdf8;
  color: var(--atlas-muted);
  text-align: center;
}

.review-record-card {
  display: grid;
  gap: 12px;
  padding: 12px;
  border: 1px solid var(--atlas-line);
  border-radius: 8px;
  background: #fffdf8;
}

.review-card-media {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 10px;
}

.review-screenshot,
.review-video,
.review-landmarks-placeholder {
  position: relative;
  overflow: hidden;
  min-height: 148px;
  border: 1px solid var(--atlas-line);
  border-radius: 8px;
  background: #111;
}

.review-screenshot {
  background: #fff;
}

.review-screenshot img,
.review-video video {
  display: block;
  width: 100%;
  height: 100%;
  aspect-ratio: 4 / 3;
  object-fit: contain;
}

.review-landmarks-placeholder {
  display: grid;
  place-items: center;
  gap: 6px;
  padding: 16px;
  color: #fff;
  text-align: center;
}

.review-landmarks-placeholder span {
  color: rgba(255, 255, 255, 0.72);
  font-size: 12px;
  line-height: 1.4;
}

.review-card-body {
  display: grid;
  gap: 8px;
}

.review-card-head,
.review-card-actions {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
}

.review-card-head strong {
  min-width: 0;
  overflow-wrap: anywhere;
}

.review-card-body p {
  margin: 0;
  color: var(--atlas-ink);
  line-height: 1.45;
}

.review-card-body p span {
  display: block;
  margin-bottom: 2px;
  color: var(--atlas-muted);
  font-size: 12px;
}

.review-delete-copy {
  margin: 0;
  line-height: 1.5;
}

.review-delete-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  flex-wrap: wrap;
}

@media (max-width: 720px) {
  .review-receipt-summary,
  .review-representation-row {
    grid-template-columns: 1fr;
  }

  .review-card-media {
    grid-template-columns: 1fr;
  }
}
</style>
