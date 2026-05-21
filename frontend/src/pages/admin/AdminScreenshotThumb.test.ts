import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import AdminScreenshotThumb from "./AdminScreenshotThumb.vue";
import { setLanguage } from "@/i18n";

describe("AdminScreenshotThumb", () => {
  it("renders a native thumbnail image and original link", () => {
    setLanguage("zh");
    const wrapper = mount(AdminScreenshotThumb, {
      props: {
        screenshotId: "screen_beta",
      },
    });

    const image = wrapper.find('[data-testid="screenshot-preview-screen_beta"]');
    expect(image.element.tagName).toBe("IMG");
    expect(image.attributes("src")).toBe("/api/admin/media/screenshots/screen_beta");
    expect(wrapper.find('[data-testid="screenshot-open-screen_beta"]').attributes("href")).toBe("/api/admin/media/screenshots/screen_beta");
  });

  it("shows a visible failed state when the thumbnail cannot load", async () => {
    setLanguage("zh");
    const wrapper = mount(AdminScreenshotThumb, {
      props: {
        screenshotId: "screen_beta",
      },
    });

    await wrapper.find('[data-testid="screenshot-preview-screen_beta"]').trigger("error");

    expect(wrapper.text()).toContain("缩略图加载失败");
    expect(wrapper.find('[data-testid="screenshot-open-screen_beta"]').exists()).toBe(true);
  });
});
