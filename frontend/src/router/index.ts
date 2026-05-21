import { createRouter, createWebHistory } from "vue-router";

const AdminLayout = () => import("@/layouts/AdminLayout.vue");
const CollectLayout = () => import("@/layouts/CollectLayout.vue");
const AdminDashboardPage = () => import("@/pages/admin/AdminDashboardPage.vue");
const AdminQuestionnaireTemplatesPage = () => import("@/pages/admin/AdminQuestionnaireTemplatesPage.vue");
const AdminScreenshotsPage = () => import("@/pages/admin/AdminScreenshotsPage.vue");
const AdminRecordsPage = () => import("@/pages/admin/AdminRecordsPage.vue");
const AdminUsersPage = () => import("@/pages/admin/AdminUsersPage.vue");
const AdminCollectionAnalysisPage = () => import("@/pages/admin/AdminCollectionAnalysisPage.vue");
const AdminEvaluatePage = () => import("@/pages/admin/AdminEvaluatePage.vue");
const AdminEvaluationRunsPage = () => import("@/pages/admin/AdminEvaluationRunsPage.vue");
const AdminEvaluationRunDetailPage = () => import("@/pages/admin/AdminEvaluationRunDetailPage.vue");
const AdminEvaluationRunLivePage = () => import("@/pages/admin/AdminEvaluationRunLivePage.vue");
const CollectHomePage = () => import("@/pages/collect/CollectHomePage.vue");
const CollectSessionPage = () => import("@/pages/collect/CollectSessionPage.vue");
const CollectQuestionnairePage = () => import("@/pages/collect/CollectQuestionnairePage.vue");
const CollectReviewPage = () => import("@/pages/collect/CollectReviewPage.vue");

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", redirect: "/admin/dashboard" },
    {
      path: "/admin",
      component: AdminLayout,
      children: [
        { path: "", redirect: "/admin/dashboard" },
        { path: "dashboard", component: AdminDashboardPage },
        { path: "questionnaire", component: AdminQuestionnaireTemplatesPage },
        { path: "screenshots", component: AdminScreenshotsPage },
        { path: "records", component: AdminRecordsPage },
        { path: "collection-analysis", component: AdminCollectionAnalysisPage },
        { path: "users", component: AdminUsersPage },
        { path: "evaluate", component: AdminEvaluatePage },
        { path: "evaluate/runs", component: AdminEvaluationRunsPage },
        { path: "evaluate/runs/:runId/live", component: AdminEvaluationRunLivePage, props: true },
        { path: "evaluate/runs/:runId", component: AdminEvaluationRunDetailPage, props: true },
      ],
    },
    {
      path: "/collect",
      component: CollectLayout,
      children: [
        { path: "", component: CollectHomePage },
        { path: "session/:sessionId", component: CollectSessionPage, props: true },
        { path: "cross-evaluation/:sessionId/:taskId", component: CollectSessionPage, props: true },
        { path: "retake/:sessionId/:itemId", component: CollectSessionPage, props: true },
        { path: "questionnaire/:userId", component: CollectQuestionnairePage, props: true },
        { path: "review/:sessionId", component: CollectReviewPage, props: true },
      ],
    },
  ],
});

export default router;
