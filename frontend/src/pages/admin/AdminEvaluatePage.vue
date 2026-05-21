<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { ElMessage } from "element-plus/es/components/message/index";
import { api } from "@/api/client";
import { t } from "@/i18n";
import AdminStateBlock from "./AdminStateBlock.vue";
import AdminScreenshotThumb from "./AdminScreenshotThumb.vue";
import { errorMessage, useAdminLoadState } from "./adminState";

type Screenshot = Record<string, any>;
type Target = { provider: string; model: string };
type ProviderConfig = {
  hosted?: Record<string, unknown>;
  defaultEvaluationTargets?: Target[];
  defaultEvaluationJudge?: Target;
  providerDisplay?: Record<string, ProviderDisplay>;
};
type ProviderDisplay = {
  label?: string;
  api_key_env?: string;
  base_url?: string;
};
type ProviderSettings = Record<string, any>;
type ProviderField = {
  key: keyof typeof providerSettingsDraft;
  baseKey?: keyof typeof providerSettingsDraft;
  labelKey: string;
  baseLabelKey?: string;
  placeholder: string;
  basePlaceholder?: string;
};

const router = useRouter();
const screenshots = ref<Screenshot[]>([]);
const selected = ref<Screenshot[]>([]);
const creating = ref(false);
const screenshotQuery = ref("");

const fallbackProviderOptions = ["mock", "gpt", "gemini", "qwen", "deepseek", "ollama"];
const fallbackEvaluationTargets: Target[] = [{ provider: "mock", model: "mock-vlm" }];
const defaultOpenRouterEvaluationTargets: Target[] = [
  { provider: "qwen", model: "qwen3.5-flash" },
  { provider: "qwen", model: "qwen3.5-plus" },
  { provider: "qwen", model: "qwen3-vl-8b-instruct" },
  { provider: "gemini", model: "gemma-4-26b-a4b-it" },
  { provider: "gemini", model: "gemini-3.1-pro-preview" },
  { provider: "gemini", model: "gemini-3-flash-preview" },
];
const providerOptions = ref<string[]>(fallbackProviderOptions);
const providerDisplay = ref<Record<string, ProviderDisplay>>({});
const providerSettingsVisible = ref(false);
const providerSettingsSaving = ref(false);
const providerSettings = ref<ProviderSettings>({});
const selectedProviderForSettings = ref("");
const providerSettingsDraft = reactive({
  openai_api_key: "",
  gemini_api_key: "",
  google_gemini_api_key: "",
  google_gemini_base_url: "",
  openrouter_api_key: "",
  openrouter_base_url: "",
  qwen_api_key: "",
  deepseek_api_key: "",
  shared_api_key: "",
});
const modeOptions = [
  { label: "single", value: "single" },
  { label: "two_stage", value: "two_stage" },
  { label: "video_only", value: "video_only" },
  { label: "openrouter_only", value: "openrouter_only" },
];

const targetDraft = reactive<Target>({ provider: fallbackEvaluationTargets[0].provider, model: fallbackEvaluationTargets[0].model });
const targets = ref<Target[]>(fallbackEvaluationTargets.map((target) => ({ ...target })));
const defaultEvaluationTargets = ref<Target[]>(defaultOpenRouterEvaluationTargets.map((target) => ({ ...target })));
const modes = ref<string[]>(["single", "two_stage"]);
const previousModes = ref<string[]>([...modes.value]);

const fallbackJudge: Target = { provider: "deepseek", model: "deepseek-v4-pro" };
const judge = reactive({ ...fallbackJudge });
const targetModels = ref<string[]>([]);
const judgeModels = ref<string[]>([]);
const pageState = useAdminLoadState();
const targetProviderChoices = computed(() =>
  providerOptions.value.map((provider) => ({ label: providerLabel(provider), value: provider })),
);
const providerCards = computed(() => {
  const providers = providerOptions.value.filter((provider) => provider !== "mock" && provider !== "ollama");
  const extras = Object.keys(providerDisplay.value).filter((provider) => provider === "google_gemini" && !providers.includes(provider));
  return [...providers, ...extras].map((provider) => {
    const meta = providerDisplay.value[provider] || {};
    return {
      provider,
      label: meta.label || provider,
      apiKeyEnv: meta.api_key_env || "",
      baseUrl: meta.base_url || "",
    };
  });
});
const providerSettingFields: Record<string, ProviderField> = {
  shared: { key: "shared_api_key", labelKey: "sharedApiKey", placeholder: "MULTIMODAL_API_KEY" },
  gpt: { key: "openai_api_key", labelKey: "openaiApiKey", placeholder: "OPENAI_API_KEY" },
  openai: { key: "openai_api_key", labelKey: "openaiApiKey", placeholder: "OPENAI_API_KEY" },
  gemini: { key: "gemini_api_key", labelKey: "geminiApiKey", placeholder: "GEMINI_API_KEY" },
  google_gemini: {
    key: "google_gemini_api_key",
    baseKey: "google_gemini_base_url",
    labelKey: "googleGeminiApiKey",
    baseLabelKey: "googleGeminiBaseUrl",
    placeholder: "GOOGLE_GEMINI_API_KEY",
    basePlaceholder: "https://api.sharesai.xyz",
  },
  openrouter: {
    key: "openrouter_api_key",
    baseKey: "openrouter_base_url",
    labelKey: "openrouterApiKey",
    baseLabelKey: "openrouterBaseUrl",
    placeholder: "OPENROUTER_API_KEY",
    basePlaceholder: "https://openrouter.ai/api/v1",
  },
  qwen: { key: "qwen_api_key", labelKey: "qwenApiKey", placeholder: "QWEN_API_KEY" },
  deepseek: { key: "deepseek_api_key", labelKey: "deepseekApiKey", placeholder: "DEEPSEEK_API_KEY" },
};
const activeProviderField = computed(() => providerSettingFields[selectedProviderForSettings.value]);

const selectedRecordCount = computed(() =>
  selected.value.reduce((sum, item) => sum + Number(item.record_count || 0), 0),
);

const filteredScreenshots = computed(() => {
  const query = screenshotQuery.value.trim().toLowerCase();
  if (!query) return screenshots.value;
  return screenshots.value.filter((item) =>
    [item.screenshot_id, item.system_os, item.screen_source, item.core_intent, item.notes]
      .map((value) => String(value || "").toLowerCase())
      .some((value) => value.includes(query)),
  );
});

const canStart = computed(
  () => selected.value.length > 0 && selectedRecordCount.value > 0 && targets.value.length > 0 && modes.value.length > 0,
);

async function loadScreenshots() {
  await pageState.run(async () => {
    screenshots.value = await api<Screenshot[]>("/api/admin/screenshots");
  }, t("screenshotListLoadFailed"));
}

async function loadModels(provider: string, store: { value: string[] }) {
  try {
    const data = await api<{ models: string[] }>(`/api/evaluate/models?provider=${provider}`);
    store.value = data.models || [];
  } catch {
    store.value = [];
  }
}

async function loadProviderConfig() {
  try {
    const config = await api<ProviderConfig>("/api/evaluate/provider-config");
    const hostedProviders = Object.keys(config.hosted || {});
    providerOptions.value = ["mock", ...hostedProviders, "ollama"].filter((item, index, all) => item && !all.includes(item, index + 1));
    providerDisplay.value = config.providerDisplay || {};
    const defaults = sanitizeTargets(config.defaultEvaluationTargets);
    if (defaults.length) {
      defaultEvaluationTargets.value = defaults;
      targets.value = defaults;
      targetDraft.provider = defaults[0].provider;
      targetDraft.model = defaults[0].model;
    }
    const defaultJudge = sanitizeTargets([config.defaultEvaluationJudge])[0];
    if (defaultJudge) {
      judge.provider = defaultJudge.provider;
      judge.model = defaultJudge.model;
    }
  } catch (error) {
    ElMessage.warning(errorMessage(error, t("loadDefaultModelsFailed")));
  }
}

function providerLabel(provider: string) {
  return providerDisplay.value[provider]?.label || provider;
}

function resetProviderSettingsDraft() {
  providerSettingsDraft.openai_api_key = "";
  providerSettingsDraft.gemini_api_key = "";
  providerSettingsDraft.google_gemini_api_key = "";
  providerSettingsDraft.google_gemini_base_url = "";
  providerSettingsDraft.openrouter_api_key = "";
  providerSettingsDraft.openrouter_base_url = "";
  providerSettingsDraft.qwen_api_key = "";
  providerSettingsDraft.deepseek_api_key = "";
  providerSettingsDraft.shared_api_key = "";
}

async function openProviderSettings(provider: string) {
  const settingsProvider = provider === "gpt" ? "openai" : provider;
  if (!providerSettingFields[settingsProvider]) return;
  try {
    providerSettings.value = await api<ProviderSettings>("/api/admin/provider-settings");
    resetProviderSettingsDraft();
    selectedProviderForSettings.value = settingsProvider;
    providerSettingsVisible.value = true;
  } catch (error) {
    ElMessage.error(errorMessage(error, t("providerSettingsLoadFailed")));
  }
}

async function saveProviderSettings() {
  providerSettingsSaving.value = true;
  try {
    providerSettings.value = await api<ProviderSettings>("/api/admin/provider-settings", {
      method: "PUT",
      body: JSON.stringify({ ...providerSettingsDraft }),
    });
    resetProviderSettingsDraft();
    providerSettingsVisible.value = false;
    await loadProviderConfig();
    ElMessage.success(t("providerSaved"));
  } catch (error) {
    ElMessage.error(errorMessage(error, t("providerSettingsSaveFailed")));
  } finally {
    providerSettingsSaving.value = false;
  }
}

function addTarget() {
  const provider = targetDraft.provider.trim() || "mock";
  const model = targetDraft.model.trim();
  if (!model) {
    ElMessage.error(t("inputTargetModel"));
    return;
  }
  if (targets.value.some((item) => item.provider === provider && item.model === model)) {
    ElMessage.warning(t("targetExists"));
    return;
  }
  targets.value.push({ provider, model });
}

function removeTarget(index: number) {
  targets.value.splice(index, 1);
}

function sanitizeTargets(value: unknown): Target[] {
  if (!Array.isArray(value)) return [];
  const seen = new Set<string>();
  const output: Target[] = [];
  for (const item of value) {
    if (!item || typeof item !== "object") continue;
    const provider = String((item as Target).provider || "").trim();
    const model = String((item as Target).model || "").trim();
    const key = `${provider}:${model}`;
    if (!provider || !model || seen.has(key)) continue;
    seen.add(key);
    output.push({ provider, model });
  }
  return output;
}

function countText(
  key: "selectedScreenshotsCount" | "gestureRecordsCount" | "targetModelsCount" | "modesCount" | "visibleScreenshotsCount",
  value: number,
) {
  return t(key).replace("{count}", String(value));
}

function onModesChange(value: string[]) {
  const next = Array.isArray(value) ? [...value] : [];
  const hadOpenRouterOnly = previousModes.value.includes("openrouter_only");
  if (next.includes("openrouter_only") && !hadOpenRouterOnly) {
    modes.value = ["openrouter_only"];
  } else if (next.includes("openrouter_only") && next.length > 1) {
    modes.value = next.filter((item) => item !== "openrouter_only");
  } else {
    modes.value = next;
  }
  previousModes.value = [...modes.value];
}

async function startEvaluation() {
  if (!canStart.value) return;
  const selectedModes = modes.value.includes("openrouter_only") ? ["openrouter_only"] : modes.value;
  const selectedTargets = selectedModes.includes("openrouter_only") ? defaultOpenRouterEvaluationTargets : targets.value;
  creating.value = true;
  try {
    const run = await api<Record<string, any>>("/api/evaluate/runs", {
      method: "POST",
      body: JSON.stringify({
        targets: selectedTargets,
        modes: selectedModes,
        judge_provider: judge.provider,
        judge_model: judge.model,
        screenshot_ids: selected.value.map((item) => item.screenshot_id),
      }),
    });
    ElMessage.success(`${t("evalCreated")}${run.run_id}`);
    await router.push(`/admin/evaluate/runs/${run.run_id}/live`);
  } catch (error) {
    ElMessage.error(errorMessage(error, t("evaluationCreateFailed")));
  } finally {
    creating.value = false;
  }
}

watch(
  () => targetDraft.provider,
  (value) => {
    void loadModels(value, targetModels);
  },
  { immediate: true },
);

watch(
  () => judge.provider,
  (value) => {
    void loadModels(value, judgeModels);
  },
  { immediate: true },
);

onMounted(() => {
  void loadProviderConfig();
  void loadScreenshots();
});
</script>

<template>
  <div class="evaluation-page">
    <AdminStateBlock
      :loading="pageState.loading.value"
      :error="pageState.error.value"
      :loading-text="t('loadingEvaluationData')"
      @retry="loadScreenshots"
    />

    <section class="evaluation-action-bar" data-testid="evaluation-action-bar">
      <div class="evaluation-action-bar__summary">
        <el-tag type="info">{{ countText("selectedScreenshotsCount", selected.length) }}</el-tag>
        <el-tag type="success">{{ countText("gestureRecordsCount", selectedRecordCount) }}</el-tag>
        <el-tag>{{ countText("targetModelsCount", targets.length) }}</el-tag>
        <el-tag>{{ countText("modesCount", modes.length) }}</el-tag>
      </div>
      <el-button
        data-testid="start-evaluation"
        type="primary"
        :loading="creating"
        :disabled="!canStart"
        @click="startEvaluation"
      >
        {{ t("startEvaluation") }}
      </el-button>
    </section>

    <el-card shadow="never" class="evaluation-card">
      <template #header>
        <div class="evaluation-card__header">
          <span>{{ t("evaluate") }}</span>
          <el-button @click="$router.push('/admin/evaluate/runs')">{{ t("viewAllRuns") }}</el-button>
        </div>
      </template>
      <el-alert
        type="info"
        :closable="false"
        show-icon
        class="evaluation-note"
        :title="t('defaultEvalTargetsNote')"
      />
      <div class="evaluation-provider-grid" data-testid="provider-display-grid">
        <article v-for="provider in providerCards" :key="provider.provider" class="evaluation-provider-card">
          <button
            type="button"
            class="evaluation-provider-card__button"
            :data-testid="`provider-config-${provider.provider}`"
            @click="openProviderSettings(provider.provider)"
          >
            <span class="evaluation-provider-card__title">{{ provider.label }}</span>
            <span class="evaluation-provider-card__edit">{{ t("editProviderKey") }}</span>
          </button>
          <div class="evaluation-provider-card__meta">{{ provider.apiKeyEnv || "-" }}</div>
          <div class="evaluation-provider-card__url">{{ provider.baseUrl || "-" }}</div>
        </article>
      </div>

      <div class="evaluation-config-split">
        <section class="evaluation-config-section">
          <div class="evaluation-section-title">{{ t("globalEvalConfig") }}</div>
          <el-form label-position="top">
            <div class="evaluation-field-grid evaluation-field-grid--global">
              <el-form-item :label="t('judgeProvider')">
                <el-select v-model="judge.provider">
                  <el-option v-for="provider in providerOptions" :key="provider" :label="provider" :value="provider" />
                </el-select>
              </el-form-item>
              <el-form-item :label="t('judgeModel')">
                <el-select v-model="judge.model" filterable allow-create default-first-option>
                  <el-option v-for="model in judgeModels" :key="model" :label="model" :value="model" />
                </el-select>
              </el-form-item>
              <el-form-item :label="t('evaluationMode')">
                <el-checkbox-group v-model="modes" class="admin-choice-row" size="small" @change="onModesChange">
                  <el-checkbox-button v-for="mode in modeOptions" :key="mode.value" :value="mode.value">
                    {{ mode.label }}
                  </el-checkbox-button>
                </el-checkbox-group>
              </el-form-item>
            </div>
          </el-form>
        </section>

        <section class="evaluation-config-section">
          <div class="evaluation-section-title">{{ t("targetModels") }}</div>
          <el-form label-position="top">
            <div class="evaluation-field-grid evaluation-field-grid--target">
              <el-form-item :label="t('targetProvider')">
                <el-select v-model="targetDraft.provider" data-testid="target-provider-select" filterable>
                  <el-option v-for="provider in targetProviderChoices" :key="provider.value" :label="provider.label" :value="provider.value" />
                </el-select>
              </el-form-item>
              <el-form-item :label="t('targetModel')">
                <el-select v-model="targetDraft.model" filterable allow-create default-first-option>
                  <el-option v-for="model in targetModels" :key="model" :label="model" :value="model" />
                </el-select>
              </el-form-item>
              <el-form-item :label="t('targetList')">
                <div class="evaluation-inline-actions">
                  <el-button type="primary" plain @click="addTarget">{{ t("add") }}</el-button>
                  <el-tag type="info">{{ countText("targetModelsCount", targets.length) }}</el-tag>
                </div>
              </el-form-item>
            </div>
          </el-form>
          <el-table :data="targets" stripe size="small" class="evaluation-target-table">
            <el-table-column prop="provider" :label="t('provider')" width="140" />
            <el-table-column prop="model" :label="t('model')" min-width="200" show-overflow-tooltip />
            <el-table-column :label="t('action')" width="110">
              <template #default="{ $index }">
                <el-button size="small" type="danger" plain @click="removeTarget($index)">{{ t("delete") }}</el-button>
              </template>
            </el-table-column>
          </el-table>
        </section>
      </div>
    </el-card>

    <el-card shadow="never" class="evaluation-card">
      <template #header>
        <div class="evaluation-card__header">
          <span>{{ t("chooseScreenshots") }}</span>
          <div class="evaluation-card__header-tags">
            <el-tag>{{ countText("selectedScreenshotsCount", selected.length) }}</el-tag>
            <el-tag type="success">{{ countText("gestureRecordsCount", selectedRecordCount) }}</el-tag>
          </div>
        </div>
      </template>
      <div class="evaluation-screenshot-toolbar">
        <el-input
          v-model="screenshotQuery"
          data-testid="screenshot-filter"
          :placeholder="t('evaluationScreenshotSearch')"
          clearable
        />
        <span class="atlas-subtle">{{ countText("visibleScreenshotsCount", filteredScreenshots.length) }}</span>
      </div>
      <div class="evaluation-preview-strip">
        <AdminScreenshotThumb
          v-for="item in filteredScreenshots.slice(0, 12)"
          :key="item.screenshot_id"
          :screenshot-id="item.screenshot_id"
          compact
        />
      </div>
      <el-table :data="filteredScreenshots" stripe @selection-change="(rows: Screenshot[]) => (selected = rows)">
        <el-table-column type="selection" width="48" />
        <el-table-column :label="t('screenshot')" width="170">
          <template #default="{ row }">
            <AdminScreenshotThumb :screenshot-id="row.screenshot_id" />
          </template>
        </el-table-column>
        <el-table-column prop="screenshot_id" :label="t('screenshotId')" min-width="190" show-overflow-tooltip />
        <el-table-column prop="system_os" :label="t('system')" width="100" />
        <el-table-column prop="screen_source" :label="t('source')" width="130" show-overflow-tooltip />
        <el-table-column prop="record_count" :label="t('gestureCount')" width="100" />
      </el-table>
    </el-card>

    <el-dialog
      v-model="providerSettingsVisible"
      :title="`${t('providerSettings')} · ${providerLabel(selectedProviderForSettings)}`"
      width="520px"
    >
      <el-form v-if="activeProviderField" label-position="top">
        <el-form-item :label="t(activeProviderField.labelKey)">
          <el-input
            v-model="providerSettingsDraft[activeProviderField.key]"
            :data-testid="`provider-key-${String(activeProviderField.key)}`"
            type="password"
            show-password
            autocomplete="off"
            :placeholder="providerSettings.providers?.[selectedProviderForSettings]?.is_configured ? t('configuredKeep') : activeProviderField.placeholder"
          />
        </el-form-item>
        <el-form-item v-if="activeProviderField.baseKey && activeProviderField.baseLabelKey" :label="t(activeProviderField.baseLabelKey)">
          <el-input
            v-model="providerSettingsDraft[activeProviderField.baseKey]"
            :data-testid="`provider-base-${String(activeProviderField.baseKey)}`"
            autocomplete="off"
            :placeholder="providerSettings.providers?.[selectedProviderForSettings]?.base_url || activeProviderField.basePlaceholder || ''"
          />
        </el-form-item>
      </el-form>
      <div class="atlas-subtle" style="font-size: 13px;">
        {{ t("saveLocation") }}{{ providerSettings.env_path || ".env" }}
      </div>
      <template #footer>
        <el-button @click="providerSettingsVisible = false">{{ t("cancel") }}</el-button>
        <el-button data-testid="provider-settings-save" type="primary" :loading="providerSettingsSaving" @click="saveProviderSettings">{{ t("save") }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>
