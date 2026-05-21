import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AdminCollectionAnalysisPage from "./AdminCollectionAnalysisPage.vue";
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

describe("AdminCollectionAnalysisPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    setLanguage("zh");
    vi.spyOn(window, "open").mockImplementation(() => null);
    apiMock.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === "/api/admin/collection-analysis") return collectionAnalysis() as never;
      if (path === "/api/admin/collection-config" && init?.method === "PUT") {
        return JSON.parse(String(init.body || "{}")) as never;
      }
      return {} as never;
    });
  });

  it("uses direct segmented controls for low-cardinality collection settings", async () => {
    const wrapper = mount(AdminCollectionAnalysisPage, {
      global: {
        stubs: adminStubs(),
        directives: {
          loading: {},
        },
      },
    });
    await flushPromises();

    await wrapper.find('[data-segmented-value="random"]').trigger("click");
    await wrapper.find('[data-segmented-value="per_record"]').trigger("click");
    await wrapper.find('[data-testid="save-config"]').trigger("click");
    await flushPromises();

    const saveCall = apiMock.mock.calls.find(([path, init]) => path === "/api/admin/collection-config" && init?.method === "PUT");
    expect(saveCall).toBeTruthy();
    expect(JSON.parse(String(saveCall?.[1]?.body))).toMatchObject({
      sampling_mode: "random",
      upload_timing: "per_record",
      allowed_representations: ["original_video", "hand_crop_video", "landmarks_json"],
    });
    const payload = JSON.parse(String(saveCall?.[1]?.body));
    expect(payload).not.toHaveProperty("consent_version");
    expect(payload).not.toHaveProperty("static_package_enabled");
    expect(payload).not.toHaveProperty("static_package_sampling_mode");
    expect(payload).not.toHaveProperty("static_package_target_count");
    expect(payload).not.toHaveProperty("cross_evaluation_enabled");
    expect(payload).not.toHaveProperty("cross_evaluation_interval");
    expect(payload).not.toHaveProperty("cross_evaluation_max_per_session");
  });

  it("only renders online collection controls", async () => {
    const wrapper = mount(AdminCollectionAnalysisPage, {
      global: {
        stubs: adminStubs(),
        directives: {
          loading: {},
        },
      },
    });
    await flushPromises();

    expect(wrapper.text()).toContain("采样策略");
    expect(wrapper.text()).toContain("上传时机");
  });
});

function collectionAnalysis() {
  return {
    summary: {
      collectable_screenshots: 30,
      covered_screenshots: 0,
      coverage_gap_total: 139,
      active_records: 11,
      quality_warning_count: 0,
      replaced_records: 0,
      cross_evaluation_tasks: 0,
      cross_evaluation_completed: 0,
      cross_evaluation_skipped: 0,
    },
    config: {
      sampling_mode: "coverage_gap",
      target_count: 10,
      coverage_target_users: 5,
      upload_timing: "final_review",
      allowed_representations: ["original_video", "hand_crop_video", "landmarks_json"],
      consent_text_zh: "consent",
      consent_text_en: "consent",
    },
    screenshots: [],
  };
}

function adminStubs() {
  return {
    AdminStateBlock: {
      template: "<div />",
    },
    "el-alert": {
      props: ["title"],
      template: "<div>{{ title }}<slot /></div>",
    },
    "el-button": {
      props: ["disabled", "loading"],
      template: "<button data-testid=\"save-config\" :disabled=\"disabled || loading\" @click=\"$emit('click', $event)\"><slot /></button>",
    },
    "el-card": {
      template: "<section><slot name=\"header\" /><slot /></section>",
    },
    "el-checkbox": {
      props: ["modelValue", "label", "value"],
      emits: ["update:modelValue"],
      template: "<label><input type=\"checkbox\" :value=\"value ?? label\" :checked=\"Array.isArray(modelValue) ? modelValue.includes(value ?? label) : Boolean(modelValue)\" /><slot /></label>",
    },
    "el-checkbox-group": {
      props: ["modelValue"],
      emits: ["update:modelValue"],
      template: "<div><slot /></div>",
    },
    "el-drawer": {
      template: "<aside><slot /></aside>",
    },
    "el-descriptions": {
      template: "<dl><slot /></dl>",
    },
    "el-descriptions-item": {
      template: "<dd><slot /></dd>",
    },
    "el-form": {
      template: "<form><slot /></form>",
    },
    "el-form-item": {
      props: ["label"],
      template: "<label><span>{{ label }}</span><slot /></label>",
    },
    "el-input": {
      props: ["modelValue"],
      emits: ["update:modelValue"],
      template: "<input :value=\"modelValue\" @input=\"$emit('update:modelValue', $event.target.value)\" />",
    },
    "el-input-number": {
      props: ["modelValue"],
      emits: ["update:modelValue"],
      template: "<input type=\"number\" :value=\"modelValue\" @input=\"$emit('update:modelValue', Number($event.target.value))\" />",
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
    "el-switch": {
      props: ["modelValue"],
      emits: ["update:modelValue"],
      template: "<input type=\"checkbox\" :checked=\"modelValue\" @change=\"$emit('update:modelValue', $event.target.checked)\" />",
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
