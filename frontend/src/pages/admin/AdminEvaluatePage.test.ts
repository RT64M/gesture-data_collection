import { flushPromises, mount } from "@vue/test-utils";
import { defineComponent } from "vue";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AdminEvaluatePage from "./AdminEvaluatePage.vue";
import { setLanguage } from "@/i18n";

const pushMock = vi.fn();

vi.mock("vue-router", () => ({
  useRouter: () => ({ push: pushMock }),
}));

vi.mock("@/api/client", () => ({
  api: vi.fn(),
}));

vi.mock("element-plus/es/components/message/index", () => ({
  ElMessage: {
    error: vi.fn(),
    success: vi.fn(),
    warning: vi.fn(),
  },
}));

const { api } = await import("@/api/client");
const apiMock = vi.mocked(api);

describe("AdminEvaluatePage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    setLanguage("zh");
    apiMock.mockImplementation(async (path: string) => {
      if (path === "/api/evaluate/provider-config") {
        return {
          hosted: { gemini: {}, qwen: {}, deepseek: {}, openrouter: {} },
          providerDisplay: {
            qwen: { label: "Qwen", api_key_env: "QWEN_API_KEY", base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1" },
            gemini: { label: "Gemini", api_key_env: "GEMINI_API_KEY", base_url: "https://generativelanguage.googleapis.com/v1beta" },
            google_gemini: { label: "Gemini Pro third-party", api_key_env: "GOOGLE_GEMINI_API_KEY", base_url: "https://api.sharesai.xyz/v1beta" },
            openrouter: { label: "OpenRouter", api_key_env: "OPENROUTER_API_KEY", base_url: "https://openrouter.ai/api/v1" },
          },
          defaultEvaluationTargets: [{ provider: "qwen", model: "qwen3.5-flash" }],
          defaultEvaluationJudge: { provider: "deepseek", model: "deepseek-v4-pro" },
        } as never;
      }
      if (path.startsWith("/api/evaluate/models?provider=")) return { models: ["model-a", "model-b"] } as never;
      if (path === "/api/admin/screenshots") {
        return [
          { screenshot_id: "screen_alpha", system_os: "mac", screen_source: "finder", record_count: 2 },
          { screenshot_id: "screen_beta", system_os: "windows", screen_source: "settings", record_count: 3 },
        ] as never;
      }
      return {} as never;
    });
  });

  it("presents provider and mode choices with readable provider labels", async () => {
    const wrapper = mount(AdminEvaluatePage, {
      global: {
        stubs: adminStubs(),
      },
    });
    await flushPromises();

    await wrapper.find('[data-testid="target-provider-select"]').setValue("gemini");

    expect(wrapper.find('[data-checkbox-button-value="video_only"]').exists()).toBe(true);
    expect(wrapper.find('[data-checkbox-button-value="openrouter_only"]').exists()).toBe(true);
    expect(apiMock).toHaveBeenCalledWith("/api/evaluate/models?provider=gemini");
    expect(wrapper.text()).toContain("OpenRouter");
    expect(wrapper.text()).toContain("OPENROUTER_API_KEY");
    expect(wrapper.text()).toContain("Gemini Pro third-party");
    expect(wrapper.find('[data-testid="target-provider-select"]').text()).toContain("Gemini");
  });

  it("lets researchers edit a provider key from the evaluation page", async () => {
    const wrapper = mount(AdminEvaluatePage, {
      global: {
        stubs: adminStubs(),
      },
    });
    await flushPromises();

    await wrapper.find('[data-testid="provider-config-openrouter"]').trigger("click");
    await flushPromises();

    expect(apiMock).toHaveBeenCalledWith("/api/admin/provider-settings");
    expect(wrapper.text()).toContain("OpenRouter API Key");
    await wrapper.find('[data-testid="provider-key-openrouter_api_key"]').setValue("new-openrouter-key");
    await wrapper.find('[data-testid="provider-base-openrouter_base_url"]').setValue("https://router.example/api/v1");
    await wrapper.find('[data-testid="provider-settings-save"]').trigger("click");
    await flushPromises();

    expect(apiMock).toHaveBeenCalledWith("/api/admin/provider-settings", {
      method: "PUT",
      body: JSON.stringify({
        openai_api_key: "",
        gemini_api_key: "",
        google_gemini_api_key: "",
        google_gemini_base_url: "",
        openrouter_api_key: "new-openrouter-key",
        openrouter_base_url: "https://router.example/api/v1",
        qwen_api_key: "",
        deepseek_api_key: "",
        shared_api_key: "",
      }),
    });
  });

  it("filters screenshots and presents start evaluation as a page action", async () => {
    const wrapper = mount(AdminEvaluatePage, {
      global: {
        stubs: adminStubs(),
      },
    });
    await flushPromises();

    expect(wrapper.text()).toContain("screen_alpha");
    expect(wrapper.text()).toContain("screen_beta");

    await wrapper.find("[data-testid='screenshot-filter']").setValue("settings");
    await flushPromises();

    expect(wrapper.text()).not.toContain("screen_alpha");
    expect(wrapper.text()).toContain("screen_beta");
    expect(wrapper.find("[data-testid='evaluation-action-bar']").exists()).toBe(true);
    expect(wrapper.find("[data-testid='start-evaluation']").exists()).toBe(true);
    expect(wrapper.find("[data-testid='screenshot-preview-screen_beta']").exists()).toBe(true);
    expect(wrapper.find("[data-testid='screenshot-open-screen_beta']").attributes("href")).toBe("/api/admin/media/screenshots/screen_beta");
  });

  it("opens the live progress page after creating a run", async () => {
    apiMock.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === "/api/evaluate/provider-config") {
        return {
          hosted: { mock: {}, openrouter: {} },
          providerDisplay: { openrouter: { label: "OpenRouter", api_key_env: "OPENROUTER_API_KEY", base_url: "https://openrouter.ai/api/v1" } },
          defaultEvaluationTargets: [
            { provider: "qwen", model: "qwen3.5-flash" },
            { provider: "qwen", model: "qwen3.5-plus" },
            { provider: "qwen", model: "qwen3-vl-8b-instruct" },
            { provider: "gemini", model: "gemma-4-26b-a4b-it" },
            { provider: "gemini", model: "gemini-3.1-pro-preview" },
            { provider: "gemini", model: "gemini-3-flash-preview" },
          ],
          defaultEvaluationJudge: { provider: "mock", model: "mock-judge" },
        } as never;
      }
      if (path.startsWith("/api/evaluate/models?provider=")) return { models: ["mock-vlm"] } as never;
      if (path === "/api/admin/screenshots") {
        return [{ screenshot_id: "screen_alpha", system_os: "mac", screen_source: "finder", record_count: 2 }] as never;
      }
      if (path === "/api/evaluate/runs" && init?.method === "POST") return { run_id: "eval_live", status: "queued" } as never;
      return {} as never;
    });
    const wrapper = mount(AdminEvaluatePage, {
      global: {
        stubs: adminStubs(true),
      },
    });
    await flushPromises();

    await wrapper.find('[data-testid="select-screen_alpha"]').trigger("click");
    await flushPromises();
    await wrapper.find("[data-testid='start-evaluation']").trigger("click");
    await flushPromises();

    expect(pushMock).toHaveBeenCalledWith("/admin/evaluate/runs/eval_live/live");
  });

  it("keeps openrouter-only mode selected and submits it alone", async () => {
    let createPayload: any = null;
    apiMock.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === "/api/evaluate/provider-config") {
        return {
          hosted: { mock: {}, openrouter: {} },
          providerDisplay: { openrouter: { label: "OpenRouter", api_key_env: "OPENROUTER_API_KEY", base_url: "https://openrouter.ai/api/v1" } },
          defaultEvaluationTargets: [{ provider: "mock", model: "mock-vlm" }],
          defaultEvaluationJudge: { provider: "mock", model: "mock-judge" },
        } as never;
      }
      if (path.startsWith("/api/evaluate/models?provider=")) return { models: ["mock-vlm"] } as never;
      if (path === "/api/admin/screenshots") {
        return [{ screenshot_id: "screen_alpha", system_os: "mac", screen_source: "finder", record_count: 2 }] as never;
      }
      if (path === "/api/evaluate/runs" && init?.method === "POST") {
        createPayload = JSON.parse(String(init.body));
        return { run_id: "eval_openrouter", status: "queued" } as never;
      }
      return {} as never;
    });
    const wrapper = mount(AdminEvaluatePage, {
      global: {
        stubs: adminStubs(true),
      },
    });
    await flushPromises();

    await wrapper.find('[data-checkbox-button-value="openrouter_only"]').trigger("click");
    await wrapper.find('[data-testid="select-screen_alpha"]').trigger("click");
    await flushPromises();
    await wrapper.find("[data-testid='start-evaluation']").trigger("click");
    await flushPromises();

    expect(createPayload.modes).toEqual(["openrouter_only"]);
    expect(createPayload.targets).toEqual([
      { provider: "qwen", model: "qwen3.5-flash" },
      { provider: "qwen", model: "qwen3.5-plus" },
      { provider: "qwen", model: "qwen3-vl-8b-instruct" },
      { provider: "gemini", model: "gemma-4-26b-a4b-it" },
      { provider: "gemini", model: "gemini-3.1-pro-preview" },
      { provider: "gemini", model: "gemini-3-flash-preview" },
    ]);
  });
});

function adminStubs(selectable = false) {
  return {
    AdminStateBlock: {
      template: "<div />",
    },
    AdminScreenshotThumb: false,
    "el-alert": {
      props: ["title"],
      template: "<div>{{ title }}<slot /></div>",
    },
    "el-dialog": {
      props: ["modelValue", "title"],
      template: "<section v-if=\"modelValue\"><h2>{{ title }}</h2><slot /><slot name=\"footer\" /></section>",
    },
    "el-button": {
      props: ["disabled", "loading"],
      template: "<button :data-testid=\"$attrs['data-testid']\" :disabled=\"disabled || loading\" @click=\"$emit('click', $event)\"><slot /></button>",
    },
    "el-card": {
      template: "<section><slot name=\"header\" /><slot /></section>",
    },
    "el-checkbox-button": {
      props: ["label", "value"],
      inject: ["checkboxGroup"],
      template: "<button type=\"button\" :data-checkbox-button-value=\"value ?? label\" @click=\"checkboxGroup.toggle(value ?? label)\"><slot /></button>",
    },
    "el-checkbox": {
      props: ["label"],
      template: "<label><input type=\"checkbox\" :value=\"label\" /><slot /></label>",
    },
    "el-checkbox-group": defineComponent({
      props: ["modelValue"],
      emits: ["update:modelValue", "change"],
      provide() {
        return {
          checkboxGroup: {
            toggle: (value: string) => {
              const current = Array.isArray(this.modelValue) ? [...this.modelValue] : [];
              const next = current.includes(value) ? current.filter((item) => item !== value) : [...current, value];
              this.$emit("update:modelValue", next);
              this.$emit("change", next);
            },
          },
        };
      },
      template: "<div><slot /></div>",
    }),
    "el-form": {
      template: "<form><slot /></form>",
    },
    "el-form-item": {
      props: ["label"],
      template: "<label><span>{{ label }}</span><slot /></label>",
    },
    "el-image": {
      props: ["src"],
      template: "<img :data-testid=\"$attrs['data-testid']\" :src=\"src\" />",
    },
    "el-input": {
      props: ["modelValue"],
      emits: ["update:modelValue"],
      template: "<input :data-testid=\"$attrs['data-testid']\" :value=\"modelValue\" @input=\"$emit('update:modelValue', $event.target.value)\" />",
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
      template: "<div><button v-for=\"option in options\" :key=\"option.value\" type=\"button\" :data-segmented-value=\"option.value\" :title=\"option.label\" @click=\"$emit('update:modelValue', option.value)\">{{ option.label }}</button></div>",
    },
    "el-table": {
      props: ["data"],
      emits: ["selection-change"],
      template: selectable ? "<table><tbody><tr v-for=\"(row, index) in data\" :key=\"row.screenshot_id || index\"><td><button :data-testid=\"`select-${row.screenshot_id}`\" @click=\"$emit('selection-change', [row])\">select</button></td><td>{{ row.screenshot_id }}</td><td>{{ row.system_os }}</td><td>{{ row.screen_source }}</td><td>{{ row.record_count }}</td></tr></tbody><slot /></table>" : "<table><tbody><tr v-for=\"(row, index) in data\" :key=\"row.screenshot_id || index\"><td>{{ row.screenshot_id }}</td><td>{{ row.system_os }}</td><td>{{ row.screen_source }}</td><td>{{ row.record_count }}</td></tr></tbody><slot /></table>",
    },
    "el-table-column": {
      template: "<td />",
    },
    "el-tag": {
      template: "<span><slot /></span>",
    },
  };
}
