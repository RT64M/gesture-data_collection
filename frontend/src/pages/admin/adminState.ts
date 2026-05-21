import { ref } from "vue";
import { ElMessage } from "element-plus/es/components/message/index";

export function useAdminLoadState() {
  const loading = ref(false);
  const error = ref("");

  async function run(task: () => Promise<void>, fallback: string) {
    loading.value = true;
    error.value = "";
    try {
      await task();
    } catch (caught) {
      error.value = errorMessage(caught, fallback);
      ElMessage.error(error.value);
    } finally {
      loading.value = false;
    }
  }

  return { loading, error, run };
}

export function errorMessage(caught: unknown, fallback: string): string {
  if (caught instanceof Error && caught.message) return caught.message;
  return fallback;
}
