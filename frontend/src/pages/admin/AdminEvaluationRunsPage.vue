<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { api } from "@/api/client";
import { t } from "@/i18n";
import AdminStateBlock from "./AdminStateBlock.vue";
import { useAdminLoadState } from "./adminState";

type EvaluationRun = Record<string, any>;

const runs = ref<EvaluationRun[]>([]);
const pageState = useAdminLoadState();

const runSummary = computed(() => {
  const total = runs.value.length;
  const completed = runs.value.filter((row) => row.status === "completed").length;
  const running = runs.value.filter((row) => row.status === "running" || row.status === "queued").length;
  const failed = runs.value.filter((row) => row.status === "failed").length;
  return { total, completed, running, failed };
});

function shortRunId(value: string) {
  if (!value || value.length <= 18) return value || "-";
  return `${value.slice(0, 10)}...${value.slice(-6)}`;
}

function targetCount(row: EvaluationRun) {
  return row.config?.targets?.length || row.config?.target_models?.length || (row.config?.target_model ? 1 : 0);
}

function modeLabel(row: EvaluationRun) {
  return row.config?.modes?.join(", ") || row.config?.mode || "-";
}

function judgeLabel(row: EvaluationRun) {
  const judge = row.config?.judge || {};
  if (judge.provider && judge.model) return `${judge.provider} / ${judge.model}`;
  if (row.config?.judge_provider && row.config?.judge_model) return `${row.config.judge_provider} / ${row.config.judge_model}`;
  return "-";
}

function selectedScope(row: EvaluationRun) {
  const screenshotCount = row.config?.data_scope?.screenshot_count ?? (row.config?.screenshot_ids?.length || 0);
  const recordCount = row.config?.data_scope?.record_count ?? (row.config?.record_ids?.length || 0);
  if (screenshotCount) return t("scopeScreenshotsGestures").replace("{screenshots}", String(screenshotCount)).replace("{gestures}", String(recordCount));
  return t("allData");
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

async function load() {
  await pageState.run(async () => {
    runs.value = await api<EvaluationRun[]>("/api/evaluate/runs");
  }, t("evaluationRunsLoadFailed"));
}

onMounted(() => {
  void load();
});
</script>

<template>
  <div class="evaluation-page">
    <AdminStateBlock
      :loading="pageState.loading.value"
      :error="pageState.error.value"
      :loading-text="t('loadingEvaluationRuns')"
      @retry="load"
    />
    <section v-if="!pageState.error.value" class="atlas-grid atlas-grid--metrics evaluation-run-metrics">
      <article class="atlas-metric">
        <div class="atlas-kicker">{{ t("evaluateRuns") }}</div>
        <div class="atlas-value">{{ runSummary.total }}</div>
      </article>
      <article class="atlas-metric">
        <div class="atlas-kicker">{{ t("completed") }}</div>
        <div class="atlas-value">{{ runSummary.completed }}</div>
      </article>
      <article class="atlas-metric">
        <div class="atlas-kicker">{{ t("running") }}</div>
        <div class="atlas-value">{{ runSummary.running }}</div>
      </article>
      <article class="atlas-metric atlas-metric--risk">
        <div class="atlas-kicker">{{ t("failed") }}</div>
        <div class="atlas-value">{{ runSummary.failed }}</div>
      </article>
    </section>
    <el-card v-if="!pageState.error.value" shadow="never" class="evaluation-card">
      <template #header>
        <div class="evaluation-card__header">
          <span>{{ t("evaluateRuns") }}</span>
          <el-button type="primary" @click="$router.push('/admin/evaluate')">{{ t("newEvaluation") }}</el-button>
        </div>
      </template>
      <el-table :data="runs" stripe>
        <el-table-column :label="t('runId')" width="150">
          <template #default="{ row }">
            <span class="atlas-code" :title="row.run_id">{{ shortRunId(row.run_id) }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="status" :label="t('status')" width="120">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)">
              {{ statusText(row.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column :label="t('targetModelCount')" width="120">
          <template #default="{ row }">{{ targetCount(row) }}</template>
        </el-table-column>
        <el-table-column :label="t('mode')" min-width="170" show-overflow-tooltip>
          <template #default="{ row }">{{ modeLabel(row) }}</template>
        </el-table-column>
        <el-table-column :label="t('judge')" min-width="190" show-overflow-tooltip>
          <template #default="{ row }">{{ judgeLabel(row) }}</template>
        </el-table-column>
        <el-table-column :label="t('scope')" min-width="170" show-overflow-tooltip>
          <template #default="{ row }">{{ selectedScope(row) }}</template>
        </el-table-column>
        <el-table-column :label="t('resultCount')" width="100">
          <template #default="{ row }">{{ row.summary?.total_results ?? "-" }}</template>
        </el-table-column>
        <el-table-column :label="t('action')" width="170">
          <template #default="{ row }">
            <div class="evaluation-inline-actions">
              <el-button size="small" @click="$router.push(`/admin/evaluate/runs/${row.run_id}`)">{{ t("detail") }}</el-button>
              <el-button v-if="row.status === 'running' || row.status === 'queued'" size="small" plain @click="$router.push(`/admin/evaluate/runs/${row.run_id}/live`)">{{ t("running") }}</el-button>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" :label="t('createdAt')" min-width="160" show-overflow-tooltip />
        <el-table-column prop="completed_at" :label="t('completedAt')" min-width="160" show-overflow-tooltip />
      </el-table>
    </el-card>
  </div>
</template>
