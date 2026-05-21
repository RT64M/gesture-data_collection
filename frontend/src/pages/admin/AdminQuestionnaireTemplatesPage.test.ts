import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AdminQuestionnaireTemplatesPage from "./AdminQuestionnaireTemplatesPage.vue";
import { setLanguage } from "@/i18n";

vi.mock("@/api/client", () => ({
  api: vi.fn(),
}));

vi.mock("element-plus/es/components/message/index", () => ({
  ElMessage: {
    error: vi.fn(),
    success: vi.fn(),
  },
}));

const { api } = await import("@/api/client");
const apiMock = vi.mocked(api);

describe("AdminQuestionnaireTemplatesPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    setLanguage("zh");
    apiMock.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === "/api/admin/questionnaire") return questionnaire() as never;
      if (path === "/api/admin/questionnaire/questions" && init?.method === "POST") return {} as never;
      return {} as never;
    });
  });

  it("uses segmented question type choices while preserving the submitted type value", async () => {
    const wrapper = mount(AdminQuestionnaireTemplatesPage, {
      global: {
        stubs: adminStubs(),
      },
    });
    await flushPromises();

    await wrapper.find('[data-field="key"]').setValue("free_note");
    await wrapper.find('[data-field="label"]').setValue("自由备注");
    await wrapper.find('[data-segmented-value="text"]').trigger("click");
    await wrapper.find('[data-testid="add-question"]').trigger("click");
    await flushPromises();

    const createCall = apiMock.mock.calls.find(([path, init]) => path === "/api/admin/questionnaire/questions" && init?.method === "POST");
    expect(createCall).toBeTruthy();
    expect(JSON.parse(String(createCall?.[1]?.body))).toMatchObject({
      key: "free_note",
      label_zh: "自由备注",
      type: "text",
      required: true,
      is_active: true,
      included: false,
    });
  });

  it("uses the questionnaire template language when editing question labels", async () => {
    apiMock.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === "/api/admin/questionnaire") return questionnaire("en") as never;
      if (path === "/api/admin/questionnaire/questions" && init?.method === "POST") return {} as never;
      return {} as never;
    });

    const wrapper = mount(AdminQuestionnaireTemplatesPage, {
      global: {
        stubs: adminStubs(),
      },
    });
    await flushPromises();

    await wrapper.find('[data-field="key"]').setValue("free_note");
    await wrapper.find('[data-field="label"]').setValue("Free note");
    await wrapper.find('[data-testid="add-question"]').trigger("click");
    await flushPromises();

    const createCall = apiMock.mock.calls.find(([path, init]) => path === "/api/admin/questionnaire/questions" && init?.method === "POST");
    expect(createCall).toBeTruthy();
    expect(JSON.parse(String(createCall?.[1]?.body))).toMatchObject({
      key: "free_note",
      label_zh: "",
      label_en: "Free note",
    });
  });
});

function questionnaire(language = "zh") {
  return {
    template_id: "template_1",
    name: "default_v1",
    description: "",
    language,
    included_questions: [],
    candidate_questions: [],
  };
}

function adminStubs() {
  return {
    AdminStateBlock: {
      template: "<div />",
    },
    "el-button": {
      props: ["disabled", "loading"],
      template: "<button data-testid=\"add-question\" :disabled=\"disabled || loading\" @click=\"$emit('click', $event)\"><slot /></button>",
    },
    "el-card": {
      template: "<section><slot name=\"header\" /><slot /></section>",
    },
    "el-checkbox": {
      props: ["modelValue"],
      emits: ["update:modelValue"],
      template: "<label><input type=\"checkbox\" :checked=\"modelValue\" @change=\"$emit('update:modelValue', $event.target.checked)\" /><slot /></label>",
    },
    "el-drawer": {
      template: "<aside><slot /></aside>",
    },
    "el-form": {
      template: "<form><slot /></form>",
    },
    "el-form-item": {
      props: ["label"],
      template: "<label><span>{{ label }}</span><slot /></label>",
    },
    "el-input": {
      props: ["modelValue", "placeholder"],
      emits: ["update:modelValue"],
      template: "<input :data-field=\"placeholder === 'example_key' ? 'key' : 'label'\" :value=\"modelValue\" @input=\"$emit('update:modelValue', $event.target.value)\" />",
    },
    "el-option": {
      props: ["label", "value"],
      template: "<option :value=\"value\">{{ label }}</option>",
    },
    "el-select": {
      props: ["modelValue"],
      emits: ["update:modelValue"],
      template: "<select :value=\"modelValue\" @change=\"$emit('update:modelValue', $event.target.value)\"><slot /></select>",
    },
    "el-segmented": {
      props: ["modelValue", "options"],
      emits: ["update:modelValue"],
      template: "<div><button v-for=\"option in options\" :key=\"option.value\" type=\"button\" :data-segmented-value=\"option.value\" @click=\"$emit('update:modelValue', option.value)\">{{ option.label }}</button></div>",
    },
    "el-table": {
      template: "<table><slot /></table>",
    },
    "el-table-column": {
      template: "<td />",
    },
    "el-tag": {
      template: "<span><slot /></span>",
    },
  };
}
