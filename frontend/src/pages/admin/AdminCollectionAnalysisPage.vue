<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { ElMessage } from "element-plus/es/components/message/index";
import { api } from "@/api/client";
import { language, t } from "@/i18n";
import AdminStateBlock from "./AdminStateBlock.vue";
import { errorMessage, useAdminLoadState } from "./adminState";

const analysis = ref<Record<string, any> | null>(null);
const config = ref<Record<string, any>>({
  sampling_mode: "coverage_gap",
  target_count: 10,
  coverage_target_users: 5,
  upload_timing: "final_review",
  allowed_representations: ["original_video", "hand_crop_video", "landmarks_json"],
  consent_text_zh: "",
  consent_text_en: "",
});
const selected = ref<Record<string, any> | null>(null);
const detail = ref<Record<string, any> | null>(null);
const importing = ref(false);
const detailLoading = ref(false);
const savingConfig = ref(false);
const preview = ref<Record<string, any> | null>(null);
const packageFile = ref<File | null>(null);
const pageState = useAdminLoadState();
const detailVisible = computed({
  get: () => selected.value !== null,
  set: (value: boolean) => {
    if (!value) {
      selected.value = null;
      detail.value = null;
    }
  },
});
const detailRecords = computed(() => {
  const records = detail.value?.records || [];
  return [...records].sort((a, b) => Number(Boolean(b.is_active)) - Number(Boolean(a.is_active)) || String(b.created_at || "").localeCompare(String(a.created_at || "")));
});
const qualityRiskCount = computed(() => Number(analysis.value?.summary?.quality_warning_count || 0));
const replacedCount = computed(() => Number(analysis.value?.summary?.replaced_records || 0));
const importIssueCount = computed(() => Number((preview.value?.errors || []).length + (preview.value?.warnings || []).length));
const currentConsentField = computed(() => language.value === "en" ? "consent_text_en" : "consent_text_zh");
const currentConsentLabel = computed(() => language.value === "en" ? t("consentTextEn") : t("consentTextZh"));
const currentConsentMaxLength = computed(() => language.value === "en" ? 360 : 240);
const samplingModeOptions = computed(() => [
  { value: "coverage_gap", label: t("coverageGapFirst") },
  { value: "sequential", label: t("sequentialSampling") },
  { value: "random", label: t("randomSampling") },
]);
const uploadTimingOptions = computed(() => [
  { value: "final_review", label: t("uploadTimingFinalReview") },
  { value: "per_record", label: t("uploadTimingPerRecord") },
]);
const uploadRepresentations = [
  { value: "original_video", labelKey: "uploadOriginalVideo" },
  { value: "hand_crop_video", labelKey: "uploadHandCropVideo" },
  { value: "landmarks_json", labelKey: "uploadLandmarksJson" },
];

async function load() {
  await pageState.run(async () => {
    analysis.value = await api("/api/admin/collection-analysis");
    if (analysis.value?.config) {
      config.value = { ...analysis.value.config };
    }
  }, t("collectionAnalysisLoadFailed"));
}

function screenshotUrl(id: string) {
  return `/api/admin/media/screenshots/${id}`;
}

function recordMediaUrl(id: string) {
  return `/api/admin/media/records/${id}`;
}

async function openScreenshot(row: Record<string, any>) {
  selected.value = row;
  detail.value = null;
  detailLoading.value = true;
  try {
    detail.value = await api(`/api/admin/screenshots/${row.screenshot_id}`);
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : t("screenshotDetailLoadFailed"));
  } finally {
    detailLoading.value = false;
  }
}

async function choosePackage(event: Event) {
  const input = event.target as HTMLInputElement;
  packageFile.value = input.files?.[0] || null;
  preview.value = null;
  if (!packageFile.value) return;
  const form = new FormData();
  form.append("package_file", packageFile.value);
  importing.value = true;
  try {
    preview.value = await api("/api/admin/collection-packages/preview", { method: "POST", body: form });
  } catch (error) {
    ElMessage.error(errorMessage(error, t("previewFailed")));
  } finally {
    importing.value = false;
    input.value = "";
  }
}

async function importPackage() {
  if (!packageFile.value) return;
  const form = new FormData();
  form.append("package_file", packageFile.value);
  importing.value = true;
  try {
    const payload = await api<Record<string, any>>("/api/admin/collection-packages/import", { method: "POST", body: form });
    ElMessage.success(importCompleteMessage(Number(payload.imported || 0), Number(payload.skipped || 0)));
    preview.value = null;
    packageFile.value = null;
    await load();
  } catch (error) {
    ElMessage.error(errorMessage(error, t("importFailed")));
  } finally {
    importing.value = false;
  }
}

function exportAnalysis(format: "csv" | "json") {
  window.open(`/api/admin/collection-analysis/export?format=${format}`, "_blank");
}

async function saveConfig() {
  savingConfig.value = true;
  try {
    config.value = await api("/api/admin/collection-config", {
      method: "PUT",
      body: JSON.stringify(collectionConfigPayload()),
    });
    ElMessage.success(t("collectionConfigSaved"));
    await load();
  } catch (error) {
    ElMessage.error(errorMessage(error, t("saveFailed")));
  } finally {
    savingConfig.value = false;
  }
}

function collectionConfigPayload() {
  return {
    sampling_mode: config.value.sampling_mode,
    target_count: Number(config.value.target_count || 10),
    coverage_target_users: Number(config.value.coverage_target_users || 5),
    upload_timing: config.value.upload_timing,
    allowed_representations: Array.isArray(config.value.allowed_representations) ? config.value.allowed_representations : [],
    consent_text_zh: config.value.consent_text_zh || "",
    consent_text_en: config.value.consent_text_en || "",
  };
}

function bboxStyle(bbox: Record<string, number> | null | undefined) {
  if (!bbox) return {};
  return {
    left: `${Number(bbox.x || 0) * 100}%`,
    top: `${Number(bbox.y || 0) * 100}%`,
    width: `${Number(bbox.width || 0) * 100}%`,
    height: `${Number(bbox.height || 0) * 100}%`,
  };
}

function flagList(row: Record<string, any>): string[] {
  return Array.isArray(row.quality_flags) ? row.quality_flags : [];
}

function durationLabel(row: Record<string, any>) {
  const value = Number(row.video_metadata?.duration_ms || 0);
  return value > 0 ? `${(value / 1000).toFixed(1)}s` : "-";
}

function fileSizeLabel(row: Record<string, any>) {
  const value = Number(row.video_metadata?.file_size || 0);
  if (!value) return "-";
  if (value < 1024 * 1024) return `${Math.round(value / 1024)} KB`;
  return `${(value / 1024 / 1024).toFixed(1)} MB`;
}

function importCompleteMessage(imported: number, skipped: number) {
  return t("importComplete")
    .replace("{imported}", String(imported))
    .replace("{skipped}", String(skipped));
}

function previewTitle() {
  if (!preview.value) return "";
  return t("packagePreviewTitle")
    .replace("{records}", String(preview.value.record_count || 0))
    .replace("{screenshots}", String(preview.value.screenshot_ids?.length || 0))
    .replace("{issues}", String(importIssueCount.value));
}

onMounted(() => {
  void load();
});
</script>

<template>
  <div class="atlas-grid" style="gap: 18px;">
    <AdminStateBlock
      :loading="pageState.loading.value"
      :error="pageState.error.value"
      :loading-text="t('loadingCollectionAnalysis')"
      @retry="load"
    />
  </div>
  <div v-if="analysis && !pageState.error.value" class="atlas-grid" style="gap: 18px;">
    <section class="analysis-command-strip">
      <article class="atlas-metric">
        <div class="atlas-kicker">{{ t("openScreenshots") }}</div>
        <div class="atlas-value">{{ analysis.summary.collectable_screenshots }}</div>
      </article>
      <article class="atlas-metric">
        <div class="atlas-kicker">{{ t("coveredScreenshots") }}</div>
        <div class="atlas-value">{{ analysis.summary.covered_screenshots }}</div>
      </article>
      <article class="atlas-metric">
        <div class="atlas-kicker">{{ t("coverageGap") }}</div>
        <div class="atlas-value">{{ analysis.summary.coverage_gap_total }}</div>
      </article>
      <article class="atlas-metric">
        <div class="atlas-kicker">{{ t("activeRecords") }}</div>
        <div class="atlas-value">{{ analysis.summary.active_records }}</div>
      </article>
      <article class="atlas-metric atlas-metric--risk">
        <div class="atlas-kicker">{{ t("qualityRisk") }}</div>
        <div class="atlas-value">{{ qualityRiskCount }}</div>
      </article>
      <article class="atlas-metric">
        <div class="atlas-kicker">{{ t("replacedRecords") }}</div>
        <div class="atlas-value">{{ replacedCount }}</div>
      </article>
    </section>

    <el-card shadow="never" style="border-radius: 8px;">
      <template #header>
        <div class="analysis-header">
          <span>{{ t("collectionConfig") }}</span>
          <el-button type="primary" size="small" :loading="savingConfig" @click="saveConfig">{{ t("saveConfig") }}</el-button>
        </div>
      </template>
      <el-form class="config-form" label-position="top">
        <el-form-item :label="t('samplingStrategy')">
          <el-segmented v-model="config.sampling_mode" class="admin-segmented" size="small" :options="samplingModeOptions" />
        </el-form-item>
        <el-form-item :label="t('sessionTargetCount')">
          <el-input-number v-model="config.target_count" :min="1" :max="100" controls-position="right" />
        </el-form-item>
        <el-form-item :label="t('coverageTargetUsers')">
          <el-input-number v-model="config.coverage_target_users" :min="1" :max="100" controls-position="right" />
        </el-form-item>
        <el-form-item :label="t('uploadTiming')">
          <el-segmented v-model="config.upload_timing" class="admin-segmented" size="small" :options="uploadTimingOptions" />
        </el-form-item>
        <el-form-item :label="t('allowedUploadRepresentations')">
          <el-checkbox-group v-model="config.allowed_representations" class="admin-choice-row representation-checks">
            <el-checkbox
              v-for="option in uploadRepresentations"
              :key="option.value"
              :value="option.value"
              border
              size="small"
            >
              {{ t(option.labelKey) }}
            </el-checkbox>
          </el-checkbox-group>
        </el-form-item>
        <el-form-item class="config-form__wide" :label="currentConsentLabel">
          <el-input
            v-model="config[currentConsentField]"
            type="textarea"
            :rows="3"
            :maxlength="currentConsentMaxLength"
            show-word-limit
          />
        </el-form-item>
      </el-form>
    </el-card>

    <el-card shadow="never" style="border-radius: 8px;">
      <template #header>
        <div class="analysis-header">
          <span>{{ t("packageImport") }}</span>
          <div class="analysis-actions">
            <input type="file" accept=".zip,application/zip" @change="choosePackage" />
            <el-button type="primary" :disabled="!preview?.ok" :loading="importing" @click="importPackage">{{ t("importZip") }}</el-button>
          </div>
        </div>
      </template>
      <el-alert
        v-if="preview"
        :type="preview.ok ? 'success' : 'error'"
        :closable="false"
        :title="previewTitle()"
      />
      <div v-if="preview" class="atlas-grid" style="margin-top: 12px; gap: 8px;">
        <el-tag v-for="item in preview.errors || []" :key="item" type="danger">{{ item }}</el-tag>
        <el-tag v-for="item in preview.warnings || []" :key="item" type="warning">{{ item }}</el-tag>
      </div>
    </el-card>

    <el-card shadow="never" style="border-radius: 8px;">
      <template #header>
        <div class="analysis-header">
          <span>{{ t("coverageGap") }}</span>
          <div class="analysis-actions">
            <el-button size="small" @click="exportAnalysis('csv')">{{ t("exportCsv") }}</el-button>
            <el-button size="small" @click="exportAnalysis('json')">{{ t("exportJson") }}</el-button>
          </div>
        </div>
      </template>
      <el-table :data="analysis.screenshots" stripe @row-click="openScreenshot">
        <el-table-column :label="t('screenshot')" width="190">
          <template #default="{ row }">
            <div class="atlas-media-preview">
              <img :src="screenshotUrl(row.screenshot_id)" alt="screenshot" />
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="screenshot_id" :label="t('screenshotId')" min-width="190" />
        <el-table-column prop="active_user_count" :label="t('activeUserCount')" width="110" />
        <el-table-column prop="active_record_count" :label="t('activeRecords')" width="120" />
        <el-table-column prop="coverage_gap" :label="t('distanceToTarget')" width="100">
          <template #default="{ row }">
            <el-tag :type="row.coverage_gap === 0 ? 'success' : 'warning'">{{ row.coverage_gap }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="quality_warning_count" :label="t('qualityWarning')" width="130" />
        <el-table-column prop="replaced_record_count" :label="t('replacedRecords')" width="110" />
      </el-table>
    </el-card>

    <el-drawer v-model="detailVisible" :title="t('screenshotCollectionDetail')" size="78%">
      <div v-if="selected" class="atlas-grid" style="gap: 16px;">
        <div class="atlas-media-preview drawer-preview">
          <img :src="screenshotUrl(selected.screenshot_id)" alt="screenshot detail" />
        </div>
        <el-descriptions :column="2" border>
          <el-descriptions-item :label="t('screenshotId')">{{ selected.screenshot_id }}</el-descriptions-item>
          <el-descriptions-item :label="t('coverageTarget')">{{ selected.coverage_target }}</el-descriptions-item>
          <el-descriptions-item :label="t('activeUserCount')">{{ selected.active_user_count }}</el-descriptions-item>
          <el-descriptions-item :label="t('distanceToTarget')">{{ selected.coverage_gap }}</el-descriptions-item>
          <el-descriptions-item :label="t('activeRecords')">{{ selected.active_record_count }}</el-descriptions-item>
          <el-descriptions-item :label="t('qualityWarning')">{{ selected.quality_warning_count }}</el-descriptions-item>
        </el-descriptions>
        <el-table v-loading="detailLoading" :data="detailRecords" stripe>
          <el-table-column :label="t('targetBox')" width="150">
            <template #default="{ row }">
              <div class="atlas-media-preview record-screenshot">
                <img :src="screenshotUrl(row.screenshot_id)" alt="record screenshot" />
                <div v-if="row.target_bbox" class="record-bbox" :style="bboxStyle(row.target_bbox)" />
              </div>
            </template>
          </el-table-column>
          <el-table-column :label="t('video')" width="170">
            <template #default="{ row }">
              <div class="atlas-media-preview">
                <video :src="recordMediaUrl(row.record_id)" controls preload="metadata" />
              </div>
            </template>
          </el-table-column>
          <el-table-column :label="t('status')" width="120">
            <template #default="{ row }">
              <el-tag :type="row.is_active ? 'success' : 'info'">{{ row.is_active ? "active" : "replaced" }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="display_name" :label="t('user')" min-width="130" />
          <el-table-column prop="self_gesture_description" :label="t('gestureDescription')" min-width="190" />
          <el-table-column prop="self_intent_description" :label="t('intentDescription')" min-width="190" />
          <el-table-column :label="t('videoMetadata')" width="130">
            <template #default="{ row }">
              <div class="record-meta">
                <span>{{ durationLabel(row) }}</span>
                <span>{{ fileSizeLabel(row) }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column :label="t('qualityFlags')" min-width="190">
            <template #default="{ row }">
              <div class="record-flags">
                <el-tag v-if="!flagList(row).length" type="success">OK</el-tag>
                <el-tag v-for="flag in flagList(row)" v-else :key="flag" type="warning">{{ flag }}</el-tag>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="created_at" :label="t('created')" min-width="160" />
        </el-table>
      </div>
    </el-drawer>
  </div>
</template>

<style scoped>
.analysis-header,
.analysis-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.analysis-command-strip {
  display: grid;
  grid-template-columns: repeat(6, minmax(120px, 1fr));
  gap: 10px;
}

.atlas-metric--risk .atlas-value {
  color: var(--atlas-alert);
}

.drawer-preview {
  max-width: none;
  height: min(240px, 32vh);
  aspect-ratio: auto;
}

.drawer-preview img {
  object-fit: contain;
}

.analysis-actions {
  justify-content: flex-end;
}

.record-screenshot {
  position: relative;
}

.record-bbox {
  position: absolute;
  border: 2px solid #d94f3d;
  background: rgba(217, 79, 61, 0.12);
  pointer-events: none;
}

.record-flags,
.record-meta {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  flex-wrap: wrap;
}

.record-meta {
  flex-direction: column;
  color: var(--atlas-muted);
  font-size: 12px;
}

.config-form {
  display: grid;
  grid-template-columns: repeat(4, minmax(150px, 1fr));
  gap: 8px 16px;
}

.config-form__wide {
  grid-column: 1 / -1;
}

.representation-checks {
  display: flex;
  align-items: center;
  gap: 8px 14px;
  flex-wrap: wrap;
}

@media (max-width: 920px) {
  .analysis-command-strip {
    grid-template-columns: repeat(3, minmax(120px, 1fr));
  }

  .config-form {
    grid-template-columns: repeat(2, minmax(150px, 1fr));
  }
}

@media (max-width: 560px) {
  .analysis-command-strip {
    grid-template-columns: 1fr 1fr;
  }

  .config-form {
    grid-template-columns: 1fr;
  }
}
</style>
