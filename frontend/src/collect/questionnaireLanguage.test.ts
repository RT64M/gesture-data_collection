import { describe, expect, it } from "vitest";

import { localizedOptionLabel, localizedQuestionLabel } from "./questionnaireLanguage";

describe("questionnaire language helpers", () => {
  it("uses the locked session language with fallback", () => {
    expect(localizedQuestionLabel({ label_zh: "惯用手", label_en: "Dominant hand" }, "en")).toBe("Dominant hand");
    expect(localizedQuestionLabel({ label_zh: "惯用手", label_en: "" }, "en")).not.toMatch(/\p{Script=Han}/u);
    expect(localizedOptionLabel({ label_zh: "右手", label_en: "Right" }, "zh")).toBe("右手");
  });
});
