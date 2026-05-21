<script setup lang="ts">
import { t } from "@/i18n";

const menuItems = [
  { labelKey: "dashboard", path: "/admin/dashboard" },
  { labelKey: "questionnaireAdmin", path: "/admin/questionnaire" },
  { labelKey: "screenshotsAdmin", path: "/admin/screenshots" },
  { labelKey: "recordsAdmin", path: "/admin/records" },
  { labelKey: "collectionAnalysis", path: "/admin/collection-analysis" },
  { labelKey: "usersAdmin", path: "/admin/users" },
  { labelKey: "evaluate", path: "/admin/evaluate" },
];
</script>

<template>
  <el-container class="atlas-shell admin-shell">
    <el-aside width="280px" class="admin-sidebar">
      <div class="admin-sidebar__inner">
        <div class="atlas-kicker">Gesture Atlas</div>
        <h1 class="atlas-heading admin-sidebar__title">{{ t("researchConsole") }}</h1>
        <p class="atlas-subtle admin-sidebar__copy">{{ t("adminSubtitle") }}</p>
        <el-menu :default-active="$route.path" router class="admin-menu">
          <el-menu-item v-for="item in menuItems" :key="item.path" :index="item.path">{{ t(item.labelKey as any) }}</el-menu-item>
        </el-menu>
      </div>
    </el-aside>
    <el-container>
      <el-header class="admin-topbar">
        <div class="admin-topbar__surface">
          <div class="atlas-kicker">Admin Surface</div>
          <div class="admin-topbar__main">
            <div>
              <h2 class="admin-topbar__title">{{ t("researchConsole") }}</h2>
              <p class="atlas-subtle admin-topbar__copy">{{ t("adminHeroSubtitle") }}</p>
            </div>
            <el-tag effect="dark" color="#0d7a75">FastAPI + Vue</el-tag>
          </div>
        </div>
      </el-header>
      <el-main class="atlas-page">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<style scoped>
.admin-shell {
  display: flex;
}

.admin-sidebar {
  border-right: 1px solid var(--atlas-line);
  background: #fffdf8;
}

.admin-sidebar__inner {
  padding: 24px 20px;
}

.admin-sidebar__title {
  font-size: 34px;
  line-height: 1;
  margin: 8px 0 8px;
}

.admin-sidebar__copy {
  margin: 0 0 20px;
  font-size: 13px;
  line-height: 1.6;
}

.admin-menu {
  border-right: none;
  background: transparent;
}

.admin-topbar {
  height: auto;
  padding: 14px 24px 0;
}

.admin-topbar__surface {
  padding: 14px 18px;
  border: 1px solid var(--atlas-line);
  border-radius: 8px;
  background: #fffdf8;
}

.admin-topbar__main {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  align-items: center;
  flex-wrap: wrap;
}

.admin-topbar__title {
  margin: 4px 0 2px;
  font-size: 20px;
  font-weight: 600;
}

.admin-topbar__copy {
  margin: 0;
  max-width: 640px;
  font-size: 13px;
}

@media (max-width: 900px) {
  .admin-shell {
    flex-direction: column;
  }

  .admin-sidebar {
    width: 100% !important;
    border-right: none;
    border-bottom: 1px solid var(--atlas-line);
  }

  .admin-sidebar__inner {
    padding: 16px;
  }

  .admin-sidebar__title {
    font-size: 28px;
  }
}
</style>
