import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AdminEvaluationRunDetailPage from "./AdminEvaluationRunDetailPage.vue";
import { setLanguage } from "@/i18n";

vi.mock("vue-router", () => ({
  useRoute: () => ({ params: { runId: "eval_done" } }),
}));

vi.mock("@/api/client", () => ({
  api: vi.fn(),
}));

vi.mock("element-plus/es/components/message/index", () => ({
  ElMessage: {
    error: vi.fn(),
  },
}));

const { api } = await import("@/api/client");
const apiMock = vi.mocked(api);

describe("AdminEvaluationRunDetailPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    setLanguage("zh");
    apiMock.mockImplementation(async (path: string) => {
      if (path === "/api/evaluate/runs/eval_done/detail") {
        return {
          run: { run_id: "eval_done", status: "completed", config: { modes: ["single"] }, summary: { total_results: 1 } },
          core_results: { results_by_target_mode: {} },
          artifacts: {},
          targets: [{ target_id: "mock__mock-vlm", provider: "mock", model: "mock-vlm" }],
        } as never;
      }
      if (path === "/api/evaluate/runs/eval_done/targets/mock__mock-vlm") {
        return {
          report: {
            samples: [
              {
                sample_id: "sample-1",
                screenshot: { screenshot_id: "screen_beta", core_intent: "open settings" },
                results: {
                  single: {
                    prediction: { gesture_description: "points", predicted_intent: "open settings" },
                    judge: { score: "correct" },
                  },
                },
              },
            ],
          },
        } as never;
      }
      return {} as never;
    });
  });

  it("renders target sample screenshots as native thumbnails", async () => {
    const wrapper = mount(AdminEvaluationRunDetailPage, {
      global: {
        stubs: adminStubs(),
        directives: {
          loading: {},
        },
      },
    });
    await flushPromises();

    const image = wrapper.find('[data-testid="screenshot-preview-screen_beta"]');
    expect(image.element.tagName).toBe("IMG");
    expect(image.attributes("src")).toBe("/api/admin/media/screenshots/screen_beta");
    expect(wrapper.find('[data-testid="screenshot-open-screen_beta"]').attributes("href")).toBe("/api/admin/media/screenshots/screen_beta");
  });
});

function adminStubs() {
  return {
    AdminStateBlock: {
      template: "<div />",
    },
    AdminScreenshotThumb: false,
    "el-button": {
      template: "<button @click=\"$emit('click', $event)\"><slot /></button>",
    },
    "el-card": {
      template: "<section><slot name=\"header\" /><slot /></section>",
    },
    "el-descriptions": {
      template: "<dl><slot /></dl>",
    },
    "el-descriptions-item": {
      props: ["label"],
      template: "<div><dt>{{ label }}</dt><dd><slot /></dd></div>",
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
    "el-table": {
      props: ["data"],
      template: "<table><tbody><tr v-for=\"(row, index) in data\" :key=\"row.sample_id || index\"><td>{{ row.screenshot_id }}</td><td>{{ row.core_intent }}</td><td>{{ row.judge_score }}</td></tr></tbody><slot /></table>",
    },
    "el-table-column": {
      template: "<td><slot name=\"default\" :row=\"{ screenshot_id: 'screen_beta', core_intent: 'open settings', judge_score: 'correct' }\" /></td>",
    },
    "el-tag": {
      template: "<span><slot /></span>",
    },
  };
}
