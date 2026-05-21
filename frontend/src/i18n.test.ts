import { beforeEach, describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { relative, resolve } from "node:path";

import { assertNoChineseForEnglish, setLanguage, translateDom, translateText } from "./i18n";

describe("i18n English leakage guard", () => {
  beforeEach(() => {
    document.body.innerHTML = "";
    setLanguage("en");
  });

  it("translates common hard-coded admin copy before checking for Chinese", () => {
    document.body.innerHTML = `
      <main>
        <h1>采集分析</h1>
        <button title="保存配置">保存配置</button>
        <input placeholder="搜索截图 ID、系统、来源或备注" />
        <p>导入完成：2 条，跳过 1 条</p>
        <p>预检：记录 2 条，截图 1 个，问题 0 项</p>
      </main>
    `;

    translateDom();

    expect(document.body.textContent).toContain("Collection Analysis");
    expect(() => assertNoChineseForEnglish()).not.toThrow();
  });

  it("has English translations for production frontend Chinese literals", () => {
    const root = resolve(__dirname);
    const files = [
      "collect/localPackage.ts",
      "layouts/AdminLayout.vue",
      "layouts/CollectLayout.vue",
      "pages/admin/AdminCollectionAnalysisPage.vue",
      "pages/admin/AdminDashboardPage.vue",
      "pages/admin/AdminEvaluatePage.vue",
      "pages/admin/AdminEvaluationRunDetailPage.vue",
      "pages/admin/AdminEvaluationRunsPage.vue",
      "pages/admin/AdminQuestionnaireTemplatesPage.vue",
      "pages/admin/AdminRecordsPage.vue",
      "pages/admin/AdminScreenshotsPage.vue",
      "pages/admin/AdminStateBlock.vue",
      "pages/admin/AdminUsersPage.vue",
      "pages/collect/CollectHomePage.vue",
    ];
    const untranslated: string[] = [];

    for (const file of files) {
      const source = readFileSync(resolve(root, file), "utf-8");
      for (const literal of chineseLiterals(source)) {
        if (/\p{Script=Han}/u.test(translateText(literal))) {
          untranslated.push(`${relative(root, resolve(root, file))}: ${literal}`);
        }
      }
    }

    expect(untranslated).toEqual([]);
  });
});

function chineseLiterals(source: string): string[] {
  const values = new Set<string>();
  for (const line of source.split("\n")) {
    if (line.includes("{{")) continue;
    const patterns = [
      /"([^"\n]*\p{Script=Han}[^"\n]*)"/gu,
      /'([^'\n]*\p{Script=Han}[^'\n]*)'/gu,
      /`([^`\n]*\p{Script=Han}[^`\n]*)`/gu,
      />\s*([^<>{}\n]*\p{Script=Han}[^<>{}\n]*)\s*</gu,
    ];
    for (const pattern of patterns) {
      for (const match of line.matchAll(pattern)) {
        const text = match[1]
          ?.trim()
          .replace(/\$\{[^}]+\}/g, "1")
          .replace(/^`|`$/g, "")
          .replace(/\s+/g, " ");
        if (text) values.add(text);
      }
    }
  }
  return Array.from(values);
}
