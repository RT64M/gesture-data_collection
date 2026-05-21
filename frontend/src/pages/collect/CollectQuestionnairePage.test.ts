import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import CollectQuestionnairePage from "./CollectQuestionnairePage.vue";
import { setLanguage } from "@/i18n";

const routeState = {
  params: { userId: "user_1" } as Record<string, string>,
  query: { session: "session_1" } as Record<string, string>,
};

const pushMock = vi.fn();
const replaceMock = vi.fn();

vi.mock("vue-router", () => ({
  useRoute: () => routeState,
  useRouter: () => ({ push: pushMock, replace: replaceMock }),
}));

vi.mock("@/api/client", () => ({
  api: vi.fn(),
  collectTokenHeader: () => ({ "X-Collect-Token": "token_1" }),
}));

vi.mock("@/collect/localPackage", () => ({
  getLocalSession: vi.fn(async () => null),
  saveLocalQuestionnaire: vi.fn(),
  saveLocalSession: vi.fn(),
}));

vi.mock("@/collect/sessionLanguage", () => ({
  applySessionLanguage: vi.fn(),
}));

vi.mock("element-plus/es/components/message/index", () => ({
  ElMessage: {
    error: vi.fn(),
    warning: vi.fn(),
  },
}));

const { api } = await import("@/api/client");
const { ElMessage } = await import("element-plus/es/components/message/index");
const localPackage = await import("@/collect/localPackage");
const apiMock = vi.mocked(api);
const warningMock = vi.mocked(ElMessage.warning);
const getLocalSessionMock = vi.mocked(localPackage.getLocalSession);
const saveLocalQuestionnaireMock = vi.mocked(localPackage.saveLocalQuestionnaire);

describe("CollectQuestionnairePage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    routeState.params = { userId: "user_1" };
    routeState.query = { session: "session_1" };
    apiMock.mockReset();
    getLocalSessionMock.mockReset();
    getLocalSessionMock.mockResolvedValue(null);
    setLanguage("en");
  });

  it("does not submit while required questionnaire answers are missing", async () => {
    apiMock.mockResolvedValue(questionnaireTemplate() as never);

    const wrapper = mount(CollectQuestionnairePage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    await wrapper.find("[data-test='submit-questionnaire']").trigger("click");
    await flushPromises();

    expect(apiMock).toHaveBeenCalledTimes(1);
    expect(apiMock).toHaveBeenCalledWith("/api/collect/questionnaire/active");
    expect(warningMock).toHaveBeenCalled();
    expect(pushMock).not.toHaveBeenCalled();
  });

  it("shows every single choice option directly instead of a collapsed select", async () => {
    apiMock.mockResolvedValue(questionnaireTemplate() as never);

    const wrapper = mount(CollectQuestionnairePage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    expect(wrapper.find("select").exists()).toBe(false);
    expect(wrapper.findAll("[data-test='questionnaire-choice']")).toHaveLength(1);
    expect(wrapper.text()).toContain("Right");
  });

  it("renders questionnaire choices as visible native controls and submits selected answers", async () => {
    apiMock.mockResolvedValue(questionnaireTemplate() as never);

    const wrapper = mount(CollectQuestionnairePage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    const choice = wrapper.find("[data-test='questionnaire-choice']");
    expect(choice.exists()).toBe(true);
    expect(choice.classes()).toContain("questionnaire-choice");
    expect(choice.find("input[type='radio']").exists()).toBe(true);

    await choice.find("input[type='radio']").setValue();
    await wrapper.find("[data-test='submit-questionnaire']").trigger("click");
    await flushPromises();

    expect(apiMock).toHaveBeenCalledWith(
      "/api/collect/questionnaire/responses",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          user_id: "user_1",
          answers: { dominant_hand: "right" },
          session_id: "session_1",
        }),
      }),
    );
  });

});

function questionnaireTemplate() {
  return {
    template_id: "template_1",
    name: "Default",
    status: "active",
    questions: [
      {
        question_id: "question_required",
        key: "dominant_hand",
        type: "single_choice",
        label_zh: "惯用手",
        label_en: "Dominant hand",
        required: true,
        is_active: true,
        included: true,
        options: [{ value: "right", label_zh: "右手", label_en: "Right" }],
      },
      {
        question_id: "question_optional",
        key: "notes",
        type: "text",
        label_zh: "备注",
        label_en: "Notes",
        required: false,
        is_active: true,
        included: true,
        options: [],
      },
    ],
  };
}

function elementPlusStubs() {
  return {
    "el-button": {
      props: ["loading"],
      template: "<button :disabled=\"loading\" @click=\"$emit('click', $event)\"><slot /></button>",
    },
    "el-card": {
      template: "<section><slot name=\"header\" /><slot /></section>",
    },
    "el-checkbox": {
      props: ["label"],
      template: "<label><input type=\"checkbox\" :value=\"label\" /><slot /></label>",
    },
    "el-checkbox-group": {
      props: ["modelValue"],
      emits: ["update:modelValue"],
      template: "<div><slot /></div>",
    },
    "el-form": {
      template: "<form><slot /></form>",
    },
    "el-form-item": {
      template: "<label><slot name=\"label\" /> <slot /></label>",
    },
    "el-input": {
      props: ["modelValue"],
      emits: ["update:modelValue"],
      template: "<input :value=\"modelValue\" @input=\"$emit('update:modelValue', $event.target.value)\" />",
    },
    "el-option": {
      props: ["label", "value"],
      template: "<option :value=\"value\">{{ label }}</option>",
    },
    "el-radio-button": {
      props: ["value"],
      template: "<button type=\"button\" data-test=\"questionnaire-choice\" :value=\"value\"><slot /></button>",
    },
    "el-radio-group": {
      props: ["modelValue"],
      emits: ["update:modelValue"],
      template: "<div><slot /></div>",
    },
    "el-select": {
      props: ["modelValue"],
      emits: ["update:modelValue"],
      template: "<select :value=\"modelValue\" @change=\"$emit('update:modelValue', $event.target.value)\"><slot /></select>",
    },
    "el-tag": {
      template: "<span><slot /></span>",
    },
  };
}
