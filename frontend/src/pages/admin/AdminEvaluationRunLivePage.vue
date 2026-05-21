<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { useRoute } from "vue-router";
import { ElMessage } from "element-plus/es/components/message/index";
import { api } from "@/api/client";
import { t } from "@/i18n";
import AdminStateBlock from "./AdminStateBlock.vue";
import { errorMessage } from "./adminState";

type Progress = Record<string, any>;

const route = useRoute();
const runId = computed(() => String(route.params.runId || ""));
const progress = ref<Progress | null>(null);
const loading = ref(false);
const loadError = ref("");
let timer: number | undefined;

const percentage = computed(() => {
  const total = Number(progress.value?.target_count || 0);
  if (!total) return 0;
  return Math.min(100, Math.round((Number(progress.value?.completed_targets || 0) / total) * 100));
});

const currentTargetLabel = computed(() => {
  const current = progress.value?.current_target || {};
  if (!current.provider && !current.model) return "-";
  return `${current.provider || "-"} / ${current.model || "-"}`;
});

const failedTargets = computed(() => {
  return (progress.value?.targets || []).filter((target: Record<string, any>) => target.status === "failed");
});

function statusType(status: string) {
  if (status === "completed") return "success";
  if (status === "failed") return "danger";
  if (status === "running" || status === "queued") return "warning";
  return "info";
}

async function loadProgress() {
  loading.value = !progress.value;
  loadError.value = "";
  try {
    progress.value = await api<Progress>(`/api/evaluate/runs/${runId.value}/progress`);
    if (progress.value.status === "completed" || progress.value.status === "failed") stopPolling();
  } catch (error) {
    loadError.value = errorMessage(error, t("evaluationProgressLoadFailed"));
    ElMessage.error(loadError.value);
  } finally {
    loading.value = false;
  }
}

function startPolling() {
  stopPolling();
  timer = window.setInterval(() => {
    void loadProgress();
  }, 1800);
}

function stopPolling() {
  if (timer !== undefined) {
    window.clearInterval(timer);
    timer = undefined;
  }
}

onMounted(() => {
  void loadProgress();
  startPolling();
});

onUnmounted(stopPolling);
</script>

<template>
  <div class="evaluation-page">
    <AdminStateBlock
      :loading="loading"
      :error="loadError"
      :loading-text="t('loadingEvaluationProgress')"
      @retry="loadProgress"
    />

    <el-card shadow="never" class="evaluation-card">
      <template #header>
        <div class="evaluation-card__header">
          <span>{{ t("evaluationLiveProgress") }}：{{ runId }}</span>
          <router-link :to="`/admin/evaluate/runs/${runId}`">
            <el-button size="small">{{ t("openDetail") }}</el-button>
          </router-link>
        </div>
      </template>
      <div class="evaluation-live-summary">
        <el-tag :type="statusType(progress?.status || '')">{{ progress?.status || "-" }}</el-tag>
        <el-progress :percentage="percentage" />
      </div>
      <section class="atlas-grid atlas-grid--metrics evaluation-run-metrics">
        <article class="atlas-metric">
          <div class="atlas-kicker">{{ t("completedTargets") }}</div>
          <div class="atlas-value">{{ progress?.completed_targets || 0 }} / {{ progress?.target_count || 0 }}</div>
        </article>
        <article class="atlas-metric">
          <div class="atlas-kicker">{{ t("currentTarget") }}</div>
          <div class="atlas-value evaluation-live-current">{{ currentTargetLabel }}</div>
        </article>
        <article class="atlas-metric">
          <div class="atlas-kicker">{{ t("sampleCount") }}</div>
          <div class="atlas-value">{{ progress?.sample_count || 0 }}</div>
        </article>
        <article class="atlas-metric">
          <div class="atlas-kicker">{{ t("skippedResults") }}</div>
          <div class="atlas-value">{{ progress?.skipped_results || 0 }}</div>
        </article>
        <article class="atlas-metric" :class="{ 'atlas-metric--risk': Number(progress?.failed_targets || 0) > 0 }">
          <div class="atlas-kicker">{{ t("failedTargets") }}</div>
          <div class="atlas-value">{{ progress?.failed_targets || 0 }}</div>
        </article>
      </section>
      <div v-if="progress?.error" class="evaluation-failure-banner">
        <strong>{{ t("failureReason") }}</strong>
        <span>{{ progress.error }}</span>
      </div>
      <div v-if="failedTargets.length" class="evaluation-failure-list">
        <div class="evaluation-failure-list__title">{{ t("failureReason") }}</div>
        <div v-for="target in failedTargets" :key="target.target_id || `${target.provider}-${target.model}`" class="evaluation-failure-item">
          <strong>{{ target.provider || "-" }} / {{ target.model || "-" }}</strong>
          <span>{{ target.error || t("noFailureReason") }}</span>
        </div>
      </div>
    </el-card>

    <el-card shadow="never" class="evaluation-card">
      <template #header><span>{{ t("targetModels") }}</span></template>
      <el-table :data="progress?.targets || []" stripe>
        <el-table-column prop="provider" :label="t('provider')" width="130" />
        <el-table-column prop="model" :label="t('model')" min-width="210" show-overflow-tooltip />
        <el-table-column prop="status" :label="t('status')" width="110">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)">{{ row.status || "-" }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="total_results" :label="t('resultCount')" width="110" />
        <el-table-column prop="call_count" :label="t('callCount')" width="100" />
        <el-table-column prop="skipped_results" :label="t('skippedResults')" width="120" />
        <el-table-column :label="t('failureReason')" min-width="280" show-overflow-tooltip>
          <template #default="{ row }">
            <span v-if="row.error" class="evaluation-target-error">{{ row.error }}</span>
            <span v-else class="atlas-muted">-</span>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>
