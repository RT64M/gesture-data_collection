<script setup lang="ts">
import { onMounted, reactive, ref } from "vue";
import { ElMessage } from "element-plus/es/components/message/index";
import { api } from "@/api/client";
import { language, languageOptions, setLanguage, t } from "@/i18n";
import AdminStateBlock from "./AdminStateBlock.vue";
import { errorMessage, useAdminLoadState } from "./adminState";

const summary = ref({
  users: 0,
  screenshots: 0,
  records: 0,
  responses: 0,
});
const settingsVisible = ref(false);
const settingsSaving = ref(false);
const settings = ref<Record<string, any>>({});
const cloudflareStatus = ref<Record<string, any> | null>(null);
const cloudflareLoading = ref(false);
const cloudflareBusy = ref(false);
const dashboardState = useAdminLoadState();
const apiKeys = reactive({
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

async function loadDashboard() {
  await dashboardState.run(async () => {
    summary.value = await api("/api/admin/dashboard");
  }, t("dashboardLoadFailed"));
}

async function loadCloudflareStatus() {
  cloudflareLoading.value = true;
  try {
    cloudflareStatus.value = await api("/api/admin/cloudflare/status");
  } catch (error) {
    ElMessage.error(errorMessage(error, t("cloudflareStatusFailed")));
  } finally {
    cloudflareLoading.value = false;
  }
}

async function startCloudflare() {
  cloudflareBusy.value = true;
  try {
    cloudflareStatus.value = await api("/api/admin/cloudflare/start", { method: "POST" });
    ElMessage.success(t("cloudflareStarted"));
  } catch (error) {
    ElMessage.error(errorMessage(error, t("cloudflareStartFailed")));
  } finally {
    cloudflareBusy.value = false;
  }
}

async function stopCloudflare() {
  cloudflareBusy.value = true;
  try {
    cloudflareStatus.value = await api("/api/admin/cloudflare/stop", { method: "POST" });
    ElMessage.success(t("cloudflareStoppedMessage"));
  } catch (error) {
    ElMessage.error(errorMessage(error, t("cloudflareStopFailed")));
  } finally {
    cloudflareBusy.value = false;
  }
}

async function copyLink(value: string) {
  if (!value) return;
  try {
    await navigator.clipboard?.writeText(value);
    ElMessage.success(t("cloudflareCopied"));
  } catch {
    window.prompt(t("cloudflareCopied"), value);
  }
}

async function openSettings() {
  try {
    settings.value = await api("/api/admin/provider-settings");
    apiKeys.openai_api_key = "";
    apiKeys.gemini_api_key = "";
    apiKeys.google_gemini_api_key = "";
    apiKeys.google_gemini_base_url = "";
    apiKeys.openrouter_api_key = "";
    apiKeys.openrouter_base_url = "";
    apiKeys.qwen_api_key = "";
    apiKeys.deepseek_api_key = "";
    apiKeys.shared_api_key = "";
    settingsVisible.value = true;
  } catch (error) {
    ElMessage.error(errorMessage(error, t("providerSettingsLoadFailed")));
  }
}

async function saveSettings() {
  settingsSaving.value = true;
  try {
    settings.value = await api("/api/admin/provider-settings", {
      method: "PUT",
      body: JSON.stringify({
        openai_api_key: apiKeys.openai_api_key,
        gemini_api_key: apiKeys.gemini_api_key,
        google_gemini_api_key: apiKeys.google_gemini_api_key,
        google_gemini_base_url: apiKeys.google_gemini_base_url,
        openrouter_api_key: apiKeys.openrouter_api_key,
        openrouter_base_url: apiKeys.openrouter_base_url,
        qwen_api_key: apiKeys.qwen_api_key,
        deepseek_api_key: apiKeys.deepseek_api_key,
        shared_api_key: apiKeys.shared_api_key,
      }),
    });
    apiKeys.openai_api_key = "";
    apiKeys.gemini_api_key = "";
    apiKeys.google_gemini_api_key = "";
    apiKeys.google_gemini_base_url = "";
    apiKeys.openrouter_api_key = "";
    apiKeys.openrouter_base_url = "";
    apiKeys.qwen_api_key = "";
    apiKeys.deepseek_api_key = "";
    apiKeys.shared_api_key = "";
    ElMessage.success(t("providerSaved"));
  } catch (error) {
    ElMessage.error(errorMessage(error, t("providerSettingsSaveFailed")));
  } finally {
    settingsSaving.value = false;
  }
}

function changeLanguage(value: string | number) {
  setLanguage(value === "en" ? "en" : "zh");
}

onMounted(async () => {
  await loadDashboard();
  await loadCloudflareStatus();
});
</script>

<template>
  <div class="atlas-grid" style="gap: 24px;">
    <AdminStateBlock
      :loading="dashboardState.loading.value"
      :error="dashboardState.error.value"
      :loading-text="t('loadingDashboard')"
      @retry="loadDashboard"
    />
    <div style="display:flex; justify-content:flex-end; align-items:center; gap: 12px; flex-wrap: wrap;">
      <span class="atlas-subtle" style="font-size: 13px;">{{ t("language") }}</span>
      <el-segmented
        :model-value="language"
        :options="languageOptions"
        size="small"
        @update:model-value="changeLanguage"
      />
      <el-tooltip :content="t('providerSettings')" placement="left">
        <el-button circle :aria-label="t('providerSettings')" @click="openSettings">⚙</el-button>
      </el-tooltip>
    </div>
    <section class="atlas-grid atlas-grid--metrics">
      <article class="atlas-metric">
        <div class="atlas-kicker">{{ t("userSources") }}</div>
        <div class="atlas-value">{{ summary.users }}</div>
      </article>
      <article class="atlas-metric">
        <div class="atlas-kicker">{{ t("screenshotAssets") }}</div>
        <div class="atlas-value">{{ summary.screenshots }}</div>
      </article>
      <article class="atlas-metric">
        <div class="atlas-kicker">{{ t("recordsAdmin") }}</div>
        <div class="atlas-value">{{ summary.records }}</div>
      </article>
      <article class="atlas-metric">
        <div class="atlas-kicker">{{ t("questionnaireResponses") }}</div>
        <div class="atlas-value">{{ summary.responses }}</div>
      </article>
    </section>
    <el-card shadow="never" style="border-radius: 8px;">
      <template #header>
        <div style="display:flex; justify-content:space-between; align-items:center; gap: 12px; flex-wrap: wrap;">
          <span>{{ t("cloudflareTunnel") }}</span>
          <div style="display:flex; gap: 8px; flex-wrap: wrap;">
            <el-button size="small" :loading="cloudflareLoading" data-testid="cloudflare-refresh" @click="loadCloudflareStatus">{{ t("cloudflareRefresh") }}</el-button>
            <el-button
              size="small"
              type="primary"
              :disabled="cloudflareStatus?.running || !cloudflareStatus?.installed"
              :loading="cloudflareBusy"
              data-testid="cloudflare-start"
              @click="startCloudflare"
            >
              {{ t("cloudflareStart") }}
            </el-button>
            <el-button
              size="small"
              type="danger"
              plain
              :disabled="!cloudflareStatus?.can_stop"
              :loading="cloudflareBusy"
              data-testid="cloudflare-stop"
              @click="stopCloudflare"
            >
              {{ t("cloudflareStop") }}
            </el-button>
          </div>
        </div>
      </template>
      <div v-if="cloudflareStatus" class="cloudflare-panel">
        <div class="cloudflare-status-row">
          <el-tag :type="cloudflareStatus.installed ? 'success' : 'warning'">
            {{ cloudflareStatus.installed ? t("cloudflareInstalled") : t("cloudflareMissing") }}
          </el-tag>
          <el-tag :type="cloudflareStatus.running ? 'success' : 'info'">
            {{ cloudflareStatus.running ? t("cloudflareRunning") : t("cloudflareStopped") }}
          </el-tag>
          <el-tag v-if="cloudflareStatus.running" :type="cloudflareStatus.managed ? 'success' : 'warning'">
            {{ cloudflareStatus.managed ? t("cloudflareManaged") : t("cloudflareExternal") }}
          </el-tag>
        </div>
        <p v-if="!cloudflareStatus.installed" class="atlas-subtle">{{ t("cloudflareInstallHint") }}</p>
        <dl class="cloudflare-links">
          <div>
            <dt>{{ t("cloudflareLocalTarget") }}</dt>
            <dd>{{ cloudflareStatus.local_url || "-" }}</dd>
          </div>
          <div>
            <dt>{{ t("cloudflarePublicUrl") }}</dt>
            <dd>{{ cloudflareStatus.public_url || "-" }}</dd>
          </div>
          <div>
            <dt>{{ t("cloudflareCollectLink") }}</dt>
            <dd>
              <span>{{ cloudflareStatus.collect_url || "-" }}</span>
              <el-button
                v-if="cloudflareStatus.collect_url"
                size="small"
                text
                @click="copyLink(cloudflareStatus.collect_url)"
              >
                {{ t("cloudflareCopyCollect") }}
              </el-button>
            </dd>
          </div>
          <div>
            <dt>{{ t("cloudflareAdminLink") }}</dt>
            <dd>
              <span>{{ cloudflareStatus.admin_url || "-" }}</span>
              <el-button
                v-if="cloudflareStatus.admin_url"
                size="small"
                text
                @click="copyLink(cloudflareStatus.admin_url)"
              >
                {{ t("cloudflareCopyAdmin") }}
              </el-button>
            </dd>
          </div>
        </dl>
        <p v-if="cloudflareStatus.last_error" class="atlas-subtle">{{ cloudflareStatus.last_error }}</p>
      </div>
    </el-card>
    <el-dialog v-model="settingsVisible" :title="t('providerSettings')" width="520px">
      <el-form label-position="top">
        <el-form-item :label="t('sharedApiKey')">
          <el-input
            v-model="apiKeys.shared_api_key"
            type="password"
            show-password
            autocomplete="off"
            :placeholder="settings.providers?.shared?.is_configured ? t('configuredKeep') : 'MULTIMODAL_API_KEY'"
          />
        </el-form-item>
        <el-form-item :label="t('openaiApiKey')">
          <el-input
            v-model="apiKeys.openai_api_key"
            type="password"
            show-password
            autocomplete="off"
            :placeholder="settings.providers?.openai?.is_configured ? t('configuredKeep') : 'OPENAI_API_KEY'"
          />
        </el-form-item>
        <el-form-item :label="t('geminiApiKey')">
          <el-input
            v-model="apiKeys.gemini_api_key"
            type="password"
            show-password
            autocomplete="off"
            :placeholder="settings.providers?.gemini?.is_configured ? t('configuredKeep') : 'GEMINI_API_KEY'"
          />
        </el-form-item>
        <el-form-item :label="t('googleGeminiApiKey')">
          <el-input
            v-model="apiKeys.google_gemini_api_key"
            type="password"
            show-password
            autocomplete="off"
            :placeholder="settings.providers?.google_gemini?.is_configured ? t('configuredKeep') : 'GOOGLE_GEMINI_API_KEY'"
          />
        </el-form-item>
        <el-form-item :label="t('googleGeminiBaseUrl')">
          <el-input
            v-model="apiKeys.google_gemini_base_url"
            autocomplete="off"
            :placeholder="settings.providers?.google_gemini?.base_url || 'https://api.sharesai.xyz'"
          />
        </el-form-item>
        <el-form-item :label="t('openrouterApiKey')">
          <el-input
            v-model="apiKeys.openrouter_api_key"
            type="password"
            show-password
            autocomplete="off"
            :placeholder="settings.providers?.openrouter?.is_configured ? t('configuredKeep') : 'OPENROUTER_API_KEY'"
          />
        </el-form-item>
        <el-form-item :label="t('openrouterBaseUrl')">
          <el-input
            v-model="apiKeys.openrouter_base_url"
            autocomplete="off"
            :placeholder="settings.providers?.openrouter?.base_url || 'https://openrouter.ai/api/v1'"
          />
        </el-form-item>
        <el-form-item :label="t('qwenApiKey')">
          <el-input
            v-model="apiKeys.qwen_api_key"
            type="password"
            show-password
            autocomplete="off"
            :placeholder="settings.providers?.qwen?.is_configured ? t('configuredKeep') : 'QWEN_API_KEY'"
          />
        </el-form-item>
        <el-form-item :label="t('deepseekApiKey')">
          <el-input
            v-model="apiKeys.deepseek_api_key"
            type="password"
            show-password
            autocomplete="off"
            :placeholder="settings.providers?.deepseek?.is_configured ? t('configuredKeep') : 'DEEPSEEK_API_KEY'"
          />
        </el-form-item>
      </el-form>
      <div class="atlas-subtle" style="font-size: 13px;">
        {{ t("saveLocation") }}{{ settings.env_path || ".env" }}
      </div>
      <template #footer>
        <el-button @click="settingsVisible = false">{{ t("cancel") }}</el-button>
        <el-button type="primary" :loading="settingsSaving" @click="saveSettings">{{ t("save") }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.cloudflare-panel {
  display: grid;
  gap: 14px;
}

.cloudflare-status-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.cloudflare-links {
  display: grid;
  gap: 10px;
  margin: 0;
}

.cloudflare-links div {
  display: grid;
  grid-template-columns: minmax(120px, 180px) minmax(0, 1fr);
  gap: 12px;
  align-items: center;
}

.cloudflare-links dt {
  color: var(--atlas-muted);
  font-size: 13px;
}

.cloudflare-links dd {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  margin: 0;
  word-break: break-all;
}
</style>
