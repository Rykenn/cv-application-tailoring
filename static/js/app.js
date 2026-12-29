/* ==========================================================================
   Global PyHAT Helpers — Basecoat Re-init, Theme Toggle, Clipboard, Auto-Save Flush
   ========================================================================== */

(function () {
  // 1. Theme initialisation & toggle (system preference + manual override)
  const THEME_KEY = "cv_tailor_theme";

  function applyTheme(mode) {
    const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    const isDark = mode === "dark" || (mode === "system" && prefersDark);
    document.documentElement.classList.toggle("dark", isDark);
    document.documentElement.dataset.themeMode = mode;
  }

  const savedTheme = localStorage.getItem(THEME_KEY) || "system";
  applyTheme(savedTheme);

  if (window.matchMedia) {
    window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
      if ((localStorage.getItem(THEME_KEY) || "system") === "system") {
        applyTheme("system");
      }
    });
  }

  window.cvApp = {
    toggleTheme() {
      const currentlyDark = document.documentElement.classList.contains("dark");
      const next = currentlyDark ? "light" : "dark";
      localStorage.setItem(THEME_KEY, next);
      applyTheme(next);
      const btn = document.getElementById("theme-toggle-label");
      if (btn) btn.textContent = next === "dark" ? "Light" : "Dark";
    },

    async copyText(text, triggerEl) {
      if (!text) return;
      try {
        await navigator.clipboard.writeText(text);
        if (triggerEl) {
          const prev = triggerEl.dataset.prevLabel || triggerEl.textContent.trim();
          triggerEl.dataset.prevLabel = prev;
          triggerEl.textContent = "Copied";
          setTimeout(() => {
            triggerEl.textContent = prev;
          }, 1400);
        }
      } catch (err) {
        console.error("Clipboard copy failed:", err);
      }
    },

    copyFromId(elementId, triggerEl) {
      const el = document.getElementById(elementId);
      if (!el) return;
      const value = "value" in el ? el.value : el.textContent;
      this.copyText(value || "", triggerEl);
    },

    async flushTailorIfDirty() {
      if (window.__tailorFlush && typeof window.__tailorFlush === "function") {
        await window.__tailorFlush();
      }
    },
  };

  // 2. Re-initialise Basecoat UI widgets after every HTMX swap (required by DESIGN.md)
  document.addEventListener("htmx:afterSwap", function () {
    if (window.basecoat && typeof window.basecoat.initAll === "function") {
      window.basecoat.initAll();
    }
  });

  // 3. Flush pending debounced Tailor CV saves before navigating tabs or closing page
  document.addEventListener("htmx:beforeRequest", function (evt) {
    const target = evt.detail && evt.detail.elt;
    if (target && target.dataset && target.dataset.flushTailor === "true") {
      if (window.__tailorFlushSync && typeof window.__tailorFlushSync === "function") {
        window.__tailorFlushSync();
      }
    }
  });

  window.addEventListener("beforeunload", function () {
    if (window.__tailorFlushSync && typeof window.__tailorFlushSync === "function") {
      window.__tailorFlushSync();
    }
  });

  document.addEventListener("DOMContentLoaded", function () {
    if (window.basecoat && typeof window.basecoat.initAll === "function") {
      window.basecoat.initAll();
    }
    const btn = document.getElementById("theme-toggle-label");
    if (btn) {
      btn.textContent = document.documentElement.classList.contains("dark") ? "Light" : "Dark";
    }
  });
})();
