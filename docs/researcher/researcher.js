const sections = [...document.querySelectorAll(".research-panel")];
const railItems = [...document.querySelectorAll(".rail-item")];
const statusPill = document.querySelector("#report .status-pill");
const simulateRunButton = document.querySelector("#simulateRunButton");

function setSection(sectionId) {
  sections.forEach((section) => section.classList.toggle("is-active", section.id === sectionId));
  railItems.forEach((item) => item.classList.toggle("is-active", item.dataset.section === sectionId));
}

railItems.forEach((item) => {
  item.addEventListener("click", () => setSection(item.dataset.section));
});

document.querySelectorAll("[data-next]").forEach((button) => {
  button.addEventListener("click", () => setSection(button.dataset.next));
});

document.querySelectorAll("[data-section-target]").forEach((button) => {
  button.addEventListener("click", () => setSection(button.dataset.sectionTarget));
});

simulateRunButton.addEventListener("click", () => {
  const labels = ["Mock provider data", "Queued locally", "Scoring sample", "Report refreshed"];
  let index = 0;
  simulateRunButton.disabled = true;
  statusPill.textContent = labels[index];

  const timer = setInterval(() => {
    index += 1;
    statusPill.textContent = labels[index] || labels[labels.length - 1];
    if (index >= labels.length - 1) {
      clearInterval(timer);
      simulateRunButton.disabled = false;
    }
  }, 420);
});
