/* One fresh provider diagnostic per page load. No polling, no cache. */
(function () {
  const root = document.querySelector("[data-provider-diagnostics]");
  if (!(root instanceof HTMLElement)) {
    return;
  }
  const url = root.dataset.providerDiagnosticsUrl;
  if (!url) {
    return;
  }
  const pending = document.querySelector("[data-provider-diagnostics-pending]");
  const errorBox = document.querySelector("[data-provider-diagnostics-error]");

  function showError(message) {
    if (errorBox instanceof HTMLElement) {
      errorBox.textContent = message;
      errorBox.hidden = false;
    }
  }

  function replaceHtml(element, value) {
    if (element instanceof HTMLElement && typeof value === "string") {
      element.innerHTML = value;
    }
  }

  function applyProviderRegion(payload) {
    const select = document.querySelector("[data-provider-select]");
    const modelInput = document.querySelector("[data-model-input]");
    const selected = select instanceof HTMLSelectElement ? select.value : null;
    const modelValue = modelInput instanceof HTMLInputElement ? modelInput.value : null;

    replaceHtml(document.querySelector("[data-provider-region]"), payload.provider_region_html);
    replaceHtml(document.querySelector("[data-model-help-region]"), payload.model_help_html);

    const nextSelect = document.querySelector("[data-provider-select]");
    const nextModelInput = document.querySelector("[data-model-input]");
    if (nextSelect instanceof HTMLSelectElement && selected !== null) {
      nextSelect.value = selected;
    }
    if (nextModelInput instanceof HTMLInputElement && modelValue !== null) {
      nextModelInput.value = modelValue;
    }
    document.dispatchEvent(new CustomEvent("delibra:providers-updated"));
  }

  let failed = false;
  fetch(url, {
    headers: { Accept: "application/json" },
    credentials: "same-origin",
    cache: "no-store",
  })
    .then((response) => {
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }
      return response.json();
    })
    .then((payload) => {
      replaceHtml(document.querySelector("[data-provider-statuses]"), payload.statuses_html);
      applyProviderRegion(payload);
    })
    .catch((error) => {
      failed = true;
      const reason = error instanceof Error ? error.message : String(error);
      showError(`Provider diagnostic unavailable: ${reason}.`);
    })
    .finally(() => {
      if (pending instanceof HTMLElement) {
        if (failed) {
          pending.textContent = "Provider diagnostic unavailable.";
        } else {
          pending.hidden = true;
        }
      }
    });
})();
