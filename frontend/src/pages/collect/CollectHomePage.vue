<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref } from "vue";
import { ElMessage } from "element-plus/es/components/message/index";
import { useRouter } from "vue-router";
import { api, saveCollectToken } from "@/api/client";
import { saveLocalSession } from "@/collect/localPackage";
import { language, languageOptions, setLanguage, t, type Language } from "@/i18n";

type CollectionConfig = {
  sampling_mode: string;
  target_count: number;
  coverage_target_users: number;
  upload_timing: string;
  allowed_representations: Array<"original_video" | "hand_crop_video" | "landmarks_json">;
  consent_text_zh: string;
  consent_text_en: string;
};

type CollectStartResponse = {
  confirm_user?: boolean;
  user_id?: string;
  display_name?: string;
  session_id?: string;
  access_token?: string;
  detail?: string;
};

type ConfirmUserResponse = {
  confirm_user: true;
  user_id: string;
  display_name?: string;
};

type StartedSessionResponse = {
  confirm_user?: false;
  session_id: string;
  user_id: string;
  access_token: string;
};

const router = useRouter();
const usernameRef = ref<HTMLInputElement | null>(null);
const collectConfig = ref<CollectionConfig>({
  sampling_mode: "coverage_gap",
  target_count: 10,
  coverage_target_users: 5,
  upload_timing: "final_review",
  allowed_representations: ["original_video", "hand_crop_video", "landmarks_json"],
  consent_text_zh: "我了解本流程会录制约 4 秒手部视频。请根据每张界面截图，用自然手势表达你想完成的具体电脑操作；采集结束后需要完整填写必填问卷。数据会优先上传到研究服务器，同时保存在本机浏览器缓存中，并可导出 zip 备份交给研究员。",
  consent_text_en: "I understand this flow records about 4 seconds of hand video. For each interface screenshot, I should naturally gesture the concrete computer action I intend to perform, and complete the required questionnaire at the end. Data is uploaded to the research server when possible, kept in browser cache, and can be exported as a zip backup for the researcher.",
});
const form = reactive({
  username: "",
  consent_accepted: false,
});
const fieldError = ref("");
const isStarting = ref(false);
const existingUser = reactive({
  needsConfirmation: false,
  user_id: "",
  display_name: "",
});
const trimmedUsername = computed(() => form.username.trim());
const canStart = computed(() => Boolean(trimmedUsername.value && form.consent_accepted));
const copy = computed(() => {
  return {
    eyebrow: t("participantEntry"),
    title: t("gestureDataCollection"),
    subtitle: t("collectEntrySubtitle"),
    languageLabel: t("language"),
    usernameLabel: t("username"),
    usernamePlaceholder: t("usernamePlaceholder"),
    usernameHelper: t("usernameHelper"),
    consentLabel: t("collectionConsent"),
    defaultConsent: language.value === "en" ? (collectConfig.value.consent_text_en || t("defaultConsentEn")) : collectConfig.value.consent_text_zh,
    start: t("startCollection"),
    reuseTitle: t("reuseUser"),
    reuseMessage: t("reuseUserMessage"),
    confirmReuse: t("confirmReuse"),
    reenter: t("reenter"),
    emptyName: t("usernameRequired"),
    missingConsent: t("consentRequired"),
    steps: [t("chooseLanguageStep"), t("enterUsernameStep"), t("recordGesturesStep")],
    briefs: [
      { title: t("projectBriefTitle"), body: t("projectBriefBody") },
      { title: t("gestureBriefTitle"), body: t("gestureBriefBody") },
      { title: t("questionnaireBriefTitle"), body: t("questionnaireBriefBody") },
    ],
    readinessTitle: t("participantReadiness"),
    signals: [
      { title: t("aboutThreeSecondsEach"), body: t("aboutThreeSecondsEachCopy") },
      { title: t("localBackup"), body: t("localBackupCopy") },
      { title: t("researchUse"), body: t("researchUseCopy") },
      { title: t("startAfterConsent"), body: t("startAfterConsentCopy") },
    ],
  };
});

async function loadConfig() {
  try {
    collectConfig.value = await api<CollectionConfig>("/api/collect/config");
  } catch (error) {
    console.warn(error);
  }
}

function currentConsent() {
  return {
    accepted: true,
    accepted_at: new Date().toISOString(),
  };
}

function changeLanguage(value: string | number) {
  setLanguage(value === "en" ? "en" : "zh");
  fieldError.value = "";
}

function validateStart() {
  if (!trimmedUsername.value) {
    fieldError.value = copy.value.emptyName;
    ElMessage.warning(copy.value.emptyName);
    void focusUsername();
    return false;
  }
  if (!form.consent_accepted) {
    fieldError.value = copy.value.missingConsent;
    ElMessage.warning(copy.value.missingConsent);
    return false;
  }
  fieldError.value = "";
  return true;
}

async function focusUsername() {
  await nextTick();
  usernameRef.value?.focus();
}

async function startCollection() {
  if (!validateStart()) {
    return;
  }
  if (isStarting.value) {
    return;
  }
  isStarting.value = true;
  const lockedLanguage = language.value;
  const consent = currentConsent();
  try {
    const response = await fetch("/api/collect/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: trimmedUsername.value,
        sampling_mode: collectConfig.value.sampling_mode,
        target_count: String(collectConfig.value.target_count),
        consent_accepted: true,
      }),
    });
    const payload = await readCollectStartResponse(response);
    if (!payload) {
      return;
    }
    if (payload.confirm_user === true) {
      existingUser.needsConfirmation = true;
      existingUser.user_id = payload.user_id;
      existingUser.display_name = payload.display_name || trimmedUsername.value;
      return;
    }
    await persistAndEnterSession(payload.session_id, payload.user_id, payload.access_token, trimmedUsername.value, consent, lockedLanguage);
  } finally {
    isStarting.value = false;
  }
}

async function confirmReuse() {
  if (!form.consent_accepted) {
    fieldError.value = copy.value.missingConsent;
    ElMessage.warning(copy.value.missingConsent);
    return;
  }
  if (isStarting.value) {
    return;
  }
  isStarting.value = true;
  const lockedLanguage = language.value;
  const consent = currentConsent();
  try {
    const response = await fetch("/api/collect/confirm-user", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        user_id: existingUser.user_id,
        sampling_mode: collectConfig.value.sampling_mode,
        target_count: String(collectConfig.value.target_count),
        consent_accepted: true,
      }),
    });
    const payload = await readCollectStartResponse(response);
    if (!payload) {
      return;
    }
    if (payload.confirm_user === true) {
      ElMessage.error(t("startCollectionFailed"));
      return;
    }
    await persistAndEnterSession(payload.session_id, payload.user_id, payload.access_token, existingUser.display_name, consent, lockedLanguage);
  } finally {
    isStarting.value = false;
  }
}

async function readCollectStartResponse(response: Response): Promise<ConfirmUserResponse | StartedSessionResponse | null> {
  let payload: CollectStartResponse = {};
  try {
    payload = await response.json();
  } catch {
    payload = {};
  }
  if (!response.ok) {
    ElMessage.error(collectionStartErrorMessage(payload.detail));
    return null;
  }
  if (payload.confirm_user && payload.user_id) {
    return {
      confirm_user: true,
      user_id: payload.user_id,
      display_name: payload.display_name,
    };
  }
  if (!payload.session_id || !payload.user_id || !payload.access_token) {
    ElMessage.error(t("startCollectionFailed"));
    return null;
  }
  return {
    confirm_user: false,
    session_id: payload.session_id,
    user_id: payload.user_id,
    access_token: payload.access_token,
  };
}

function collectionStartErrorMessage(detail: string | undefined) {
  if (detail === "no screenshots available for collection") {
    return t("noCollectableScreenshots");
  }
  return t("startCollectionFailed");
}

async function persistAndEnterSession(
  sessionId: string,
  userId: string,
  accessToken: string,
  displayName: string,
  consent: { accepted: boolean; accepted_at: string },
  lockedLanguage: Language,
) {
  saveCollectToken(sessionId, accessToken);
  try {
    await saveLocalSession({
      session_id: sessionId,
      user_id: userId,
      display_name: displayName,
      sampling_mode: collectConfig.value.sampling_mode,
      target_count: collectConfig.value.target_count,
      upload_timing: collectConfig.value.upload_timing,
      allowed_representations: collectConfig.value.allowed_representations,
      language: lockedLanguage,
      consent,
      created_at: new Date().toISOString(),
    });
  } catch (error) {
    console.warn(error);
  }
  await router.push(`/collect/session/${sessionId}`);
}

function cancelReuse() {
  existingUser.needsConfirmation = false;
  existingUser.user_id = "";
  existingUser.display_name = "";
  void focusUsername();
}

onMounted(async () => {
  await loadConfig();
  await focusUsername();
});
</script>

<template>
  <section class="collect-entry">
    <div class="collect-entry__intro">
      <div class="atlas-kicker">{{ copy.eyebrow }}</div>
      <h1 class="atlas-heading">{{ copy.title }}</h1>
      <p class="collect-entry__subtitle">{{ copy.subtitle }}</p>
      <div class="collect-entry__steps">
        <span v-for="step in copy.steps" :key="step">{{ step }}</span>
      </div>
      <div class="collect-entry__briefs" aria-label="collection guidance">
        <article v-for="brief in copy.briefs" :key="brief.title" class="collect-entry__brief">
          <strong>{{ brief.title }}</strong>
          <p>{{ brief.body }}</p>
        </article>
      </div>
      <div class="collect-entry__readiness" aria-labelledby="collect-readiness-title">
        <div id="collect-readiness-title" class="collect-entry__readiness-title">{{ copy.readinessTitle }}</div>
        <div class="collect-entry__signals">
          <article v-for="signal in copy.signals" :key="signal.title" class="collect-entry__signal">
            <strong>{{ signal.title }}</strong>
            <span>{{ signal.body }}</span>
          </article>
        </div>
      </div>
    </div>

    <div class="collect-entry__panel">
      <div class="collect-entry__language">
        <span>{{ copy.languageLabel }}</span>
        <el-segmented :model-value="language" :options="languageOptions" size="large" @update:model-value="changeLanguage" />
      </div>

      <el-alert
        v-if="existingUser.needsConfirmation"
        type="warning"
        show-icon
        :closable="false"
      >
        <template #title>{{ copy.reuseTitle }} {{ existingUser.display_name }}</template>
        <p class="collect-entry__reuse">{{ copy.reuseMessage }}</p>
        <div class="collect-entry__reuse-actions">
          <el-button size="small" type="primary" @click="confirmReuse">{{ copy.confirmReuse }}</el-button>
          <el-button size="small" @click="cancelReuse">{{ copy.reenter }}</el-button>
        </div>
      </el-alert>

      <el-form label-position="top" @submit.prevent>
        <el-form-item :label="copy.usernameLabel" :error="fieldError && !trimmedUsername ? fieldError : ''">
          <el-input
            ref="usernameRef"
            v-model="form.username"
            clearable
            size="large"
            :placeholder="copy.usernamePlaceholder"
            autocomplete="name"
            @keyup.enter="startCollection"
          />
          <p class="collect-entry__field-help">{{ copy.usernameHelper }}</p>
        </el-form-item>
        <el-form-item :label="copy.consentLabel" :error="fieldError && trimmedUsername && !form.consent_accepted ? fieldError : ''">
          <el-checkbox v-model="form.consent_accepted" class="collect-entry__consent">
            {{ copy.defaultConsent }}
          </el-checkbox>
        </el-form-item>
        <el-button class="collect-entry__start" type="primary" size="large" :disabled="!canStart || isStarting" :loading="isStarting" @click="startCollection">
          {{ copy.start }}
        </el-button>
      </el-form>
    </div>
  </section>
</template>

<style scoped>
.collect-entry {
  min-height: calc(100vh - 40px);
  display: grid;
  grid-template-columns: minmax(320px, 560px);
  justify-content: center;
  gap: 18px;
  align-items: center;
}

.collect-entry__intro {
  padding: 28px 0 0;
  text-align: center;
}

.collect-entry__intro .atlas-heading {
  font-size: 42px;
  line-height: 1.02;
  margin: 10px 0 12px;
}

.collect-entry__subtitle {
  max-width: 560px;
  margin: 0;
  color: var(--atlas-muted);
  font-size: 15px;
  line-height: 1.65;
}

.collect-entry__steps {
  display: flex;
  justify-content: center;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 18px;
}

.collect-entry__steps span {
  border: 1px solid var(--atlas-line);
  border-radius: 8px;
  padding: 8px 14px;
  color: var(--atlas-ink);
  background: #fffdf8;
  font-size: 13px;
}

.collect-entry__briefs {
  display: grid;
  gap: 10px;
  margin-top: 18px;
  text-align: left;
}

.collect-entry__brief {
  border: 1px solid var(--atlas-line);
  border-radius: 8px;
  padding: 12px 14px;
  background: #fffdf8;
}

.collect-entry__brief strong {
  display: block;
  color: var(--atlas-ink);
  font-size: 13px;
  margin-bottom: 5px;
}

.collect-entry__brief p {
  margin: 0;
  color: var(--atlas-muted);
  font-size: 12px;
  line-height: 1.55;
}

.collect-entry__readiness {
  margin-top: 18px;
  border: 1px solid var(--atlas-line);
  border-radius: 8px;
  background: #fffdf8;
  padding: 14px;
  text-align: left;
}

.collect-entry__readiness-title {
  color: var(--atlas-muted);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0;
  margin-bottom: 10px;
}

.collect-entry__signals {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

.collect-entry__signal {
  min-width: 0;
  display: grid;
  gap: 4px;
}

.collect-entry__signal strong {
  color: var(--atlas-ink);
  font-size: 13px;
}

.collect-entry__signal span {
  color: var(--atlas-muted);
  font-size: 12px;
  line-height: 1.5;
}

.collect-entry__panel {
  display: grid;
  gap: 18px;
  border: 1px solid var(--atlas-line);
  border-radius: 8px;
  padding: 26px;
  background: #fffdf8;
  box-shadow: 0 18px 44px rgba(51, 43, 34, 0.08);
}

.collect-entry__language {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  color: var(--atlas-muted);
  font-size: 13px;
}

.collect-entry__panel :deep(.el-form-item) {
  margin-bottom: 18px;
}

.collect-entry__field-help {
  margin: 6px 0 0;
  color: var(--atlas-muted);
  font-size: 12px;
  line-height: 1.45;
}

.collect-entry__consent {
  align-items: flex-start;
  height: auto;
  white-space: normal;
  line-height: 1.6;
}

.collect-entry__consent :deep(.el-checkbox__label) {
  min-width: 0;
  white-space: normal;
  line-height: 1.6;
}

.collect-entry__start {
  width: 100%;
  margin-top: 2px;
}

.collect-entry__reuse {
  margin: 8px 0 0;
}

.collect-entry__reuse-actions {
  display: flex;
  gap: 8px;
  margin-top: 10px;
}

@media (max-width: 860px) {
  .collect-entry {
    grid-template-columns: 1fr;
    align-items: start;
    padding-top: 14px;
  }

  .collect-entry__intro {
    padding: 0;
  }

  .collect-entry__intro .atlas-heading {
    font-size: 40px;
  }

  .collect-entry__signals {
    grid-template-columns: 1fr;
  }
}
</style>
