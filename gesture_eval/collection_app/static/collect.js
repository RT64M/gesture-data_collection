for (const link of document.querySelectorAll("[data-lang-switch]")) {
  const url = new URL(window.location.href);
  url.searchParams.set("lang", link.dataset.langSwitch);
  link.href = url.pathname + url.search + url.hash;
}
