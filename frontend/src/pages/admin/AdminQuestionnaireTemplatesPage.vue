<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { ElMessage } from "element-plus/es/components/message/index";
import { api } from "@/api/client";
import { localizedOptionLabel, localizedQuestionLabel } from "@/collect/questionnaireLanguage";
import { t } from "@/i18n";
import AdminStateBlock from "./AdminStateBlock.vue";
import { errorMessage, useAdminLoadState } from "./adminState";

type Question = Record<string, any>;
type Questionnaire = {
  template_id: string;
  name: string;
  description?: string;
  language?: string;
  included_questions: Question[];
  candidate_questions: Question[];
};

const questionnaire = ref<Questionnaire | null>(null);
const editing = ref<Question | null>(null);
const optionsText = ref("[]");
const editingVisible = computed({
  get: () => editing.value !== null,
  set: (value: boolean) => {
    if (!value) editing.value = null;
  },
});
const draft = reactive({
  key: "",
  type: "single_choice",
  label_zh: "",
  label_en: "",
  help_text: "",
  required: true,
  sort_order: 0,
  is_active: true,
  included: false,
});
const pageState = useAdminLoadState();
const saving = ref(false);
const questionnaireLanguage = computed(() => questionnaire.value?.language === "en" ? "en" : "zh");
const currentQuestionField = computed(() => questionnaireLanguage.value === "en" ? "label_en" : "label_zh");
const currentQuestionLabel = computed(() => questionnaireLanguage.value === "en" ? t("englishQuestion") : t("chineseQuestion"));
const questionTypeOptions = computed(() => [
  { label: t("singleChoice"), value: "single_choice" },
  { label: t("multiChoice"), value: "multi_choice" },
  { label: t("text"), value: "text" },
]);

async function load() {
  await pageState.run(async () => {
    questionnaire.value = await api<Questionnaire>("/api/admin/questionnaire");
  }, t("questionnaireConfigLoadFailed"));
}

function edit(row: Question) {
  editing.value = { ...row };
  optionsText.value = JSON.stringify(localizedOptionsForEditing(row.options || []), null, 2);
}

function questionLabel(row: Question) {
  return localizedQuestionLabel(row, questionnaireLanguage.value);
}

function parseOptions() {
  try {
    const parsed = JSON.parse(optionsText.value || "[]");
    if (!Array.isArray(parsed)) throw new Error("Options must be an array");
    return mergeEditedOptions(editing.value?.options || [], parsed);
  } catch (error) {
    ElMessage.error(`${t("invalidOptionsJson")}${error instanceof Error ? error.message : String(error)}`);
    return null;
  }
}

async function saveEdit() {
  if (!editing.value) return;
  const options = parseOptions();
  if (!options) return;
  saving.value = true;
  try {
    await api(`/api/admin/questionnaire/questions/${editing.value.question_id}`, {
      method: "PUT",
      body: JSON.stringify({
        key: editing.value.key,
        type: editing.value.type,
        label_zh: editing.value.label_zh,
        label_en: editing.value.label_en,
        help_text: editing.value.help_text || "",
        required: Boolean(editing.value.required),
        sort_order: Number(editing.value.sort_order || 0),
        is_active: Boolean(editing.value.is_active),
        included: Boolean(editing.value.included),
        options,
      }),
    });
    editing.value = null;
    await load();
    ElMessage.success(t("questionSaved"));
  } catch (error) {
    ElMessage.error(errorMessage(error, t("questionSaveFailed")));
  } finally {
    saving.value = false;
  }
}

async function createQuestion() {
  saving.value = true;
  try {
    await api("/api/admin/questionnaire/questions", {
      method: "POST",
      body: JSON.stringify({ ...draft, options: [] }),
    });
    Object.assign(draft, {
      key: "",
      type: "single_choice",
      label_zh: "",
      label_en: "",
      help_text: "",
      required: true,
      sort_order: 0,
      is_active: true,
      included: false,
    });
    await load();
    ElMessage.success(t("questionAdded"));
  } catch (error) {
    ElMessage.error(errorMessage(error, t("questionAddFailed")));
  } finally {
    saving.value = false;
  }
}

async function postAction(questionId: string, action: "include" | "remove" | "toggle-active") {
  try {
    await api(`/api/admin/questionnaire/questions/${questionId}/${action}`, { method: "POST" });
    await load();
  } catch (error) {
    ElMessage.error(errorMessage(error, t("questionStatusUpdateFailed")));
  }
}

async function setLanguage(language: "zh" | "en") {
  if (!questionnaire.value) return;
  try {
    await api(`/api/admin/questionnaire-templates/${questionnaire.value.template_id}`, {
      method: "PUT",
      body: JSON.stringify({
        name: questionnaire.value.name,
        description: questionnaire.value.description || "",
        language,
      }),
    });
    await load();
    ElMessage.success(language === "zh" ? t("questionnaireToZh") : t("questionnaireToEn"));
  } catch (error) {
    ElMessage.error(errorMessage(error, t("questionnaireLanguageSwitchFailed")));
  }
}

const canCreateQuestion = computed(() => Boolean(draft.key && (draft.label_zh || draft.label_en)));

function localizedOptionsForEditing(options: Array<Record<string, any>>) {
  return options.map((option) => {
    const localized = { ...option };
    localized.label = localizedOptionLabel(option, questionnaireLanguage.value);
    delete localized.label_zh;
    delete localized.label_en;
    return localized;
  });
}

function mergeEditedOptions(original: Array<Record<string, any>>, edited: Array<Record<string, any>>) {
  const labelKey = questionnaireLanguage.value === "en" ? "label_en" : "label_zh";
  return edited.map((option, index) => {
    const previous = original[index] || {};
    const merged = { ...previous, ...option };
    if (Object.prototype.hasOwnProperty.call(option, "label")) {
      merged[labelKey] = option.label;
      delete merged.label;
    }
    return merged;
  });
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
      :loading-text="t('loadingQuestionnaireConfig')"
      @retry="load"
    />
  </div>
  <div v-if="!pageState.error.value" class="atlas-grid" style="grid-template-columns: 360px minmax(0, 1fr); align-items:start; gap: 18px;">
    <el-card shadow="never" style="border-radius: 8px;">
      <template #header><span>{{ t("addQuestion") }}</span></template>
      <el-form label-position="top">
        <el-form-item label="Key">
          <el-input v-model="draft.key" placeholder="example_key" />
        </el-form-item>
        <el-form-item :label="currentQuestionLabel">
          <el-input v-model="draft[currentQuestionField]" />
        </el-form-item>
        <el-form-item :label="t('questionType')">
          <el-segmented v-model="draft.type" class="admin-segmented" size="small" :options="questionTypeOptions" />
        </el-form-item>
        <el-form-item class="admin-flag-group">
          <el-checkbox v-model="draft.required" border size="small">{{ t("required") }}</el-checkbox>
          <el-checkbox v-model="draft.is_active" border size="small">{{ t("activeDisplay") }}</el-checkbox>
          <el-checkbox v-model="draft.included" border size="small">{{ t("includeAfterCreate") }}</el-checkbox>
        </el-form-item>
        <el-button type="primary" :loading="saving" :disabled="!canCreateQuestion" @click="createQuestion">{{ t("addQuestionButton") }}</el-button>
      </el-form>
    </el-card>

    <div class="atlas-grid" style="gap: 18px;">
      <el-card shadow="never" style="border-radius: 8px;">
        <template #header>
          <div style="display:flex; justify-content:space-between; align-items:center; gap:12px;">
            <span>{{ t("includedQuestions") }}</span>
            <div style="display:flex; align-items:center; gap:8px;">
              <el-tag type="info">{{ t("currentLanguage") }}{{ questionnaireLanguage === "en" ? t("english") : t("chinese") }}</el-tag>
              <el-button size="small" @click="setLanguage('zh')">{{ t("provideChinese") }}</el-button>
              <el-button size="small" @click="setLanguage('en')">{{ t("provideEnglish") }}</el-button>
            </div>
          </div>
        </template>
        <el-table :data="questionnaire?.included_questions || []" stripe>
          <el-table-column prop="sort_order" label="#" width="56" />
          <el-table-column :label="t('question')" min-width="220">
            <template #default="{ row }">{{ questionLabel(row) }}</template>
          </el-table-column>
          <el-table-column prop="type" :label="t('questionType')" width="130" />
          <el-table-column prop="is_active" :label="t('display')" width="100">
            <template #default="{ row }">
              <el-tag :type="row.is_active ? 'success' : 'info'">{{ row.is_active ? t("active") : t("disabled") }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column :label="t('action')" width="260">
            <template #default="{ row }">
              <el-button size="small" @click="edit(row)">{{ t("edit") }}</el-button>
              <el-button size="small" @click="postAction(row.question_id, 'toggle-active')">
                {{ row.is_active ? t("disabled") : t("active") }}
              </el-button>
              <el-button size="small" type="warning" @click="postAction(row.question_id, 'remove')">{{ t("remove") }}</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-card>

      <el-card shadow="never" style="border-radius: 8px;">
        <template #header><span>{{ t("candidateBank") }}</span></template>
        <el-table :data="questionnaire?.candidate_questions || []" stripe>
          <el-table-column :label="t('question')" min-width="220">
            <template #default="{ row }">{{ questionLabel(row) }}</template>
          </el-table-column>
          <el-table-column prop="type" :label="t('questionType')" width="130" />
          <el-table-column :label="t('action')" width="190">
            <template #default="{ row }">
              <el-button size="small" @click="edit(row)">{{ t("edit") }}</el-button>
              <el-button size="small" type="primary" @click="postAction(row.question_id, 'include')">{{ t("include") }}</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-card>
    </div>

    <el-drawer v-model="editingVisible" :title="t('editQuestion')" size="520px">
      <el-form v-if="editing" label-position="top">
        <el-form-item label="Key"><el-input v-model="editing.key" /></el-form-item>
        <el-form-item :label="currentQuestionLabel"><el-input v-model="editing[currentQuestionField]" /></el-form-item>
        <el-form-item :label="t('helpText')"><el-input v-model="editing.help_text" type="textarea" /></el-form-item>
        <el-form-item :label="t('questionType')">
          <el-segmented v-model="editing.type" class="admin-segmented" size="small" :options="questionTypeOptions" />
        </el-form-item>
        <el-form-item :label="t('optionJson')">
          <el-input v-model="optionsText" type="textarea" :rows="8" />
        </el-form-item>
        <el-form-item class="admin-flag-group">
          <el-checkbox v-model="editing.required" border size="small">{{ t("required") }}</el-checkbox>
          <el-checkbox v-model="editing.is_active" border size="small">{{ t("activeDisplay") }}</el-checkbox>
          <el-checkbox v-model="editing.included" border size="small">{{ t("includeQuestionnaire") }}</el-checkbox>
        </el-form-item>
        <el-button type="primary" :loading="saving" @click="saveEdit">{{ t("save") }}</el-button>
      </el-form>
    </el-drawer>
  </div>
</template>
