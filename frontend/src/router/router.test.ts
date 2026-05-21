import { describe, expect, it } from "vitest";

import router from "./index";

describe("router", () => {
  it("contains admin and collect routes", () => {
    const paths = router.getRoutes().map((route) => route.path);
    expect(paths).toContain("/admin");
    expect(paths).toContain("/collect");
  });
});
