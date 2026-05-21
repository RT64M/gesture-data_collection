import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AdminEvaluationRunLivePage from "./AdminEvaluationRunLivePage.vue";
import { setLanguage } from "@/i18n";

vi.mock("vue-router", () => ({
  useRoute: () => ({ params: { runId: "eval_live" } }),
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

describe("AdminEvaluationRunLivePage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    setLanguage("zh");
    apiMock.mockResolvedValue({
      run_id: "eval_live",
      status: "running",
      sample_count: 12,
      mode_count: 2,
      target_count: 3,
      completed_targets: 1,
      failed_targets: 0,
      skipped_results: 4,
      call_count: 9,
      current_target: { provider: "openrouter", model: "openai/gpt-5.1" },
      error: "",
      targets: [
        { target_id: "qwen__qwen3", provider: "qwen", model: "qwen3.5-flash", status: "completed", total_results: 12, call_count: 24 },
        { target_id: "openrouter__gpt", provider: "openrouter", model: "openai/gpt-5.1", status: "running", total_results: 0, call_count: 0 },
      ],
    } as never);
  });

  it("polls and displays live run progress", async () => {
    const wrapper = mount(AdminEvaluationRunLivePage, {
      global: {
        stubs: adminStubs(),
      },
    });
    await flushPromises();

    expect(apiMock).toHaveBeenCalledWith("/api/evaluate/runs/eval_live/progress");
    expect(wrapper.text()).toContain("eval_live");
    expect(wrapper.text()).toContain("openrouter / openai/gpt-5.1");
    expect(wrapper.text()).toContain("1 / 3");
    expect(wrapper.text()).toContain("4");
  });

  it("shows failed target reasons in the live target table", async () => {
    apiMock.mockResolvedValueOnce({
      run_id: "eval_live",
      status: "completed",
      sample_count: 1,
      mode_count: 2,
      target_count: 2,
      completed_targets: 2,
      failed_targets: 2,
      skipped_results: 0,
      call_count: 4,
      current_target: {},
      error: "",
      targets: [
        {
          target_id: "openrouter__qwen",
          provider: "openrouter",
          model: "qwen/qwen3.5-flash-02-23",
          status: "failed",
          total_results: 2,
          call_count: 2,
          skipped_results: 0,
          error: "RuntimeError: API HTTP 401: Missing Authentication header",
        },
      ],
    } as never);

    const wrapper = mount(AdminEvaluationRunLivePage, {
      global: {
        stubs: adminStubs(),
      },
    });
    await flushPromises();

    expect(wrapper.text()).toContain("失败目标");
    expect(wrapper.text()).toContain("2");
    expect(wrapper.text()).toContain("失败原因");
    expect(wrapper.text()).toContain("RuntimeError: API HTTP 401: Missing Authentication header");
  });
});

function adminStubs() {
  return {
    AdminStateBlock: {
      template: "<div />",
    },
    RouterLink: {
      props: ["to"],
      template: "<a><slot /></a>",
    },
    "el-button": {
      template: "<button @click=\"$emit('click', $event)\"><slot /></button>",
    },
    "el-card": {
      template: "<section><slot name=\"header\" /><slot /></section>",
    },
    "el-progress": {
      props: ["percentage"],
      template: "<div>{{ percentage }}</div>",
    },
    "el-table": {
      props: ["data"],
      template: "<table><tbody><tr v-for=\"(row, index) in data\" :key=\"row.target_id || index\"><td>{{ row.provider }}</td><td>{{ row.model }}</td><td>{{ row.status }}</td><td>{{ row.total_results }}</td><td>{{ row.call_count }}</td><td>{{ row.error }}</td></tr></tbody><slot /></table>",
    },
    "el-table-column": {
      template: "<td />",
    },
    "el-tag": {
      template: "<span><slot /></span>",
    },
  };
}
