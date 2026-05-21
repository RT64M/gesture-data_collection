import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import CollectHomePage from "./CollectHomePage.vue";
import { setLanguage } from "@/i18n";

const pushMock = vi.fn();

vi.mock("vue-router", () => ({
  useRouter: () => ({ push: pushMock }),
}));

vi.mock("@/api/client", () => ({
  api: vi.fn(async () => ({
    sampling_mode: "coverage_gap",
    target_count: 10,
    coverage_target_users: 5,
    consent_text_zh: "consent",
    consent_text_en: "consent",
  })),
  saveCollectToken: vi.fn(),
}));

vi.mock("@/collect/localPackage", () => ({
  saveLocalSession: vi.fn(),
}));

vi.mock("element-plus/es/components/message/index", () => ({
  ElMessage: {
    error: vi.fn(),
    warning: vi.fn(),
  },
}));

const { api, saveCollectToken } = await import("@/api/client");

describe("CollectHomePage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    setLanguage("en");
    vi.stubGlobal("fetch", vi.fn());
  });

  it("sets participant expectations before consent and start", async () => {
    const wrapper = mount(CollectHomePage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    expect(wrapper.text()).toContain("4 seconds recorded each");
    expect(wrapper.text()).toContain("How to perform the gesture");
    expect(wrapper.text()).toContain("The questionnaire matters");
    expect(wrapper.text()).toContain("Local backup");
    expect(wrapper.text()).toContain("Research use");
    expect(wrapper.text()).toContain("Start after consent");
  });

  it("shows English language option and username reuse helper", async () => {
    const wrapper = mount(CollectHomePage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    const languageOptions = wrapper.findAll(".segmented-option").map((button) => button.text());
    expect(languageOptions).toEqual(["Chinese", "English"]);
    expect(wrapper.text()).toContain("You can reuse a previously used username.");

    setLanguage("zh");
    await flushPromises();
    const zhLanguageOptions = wrapper.findAll(".segmented-option").map((button) => button.text());
    expect(zhLanguageOptions).toEqual(["中文", "English"]);
    expect(wrapper.text()).toContain("可以复用之前使用过的用户名。");
  });

  it("starts a server collection session without sending a consent version", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(new Response(JSON.stringify({
      session_id: "session_1",
      user_id: "user_1",
      access_token: "token_1",
    }), { status: 200 }));
    const wrapper = mount(CollectHomePage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    await wrapper.find("input").setValue("Alice");
    await wrapper.find("input[type='checkbox']").setValue(true);
    await wrapper.find("button.collect-entry__start").trigger("click");
    await flushPromises();

    expect(api).toHaveBeenCalledWith("/api/collect/config");
    const startCall = vi.mocked(fetch).mock.calls.find(([path]) => path === "/api/collect/start");
    expect(startCall).toBeTruthy();
    expect(JSON.parse(String((startCall?.[1] as RequestInit).body))).toMatchObject({
      username: "Alice",
      consent_accepted: true,
    });
    expect(JSON.parse(String((startCall?.[1] as RequestInit).body))).not.toHaveProperty("consent_version");
    expect(saveCollectToken).toHaveBeenCalledWith("session_1", "token_1");
    expect(pushMock).toHaveBeenCalledWith("/collect/session/session_1");
  });
});

function elementPlusStubs() {
  return {
    "el-alert": {
      props: ["title"],
      template: "<div>{{ title }}<slot /></div>",
    },
    "el-button": {
      props: ["disabled", "loading"],
      template: "<button :disabled=\"disabled || loading\" @click=\"$emit('click', $event)\"><slot /></button>",
    },
    "el-checkbox": {
      props: ["modelValue"],
      emits: ["update:modelValue"],
      template: "<label><input type=\"checkbox\" :checked=\"modelValue\" @change=\"$emit('update:modelValue', $event.target.checked)\" /><slot /></label>",
    },
    "el-form": {
      template: "<form><slot /></form>",
    },
    "el-form-item": {
      props: ["label", "error"],
      template: "<label><span>{{ label }}</span><slot /><span>{{ error }}</span></label>",
    },
    "el-input": {
      inheritAttrs: false,
      props: ["modelValue", "placeholder"],
      emits: ["update:modelValue"],
      methods: {
        focus() {},
      },
      template: "<input :value=\"modelValue\" :placeholder=\"placeholder\" @input=\"$emit('update:modelValue', $event.target.value)\" />",
    },
    "el-segmented": {
      props: ["modelValue", "options"],
      emits: ["update:modelValue"],
      template: "<div><button v-for=\"option in options\" :key=\"option.value\" class=\"segmented-option\" type=\"button\" @click=\"$emit('update:modelValue', option.value)\">{{ option.label }}</button></div>",
    },
  };
}
