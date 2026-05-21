<script setup lang="ts">
import { onMounted, reactive, ref } from "vue";
import { ElMessage } from "element-plus/es/components/message/index";
import { useRoute, useRouter } from "vue-router";
import { api, collectTokenHeader } from "@/api/client";
import { getLocalSession, saveLocalQuestionnaire, saveLocalSession } from "@/collect/localPackage";
import { localizedOptionLabel, localizedQuestionLabel } from "@/collect/questionnaireLanguage";
import { applySessionLanguage } from "@/collect/sessionLanguage";
import { language, t } from "@/i18n";

const route = useRoute();
const router = useRouter();
const template = ref<Record<string, any> | null>(null);
const form = reactive<Record<string, unknown>>({});
const loading = ref(true);
const submitting = ref(false);

onMounted(async () => {
  const sessionId = String(route.query.session || "");
  await applySessionLanguage(sessionId);
  try {
    template.value = await api("/api/collect/questionnaire/active");
  } catch (error) {
    console.warn(error);
    ElMessage.warning(t("questionnaireUnavailable"));
    const sessionId = String(route.query.session || "");
    if (sessionId) {
      await router.replace(`/collect/review/${sessionId}`);
      return;
    }
    await router.replace("/collect");
    return;
  } finally {
    loading.value = false;
  }
});

function isEnglish() {
  return language.value === "en";
}

function questionLabel(question: Record<string, any>) {
  return localizedQuestionLabel(question, isEnglish() ? "en" : "zh");
}

function optionLabel(option: Record<string, any>) {
  return localizedOptionLabel(option, isEnglish() ? "en" : "zh");
}

function optionValue(option: Record<string, any>) {
  return String(option.value ?? "");
}

function setSingleChoice(key: string, value: string) {
  form[key] = value;
}

function toggleMultiChoice(key: string, value: string, checked: boolean) {
  const current = Array.isArray(form[key]) ? [...(form[key] as string[])] : [];
  form[key] = checked ? Array.from(new Set([...current, value])) : current.filter((item) => item !== value);
}

function multiChoiceSelected(key: string, value: string) {
  return Array.isArray(form[key]) && (form[key] as string[]).includes(value);
}

async function submit() {
  if (submitting.value) return;
  if (!requiredAnswersComplete()) {
    ElMessage.warning(t("questionnaireRequiredMissing"));
    return;
  }
  submitting.value = true;
  const sessionId = String(route.query.session || "");
  try {
    let localSession: Awaited<ReturnType<typeof getLocalSession>> = null;
    try {
      localSession = sessionId ? await getLocalSession(sessionId) : null;
    } catch (error) {
      console.warn(error);
    }
    await api("/api/collect/questionnaire/responses", {
      method: "POST",
      headers: collectTokenHeader(sessionId || undefined),
      body: JSON.stringify({
        user_id: route.params.userId,
        answers: form,
        session_id: sessionId || null,
      }),
    });
    if (sessionId) {
      try {
        await saveLocalQuestionnaire(sessionId, String(route.params.userId || ""), {
          response_id: `local_response_${sessionId}`,
          user_id: String(route.params.userId || ""),
          template_id: template.value?.template_id || "",
          template_name: template.value?.name || "",
          answers: { ...form },
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
          display_name: String(route.params.userId || ""),
        });
        await saveLocalSession({
          session_id: sessionId,
          user_id: String(route.params.userId || ""),
          display_name: String(route.params.userId || ""),
          sampling_mode: localSession?.sampling_mode || String(route.query.sampling_mode || "random"),
          target_count: localSession?.target_count || Number(route.query.target_count || 0),
          status: "completed",
          language: localSession?.language || language.value,
          completed_at: new Date().toISOString(),
        });
      } catch (error) {
        console.warn(error);
      }
      await router.push(`/collect/review/${sessionId}`);
      return;
    }
    await router.push("/collect");
  } catch (error) {
    console.error(error);
    ElMessage.error(error instanceof Error && error.message ? error.message : t("submitFailed"));
  } finally {
    submitting.value = false;
  }
}

function requiredAnswersComplete() {
  const questions = Array.isArray(template.value?.questions) ? (template.value?.questions as Array<Record<string, any>>) : [];
  return questions.every((question) => {
    if (!question.required) return true;
    return hasAnswer(form[String(question.key)]);
  });
}

function hasAnswer(value: unknown) {
  if (Array.isArray(value)) return value.length > 0;
  if (typeof value === "string") return value.trim().length > 0;
  return value !== undefined && value !== null && value !== "";
}
</script>

<template>
  <el-card shadow="never" style="border-radius: 8px;">
    <template #header><span>{{ t("questionnaire") }}</span></template>
    <p v-if="loading" class="atlas-subtle">{{ t("loadingQuestionnaire") }}</p>
    <el-form v-if="template" label-position="top">
      <el-form-item v-for="question in (template.questions as Array<any>)" :key="question.question_id" :label="questionLabel(question)" :required="Boolean(question.required)">
        <div v-if="question.type === 'single_choice'" class="questionnaire-choice-grid">
          <label
            v-for="option in question.options"
            :key="option.value"
            class="questionnaire-choice"
            :class="{ 'questionnaire-choice--selected': form[question.key] === optionValue(option) }"
            data-test="questionnaire-choice"
          >
            <input
              v-model="form[question.key]"
              type="radio"
              :name="String(question.key)"
              :value="optionValue(option)"
              @change="setSingleChoice(String(question.key), optionValue(option))"
            />
            <span>{{ optionLabel(option) }}</span>
          </label>
        </div>
        <div v-else-if="question.type === 'multi_choice'" class="questionnaire-choice-grid">
          <label
            v-for="option in question.options"
            :key="option.value"
            class="questionnaire-choice"
            :class="{ 'questionnaire-choice--selected': multiChoiceSelected(String(question.key), optionValue(option)) }"
            data-test="questionnaire-choice"
          >
            <input
              type="checkbox"
              :checked="multiChoiceSelected(String(question.key), optionValue(option))"
              :value="optionValue(option)"
              @change="toggleMultiChoice(String(question.key), optionValue(option), ($event.target as HTMLInputElement).checked)"
            />
            <span>{{ optionLabel(option) }}</span>
          </label>
        </div>
        <el-input v-else v-model="form[question.key]" type="textarea" :rows="3" />
      </el-form-item>
      <el-button type="primary" :loading="submitting" data-test="submit-questionnaire" @click="submit">{{ t("submitQuestionnaire") }}</el-button>
    </el-form>
  </el-card>
</template>

<style scoped>
.questionnaire-choice-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(148px, 1fr));
  gap: 8px;
  width: 100%;
}

.questionnaire-choice {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 44px;
  border: 1px solid #d8dee8;
  border-radius: 8px;
  background: #fff;
  box-shadow: none;
  color: #1f2937;
  cursor: pointer;
  font-weight: 650;
  line-height: 1.25;
  padding: 10px 12px;
  white-space: normal;
}

.questionnaire-choice input {
  position: absolute;
  opacity: 0;
  pointer-events: none;
}

.questionnaire-choice:focus-within {
  outline: 2px solid #93c5fd;
  outline-offset: 2px;
}

.questionnaire-choice--selected {
  border-color: #2563eb;
  background: #1d4ed8;
  box-shadow: none;
  color: #fff;
}
</style>
