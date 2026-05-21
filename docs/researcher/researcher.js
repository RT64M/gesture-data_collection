const sections = [...document.querySelectorAll(".research-panel")];
const railItems = [...document.querySelectorAll(".rail-item")];
const runStatus = document.querySelector("#runStatus");
const runProgress = document.querySelector("#runProgress");
const openProviderButton = document.querySelector("#openProviderButton");
const providerSettingsCard = document.querySelector("#providerSettingsCard");

function setSection(sectionId) {
  sections.forEach((section) => section.classList.toggle("is-active", section.id === sectionId));
  railItems.forEach((item) => item.classList.toggle("is-active", item.dataset.section === sectionId));
  if (sectionId === "runs") simulateRunProgress();
}

function simulateRunProgress() {
  const labels = ["Live Progress", "Queued", "Scoring targets", "Report ready"];
  let index = 0;
  let progress = 0;
  runStatus.textContent = labels[index];
  runProgress.style.width = "0%";

  const timer = setInterval(() => {
    index += 1;
    progress += 34;
    runStatus.textContent = labels[index] || labels[labels.length - 1];
    runProgress.style.width = `${Math.min(progress, 100)}%`;
    if (index >= labels.length - 1) clearInterval(timer);
  }, 360);
}

railItems.forEach((item) => {
  item.addEventListener("click", () => setSection(item.dataset.section));
});

document.querySelectorAll("[data-next]").forEach((button) => {
  button.addEventListener("click", () => setSection(button.dataset.next));
});

openProviderButton.addEventListener("click", () => {
  setSection("dashboard");
  providerSettingsCard.scrollIntoView({ behavior: "smooth", block: "center" });
  providerSettingsCard.animate(
    [
      { outline: "0 solid rgba(230, 186, 80, 0)" },
      { outline: "6px solid rgba(230, 186, 80, 0.55)" },
      { outline: "0 solid rgba(230, 186, 80, 0)" },
    ],
    { duration: 900, easing: "ease-out" },
  );
});
