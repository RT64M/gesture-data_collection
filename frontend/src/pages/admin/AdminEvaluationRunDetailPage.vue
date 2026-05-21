<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { ElMessage } from "element-plus/es/components/message/index";
import { api } from "@/api/client";
import { t } from "@/i18n";
import AdminStateBlock from "./AdminStateBlock.vue";
import AdminScreenshotThumb from "./AdminScreenshotThumb.vue";
import { errorMessage } from "./adminState";

type TargetInfo = { target_id: string; provider: string; model: string };

type RunDetail = {
  run: Record<string, any>;
  core_results: Record<string, any>;
  targets: TargetInfo[];
  artifacts: Record<string, string>;
};

const route = useRoute();
const runId = computed(() => String(route.params.runId || ""));

const detail = ref<RunDetail | null>(null);
const loading = ref(false);
const loadError = ref("");
const selectedTargetId = ref("");
const targetReport = ref<Record<string, any> | null>(null);
const targetLoading = ref(false);
const targetError = ref("");

const runConfig = computed(() => detail.value?.run?.config || {});
const dataScope = computed(() => runConfig.value?.data_scope || {});
const modes = computed(() => runConfig.value?.modes || (runConfig.value?.mode ? [runConfig.value.mode] : []));
const runSummary = computed(() => detail.value?.run?.summary || {});
const coreResults = computed(() => detail.value?.core_results || {});
const reportStartedAt = computed(() => coreResults.value.started_at || runSummary.value.started_at || detail.value?.run?.started_at || "-");
const reportEndedAt = computed(() => coreResults.value.ended_at || runSummary.value.ended_at || detail.value?.run?.completed_at || "-");
const reportLatencyMs = computed(() => coreResults.value.total_latency_ms ?? runSummary.value.total_latency_ms ?? "-");

const targets = computed(() => detail.value?.targets || []);

const resultsByTargetMode = computed<Array<Record<string, any>>>(() => {
  const items = coreResults.value.results_by_target_mode || {};
  return Object.values(items) as Array<Record<string, any>>;
});

const totalFailedCalls = computed(() =>
  resultsByTargetMode.value.reduce<number>((sum, item) => sum + Number(item.failed_target_calls || 0) + Number(item.failed_judge_calls || 0), 0),
);

const detailMetrics = computed(() => [
  { label: t("targetModelCount"), value: String(targets.value.length) },
  { label: t("mode"), value: modes.value.join(", ") || "-" },
  { label: t("totalResults"), value: String(detail.value?.run?.summary?.total_results ?? "-") },
  { label: t("failedCalls"), value: String(totalFailedCalls.value), risk: totalFailedCalls.value > 0 },
]);

const sampleRows = computed(() => {
  const report = targetReport.value?.report || {};
  const rows: Array<Record<string, any>> = [];
  for (const sample of report.samples || []) {
    const screenshot = sample.screenshot || {};
    const metadata = sample.metadata || {};
    const screenshotId = screenshot.screenshot_id || metadata.screenshot_id || "";
    const coreIntent = screenshot.core_intent || metadata.core_intent || "";
    const results = sample.results || {};
    for (const [mode, result] of Object.entries(results)) {
      const prediction = (result as any)?.prediction || {};
      const judge = (result as any)?.judge || {};
      rows.push({
        sample_id: sample.sample_id,
        screenshot_id: screenshotId,
        core_intent: coreIntent,
        mode,
        ground_truth_gesture_description: sample.ground_truth_gesture_description,
        ground_truth_intent: sample.ground_truth_intent,
        predicted_gesture: prediction.gesture_description || "",
        predicted_intent: prediction.predicted_intent || "",
        judge_score: judge.score || "",
      });
    }
  }
  return rows;
});

function openArtifact(url?: string) {
  if (!url) return;
  window.open(url, "_blank");
}

function statusType(status: string) {
  if (status === "completed") return "success";
  if (status === "failed") return "danger";
  if (status === "running" || status === "queued") return "warning";
  return "info";
}

function statusText(status: string) {
  if (status === "completed" || status === "failed" || status === "running" || status === "queued") {
    return t(status);
  }
  return status || "-";
}

function scoreType(score: string | number) {
  const value = String(score || "").toLowerCase();
  if (value === "correct" || value === "1" || value === "1.0") return "success";
  if (value === "partial") return "warning";
  if (value === "wrong" || value === "0" || value === "0.0") return "danger";
  return "info";
}

function metricType(value: string | number) {
  const numeric = Number(value);
  if (Number.isNaN(numeric)) return "info";
  if (numeric >= 0.8) return "success";
  if (numeric >= 0.5) return "warning";
  return "danger";
}

async function loadDetail() {
  loading.value = true;
  loadError.value = "";
  try {
    detail.value = await api<RunDetail>(`/api/evaluate/runs/${runId.value}/detail`);
    const firstTarget = detail.value.targets?.[0];
    if (firstTarget) {
      selectedTargetId.value = firstTarget.target_id;
    }
  } catch (error: any) {
    loadError.value = errorMessage(error, t("detailLoadFailed"));
    ElMessage.error(loadError.value);
  } finally {
    loading.value = false;
  }
}

async function loadTargetReport(targetId: string) {
  if (!targetId) return;
  targetLoading.value = true;
  targetError.value = "";
  try {
    targetReport.value = await api<Record<string, any>>(`/api/evaluate/runs/${runId.value}/targets/${targetId}`);
  } catch (error: any) {
    targetReport.value = null;
    targetError.value = errorMessage(error, t("targetLoadFailed"));
    ElMessage.error(targetError.value);
  } finally {
    targetLoading.value = false;
  }
}

watch(
  () => selectedTargetId.value,
  (value) => {
    void loadTargetReport(value);
  },
);

onMounted(() => {
  void loadDetail();
});
</script>

<template>
  <div class="evaluation-page">
    <AdminStateBlock
      :loading="loading"
      :error="loadError"
      :loading-text="t('loadingEvaluationDetail')"
      @retry="loadDetail"
    />
    <section v-if="!loadError" class="atlas-grid atlas-grid--metrics evaluation-run-metrics">
      <article v-for="metric in detailMetrics" :key="metric.label" class="atlas-metric" :class="{ 'atlas-metric--risk': metric.risk }">
        <div class="atlas-kicker">{{ metric.label }}</div>
        <div class="atlas-value">{{ metric.value }}</div>
      </article>
    </section>

    <el-card v-if="!loadError" shadow="never" class="evaluation-card" v-loading="loading">
      <template #header>
        <div class="evaluation-card__header">
          <span>{{ t("evaluationDetail") }}{{ runId }}</span>
          <div class="evaluation-inline-actions">
            <el-button size="small" @click="openArtifact(detail?.artifacts?.core_results_url)">{{ t("exportCoreResults") }}</el-button>
            <el-button size="small" @click="openArtifact(detail?.artifacts?.paper_report_url)">{{ t("exportReport") }}</el-button>
          </div>
        </div>
      </template>
      <el-descriptions :column="3" border>
        <el-descriptions-item :label="t('status')">
          <el-tag :type="statusType(detail?.run?.status || '')">{{ statusText(detail?.run?.status || "") }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item :label="t('createdAt')">{{ detail?.run?.created_at || "-" }}</el-descriptions-item>
        <el-descriptions-item :label="t('completedAt')">{{ detail?.run?.completed_at || "-" }}</el-descriptions-item>
        <el-descriptions-item :label="t('reportStarted')">{{ reportStartedAt }}</el-descriptions-item>
        <el-descriptions-item :label="t('reportEnded')">{{ reportEndedAt }}</el-descriptions-item>
        <el-descriptions-item :label="t('reportLatency')">{{ reportLatencyMs === "-" ? "-" : `${reportLatencyMs} ms` }}</el-descriptions-item>
        <el-descriptions-item :label="t('targetModelCount')">{{ targets.length }}</el-descriptions-item>
        <el-descriptions-item :label="t('evaluationMode')">{{ modes.join(", ") || "-" }}</el-descriptions-item>
        <el-descriptions-item :label="t('judge')">{{ (runConfig?.judge?.provider || runConfig?.judge_provider || "-") }} / {{ (runConfig?.judge?.model || runConfig?.judge_model || "-") }}</el-descriptions-item>
        <el-descriptions-item :label="t('screenshotScope')">{{ dataScope?.screenshot_count ? `${dataScope.screenshot_count} ${t("screenshotUnit")}` : t("all") }}</el-descriptions-item>
        <el-descriptions-item :label="t('gestureScope')">{{ dataScope?.record_count ? `${dataScope.record_count} ${t("gestureUnit")}` : t("all") }}</el-descriptions-item>
        <el-descriptions-item :label="t('totalResults')">{{ detail?.run?.summary?.total_results ?? "-" }}</el-descriptions-item>
      </el-descriptions>
    </el-card>

    <el-card v-if="!loadError" shadow="never" class="evaluation-card">
      <template #header><span>{{ t("aggregateResults") }}</span></template>
      <el-table :data="resultsByTargetMode" stripe>
        <el-table-column prop="provider" :label="t('provider')" width="130" />
        <el-table-column prop="model" :label="t('model')" min-width="190" show-overflow-tooltip />
        <el-table-column prop="mode" :label="t('mode')" width="115" />
        <el-table-column prop="sample_count" :label="t('sampleCount')" width="95" />
        <el-table-column prop="correct" label="Correct" width="90" />
        <el-table-column prop="partial" label="Partial" width="90" />
        <el-table-column prop="wrong" label="Wrong" width="90" />
        <el-table-column prop="accuracy" label="Accuracy" width="110">
          <template #default="{ row }">
            <el-tag :type="metricType(row.accuracy)">{{ row.accuracy ?? "-" }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="partial_rate" label="Partial Rate" width="120">
          <template #default="{ row }">
            <el-tag type="info">{{ row.partial_rate ?? "-" }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="failed_target_calls" :label="t('failedCalls')" width="115">
          <template #default="{ row }">
            <el-tag :type="Number(row.failed_target_calls || 0) > 0 ? 'danger' : 'success'">{{ row.failed_target_calls || 0 }}</el-tag>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-card v-if="!loadError" shadow="never" class="evaluation-card">
      <template #header>
        <div class="evaluation-card__header">
          <span>{{ t("targetResultDetails") }}</span>
          <el-select v-model="selectedTargetId" :placeholder="t('selectTargetModel')" class="evaluation-target-select">
            <el-option v-for="target in targets" :key="target.target_id" :label="`${target.provider} / ${target.model}`" :value="target.target_id" />
          </el-select>
        </div>
      </template>
      <AdminStateBlock
        :loading="targetLoading"
        :error="targetError"
        :loading-text="t('loadingTargetDetail')"
        @retry="loadTargetReport(selectedTargetId)"
      />
      <el-table v-if="!targetError" :data="sampleRows" stripe v-loading="targetLoading">
        <el-table-column :label="t('screenshot')" width="170">
          <template #default="{ row }">
            <AdminScreenshotThumb v-if="row.screenshot_id" :screenshot-id="row.screenshot_id" />
            <span v-else>-</span>
          </template>
        </el-table-column>
        <el-table-column prop="core_intent" :label="t('coreIntent')" min-width="170" show-overflow-tooltip />
        <el-table-column :label="t('gestureComparison')" min-width="260">
          <template #default="{ row }">
            <div class="evaluation-comparison-cell">
              <div><span>{{ t("groundTruthShort") }}</span>{{ row.ground_truth_gesture_description || "-" }}</div>
              <div><span>{{ t("predictedShort") }}</span>{{ row.predicted_gesture || "-" }}</div>
            </div>
          </template>
        </el-table-column>
        <el-table-column :label="t('intentComparison')" min-width="260">
          <template #default="{ row }">
            <div class="evaluation-comparison-cell">
              <div><span>{{ t("groundTruthShort") }}</span>{{ row.ground_truth_intent || "-" }}</div>
              <div><span>{{ t("predictedShort") }}</span>{{ row.predicted_intent || "-" }}</div>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="judge_score" :label="t('score')" width="105">
          <template #default="{ row }">
            <el-tag :type="scoreType(row.judge_score)">{{ row.judge_score || "-" }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="mode" :label="t('mode')" width="115" />
      </el-table>
    </el-card>
  </div>
</template>
