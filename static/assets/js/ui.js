/*
  Suntech ERP — UI behaviour (replaces bootstrap.js / metisMenu / app.min.js / SweetAlert2).
  No dependencies. Loaded once by templates/base/base.html.

  Sidebar   [data-sidebar-toggle]  [data-sidebar-close]  .nav-group > [data-nav-toggle]
  Dropdown  .dropdown > [data-dropdown-toggle] + .dropdown-menu
  Tabs      [data-tabs] > .tab[data-tab-target="#panelId"]  (panels: .tab-panel)
            fires 'tab:shown' on the tab (bubbles), detail = { panel }
  Modal     uiModal.open(id) / uiModal.close(id)  [data-modal-open="id"]  [data-modal-close]
            .modal#id > .modal-overlay + .modal-dialog; fires 'modal:open' / 'modal:close'
  Toast     uiToast(message, tone = success|error|warning|info, { timeout })
  Confirm   uiConfirm({ tone: save|edit|delete|info|warning, title, text, confirmText, cancelText })
            → Promise<boolean>
            uiAlert({ tone, title, text, confirmText }) → Promise<void>
            <form data-confirm="save|edit|delete" data-confirm-title data-confirm-text
                  data-confirm-button> → confirms before submitting, then prevents double submit.
*/
(function () {
  "use strict";

  var DESKTOP = window.matchMedia("(min-width: 1024px)");
  var root = document.documentElement;
  var activeDialog = null;

  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }
  window.uiEscape = esc;

  /* ------------------------------------------------------------ sidebar */
  function closeMobileSidebar() { document.body.classList.remove("sidebar-open"); }

  function saveCollapsed(collapsed) {
    try { localStorage.setItem("ui.sidebarCollapsed", collapsed ? "1" : "0"); } catch (err) {}
  }

  document.addEventListener("click", function (e) {
    var toggle = e.target.closest("[data-sidebar-toggle]");
    if (toggle) {
      e.preventDefault();
      if (DESKTOP.matches) {
        saveCollapsed(root.classList.toggle("sidebar-collapsed"));
      } else {
        document.body.classList.toggle("sidebar-open");
      }
      return;
    }
    if (e.target.closest("[data-sidebar-close]")) { closeMobileSidebar(); return; }

    var groupToggle = e.target.closest("[data-nav-toggle]");
    if (groupToggle) {
      e.preventDefault();
      var group = groupToggle.closest(".nav-group");
      // Icon rail: expand the sidebar first so the sub-menu is visible.
      if (DESKTOP.matches && root.classList.contains("sidebar-collapsed")) {
        root.classList.remove("sidebar-collapsed");
        saveCollapsed(false);
        group.classList.add("is-open");
        groupToggle.setAttribute("aria-expanded", "true");
        return;
      }
      var willOpen = !group.classList.contains("is-open");
      document.querySelectorAll(".nav-group.is-open").forEach(function (g) {
        if (g !== group) {
          g.classList.remove("is-open");
          var t = g.querySelector("[data-nav-toggle]");
          if (t) t.setAttribute("aria-expanded", "false");
        }
      });
      group.classList.toggle("is-open", willOpen);
      groupToggle.setAttribute("aria-expanded", willOpen ? "true" : "false");
    }
  });

  DESKTOP.addEventListener("change", closeMobileSidebar);

  /* ----------------------------------------------------------- dropdowns */
  function closeDropdowns(except) {
    document.querySelectorAll(".dropdown.is-open").forEach(function (d) {
      if (d !== except) {
        d.classList.remove("is-open");
        var t = d.querySelector("[data-dropdown-toggle]");
        if (t) t.setAttribute("aria-expanded", "false");
      }
    });
  }

  document.addEventListener("click", function (e) {
    var toggle = e.target.closest("[data-dropdown-toggle]");
    if (toggle) {
      e.preventDefault();
      var dd = toggle.closest(".dropdown");
      closeDropdowns(dd);
      var open = dd.classList.toggle("is-open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      return;
    }
    if (!e.target.closest(".dropdown-menu")) closeDropdowns(null);
  });

  /* ---------------------------------------------------------------- tabs */
  function showTab(tab) {
    var list = tab.closest("[data-tabs]");
    if (!list) return;
    list.querySelectorAll("[data-tab-target]").forEach(function (t) {
      var active = t === tab;
      t.classList.toggle("is-active", active);
      t.setAttribute("aria-selected", active ? "true" : "false");
      var panel = document.querySelector(t.getAttribute("data-tab-target"));
      if (panel) panel.classList.toggle("is-active", active);
    });
    var shown = document.querySelector(tab.getAttribute("data-tab-target"));
    tab.dispatchEvent(new CustomEvent("tab:shown", { bubbles: true, detail: { panel: shown } }));
  }
  window.uiShowTab = function (tabOrSelector) {
    var tab = typeof tabOrSelector === "string" ? document.querySelector(tabOrSelector) : tabOrSelector;
    if (tab) showTab(tab);
  };

  document.addEventListener("click", function (e) {
    var tab = e.target.closest("[data-tabs] [data-tab-target]");
    if (tab) { e.preventDefault(); showTab(tab); }
  });

  /* --------------------------------------------------------------- modal */
  var openModals = [];

  function lockScroll() { document.body.style.overflow = (openModals.length || activeDialog) ? "hidden" : ""; }

  var uiModal = {
    open: function (id) {
      var m = typeof id === "string" ? document.getElementById(id) : id;
      if (!m || m.classList.contains("is-open")) return;
      m._returnFocus = document.activeElement;
      m.classList.add("is-open");
      m.setAttribute("aria-hidden", "false");
      openModals.push(m);
      lockScroll();
      m.dispatchEvent(new CustomEvent("modal:open", { bubbles: true }));
    },
    close: function (id) {
      var m = typeof id === "string" ? document.getElementById(id) : id;
      if (!m || !m.classList.contains("is-open")) return;
      m.classList.remove("is-open");
      m.setAttribute("aria-hidden", "true");
      openModals = openModals.filter(function (x) { return x !== m; });
      lockScroll();
      if (m._returnFocus && m._returnFocus.focus) m._returnFocus.focus();
      m.dispatchEvent(new CustomEvent("modal:close", { bubbles: true }));
    },
  };
  window.uiModal = uiModal;

  document.addEventListener("click", function (e) {
    var opener = e.target.closest("[data-modal-open]");
    if (opener) { e.preventDefault(); uiModal.open(opener.getAttribute("data-modal-open")); return; }
    var closer = e.target.closest("[data-modal-close]");
    if (closer) { e.preventDefault(); uiModal.close(closer.closest(".modal")); return; }
    if (e.target.classList && e.target.classList.contains("modal-overlay")) {
      var m = e.target.closest(".modal");
      if (m && !m.hasAttribute("data-static") && !m.hasAttribute("data-dialog-root")) uiModal.close(m);
    }
  });

  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    if (activeDialog) return; // the confirm dialog handles its own Esc
    if (openModals.length) { uiModal.close(openModals[openModals.length - 1]); return; }
    closeDropdowns(null);
    closeMobileSidebar();
  });

  /* --------------------------------------------------------------- toast */
  var TOAST_ICONS = { success: "fa-check", error: "fa-exclamation", warning: "fa-exclamation-triangle", info: "fa-info" };

  function toastStack() {
    var s = document.getElementById("toast-stack");
    if (!s) {
      s = document.createElement("div");
      s.id = "toast-stack";
      s.className = "toast-stack";
      s.setAttribute("aria-live", "polite");
      document.body.appendChild(s);
    }
    return s;
  }

  function dismissToast(t) {
    if (!t || t._leaving) return;
    t._leaving = true;
    t.classList.add("is-leaving");
    setTimeout(function () { t.remove(); }, 220);
  }

  function armToast(t) {
    var tone = t.getAttribute("data-tone") || "info";
    var timeout = t.hasAttribute("data-timeout") ? parseInt(t.getAttribute("data-timeout"), 10)
                : (tone === "error" ? 0 : 5000);
    if (timeout > 0) setTimeout(function () { dismissToast(t); }, timeout);
  }

  window.uiToast = function (message, tone, opts) {
    tone = TOAST_ICONS[tone] ? tone : (tone === "danger" ? "error" : "info");
    opts = opts || {};
    var t = document.createElement("div");
    t.className = "toast toast-" + tone;
    t.setAttribute("role", tone === "error" ? "alert" : "status");
    t.setAttribute("data-tone", tone);
    if (opts.timeout != null) t.setAttribute("data-timeout", opts.timeout);
    t.innerHTML =
      '<span class="toast-icon"><i class="fa ' + TOAST_ICONS[tone] + '"></i></span>' +
      '<div class="min-w-0 flex-1 pt-1 leading-5">' + esc(message) + "</div>" +
      '<button type="button" class="btn btn-icon size-7" data-toast-close aria-label="Close"><i class="fa fa-times"></i></button>';
    toastStack().appendChild(t);
    armToast(t);
    return t;
  };

  document.addEventListener("click", function (e) {
    var c = e.target.closest("[data-toast-close]");
    if (c) dismissToast(c.closest(".toast"));
  });

  /* ------------------------------------------------------ confirm dialog */
  var TONES = {
    save:    { icon: "fa-check",                title: "Save this record?",   text: "Please check the details before saving.", button: "Yes, save",   btn: "btn-primary" },
    edit:    { icon: "fa-pencil",               title: "Update this record?", text: "Your changes will be saved.",             button: "Yes, update", btn: "btn-warning" },
    delete:  { icon: "fa-trash",                title: "Delete this record?", text: "This cannot be undone.",                  button: "Yes, delete", btn: "btn-danger" },
    warning: { icon: "fa-exclamation-triangle", title: "Are you sure?",       text: "",                                        button: "OK",          btn: "btn-warning" },
    info:    { icon: "fa-info",                 title: "Please confirm",      text: "",                                        button: "OK",          btn: "btn-primary" },
    success: { icon: "fa-check",                title: "Done",                text: "",                                        button: "OK",          btn: "btn-success" },
  };

  function openDialog(opts, isAlert) {
    opts = opts || {};
    var tone = TONES[opts.tone] ? opts.tone : (isAlert ? "warning" : "save");
    var cfg = TONES[tone];
    var title = opts.title || cfg.title;
    var text = opts.text != null ? opts.text : cfg.text;
    var confirmText = opts.confirmText || (isAlert ? "OK" : cfg.button);
    var cancelText = opts.cancelText || "Cancel";

    return new Promise(function (resolve) {
      var returnFocus = document.activeElement;
      var wrap = document.createElement("div");
      wrap.className = "modal is-open tone-" + tone;
      wrap.setAttribute("data-dialog-root", "");
      wrap.setAttribute("role", "alertdialog");
      wrap.setAttribute("aria-modal", "true");
      wrap.setAttribute("aria-labelledby", "ui-dialog-title");
      wrap.innerHTML =
        '<div class="modal-overlay"></div>' +
        '<div class="modal-dialog max-w-md p-6 text-center">' +
          '<div class="confirm-icon"><i class="fa ' + cfg.icon + '"></i></div>' +
          '<h3 class="mt-5 text-base font-semibold text-slate-900" id="ui-dialog-title">' + esc(title) + "</h3>" +
          (text ? '<p class="mt-2 text-sm leading-6 text-slate-500">' + esc(text) + "</p>" : "") +
          '<div class="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-center">' +
            (isAlert ? "" : '<button type="button" class="btn btn-secondary sm:min-w-28" data-dialog="cancel">' + esc(cancelText) + "</button>") +
            '<button type="button" class="btn ' + cfg.btn + ' sm:min-w-28" data-dialog="ok">' + esc(confirmText) + "</button>" +
          "</div>" +
        "</div>";
      document.body.appendChild(wrap);
      activeDialog = wrap;
      lockScroll();

      var okBtn = wrap.querySelector('[data-dialog="ok"]');
      var buttons = Array.prototype.slice.call(wrap.querySelectorAll("button"));
      okBtn.focus();

      function finish(result) {
        document.removeEventListener("keydown", onKey, true);
        activeDialog = null;
        wrap.remove();
        lockScroll();
        if (returnFocus && returnFocus.focus) { try { returnFocus.focus({ preventScroll: true }); } catch (err) {} }
        resolve(isAlert ? undefined : result);
      }

      function onKey(e) {
        if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); finish(false); }
        else if (e.key === "Enter" && document.activeElement && document.activeElement.getAttribute("data-dialog") !== "cancel") {
          e.preventDefault(); e.stopPropagation(); finish(true);
        } else if (e.key === "Tab") {
          var i = buttons.indexOf(document.activeElement);
          var next = e.shiftKey ? (i <= 0 ? buttons.length - 1 : i - 1) : (i + 1) % buttons.length;
          e.preventDefault();
          buttons[next].focus();
        }
      }
      document.addEventListener("keydown", onKey, true);

      wrap.addEventListener("click", function (e) {
        var b = e.target.closest("[data-dialog]");
        if (b) { finish(b.getAttribute("data-dialog") === "ok"); return; }
        if (e.target.classList.contains("modal-overlay")) finish(false);
      });
    });
  }

  window.uiConfirm = function (opts) { return openDialog(opts, false); };
  window.uiAlert = function (opts) { return openDialog(opts, true); };

  /* ---------------------------------- declarative <form data-confirm> */
  function busy(btn) {
    if (!btn) return;
    if (btn.tagName === "INPUT") { btn.disabled = true; return; }
    btn._html = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span>' + (btn.textContent.trim() ? " Please wait…" : "");
  }

  document.addEventListener("submit", function (e) {
    var form = e.target;
    if (!(form instanceof HTMLFormElement) || !form.hasAttribute("data-confirm")) return;
    if (e.defaultPrevented) return; // a page check (e.g. "add at least one item") already stopped it

    var submitter = e.submitter || null;
    if (form._confirmed) {
      form._confirmed = false;
      setTimeout(function () { busy(submitter || form.querySelector('[type="submit"]')); }, 0);
      return;
    }

    e.preventDefault();
    uiConfirm({
      tone: form.getAttribute("data-confirm") || "save",
      title: form.getAttribute("data-confirm-title") || undefined,
      text: form.hasAttribute("data-confirm-text") ? form.getAttribute("data-confirm-text") : undefined,
      confirmText: form.getAttribute("data-confirm-button") || undefined,
    }).then(function (ok) {
      if (!ok) return;
      form._confirmed = true;
      if (form.requestSubmit) {
        if (submitter && submitter.form === form) form.requestSubmit(submitter);
        else form.requestSubmit();
      } else {
        form.submit();
      }
    });
  });

  // Back/forward cache: re-enable buttons left in the "Please wait…" state.
  window.addEventListener("pageshow", function (e) {
    if (!e.persisted) return;
    document.querySelectorAll("button[disabled]").forEach(function (b) {
      if (b._html != null) { b.innerHTML = b._html; b.disabled = false; }
    });
  });

  /* ----------------------------------------------------------- startup */
  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("#toast-stack .toast").forEach(armToast);
  });
})();
