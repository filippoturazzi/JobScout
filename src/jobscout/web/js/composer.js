// The pinned composer used by every view: a textarea with a submit button.
// Enter submits, Shift+Enter adds a line; empty text never submits.
import { h, mount } from "./dom.js";
import { icon } from "./icons.js";

// An attached file is enough by itself.
export function shouldSubmit(text, { disabled, file = null } = {}) {
  return !disabled && (Boolean(file) || String(text).trim().length > 0);
}

// running: a search is in flight. The field stays open, so a refinement can be typed: the
// button is Stop (onStop) while the field is empty and Send once it has text.
// attach: { label, removeLabel, accept, hint, placeholder, onChange }: a file can be picked or
// dropped, shown as a chip that can be removed; onSubmit then gets it as its second argument.
// placeholder replaces the field's while a file is attached.
// stopping: the Stop was sent and the Stop button waits, disabled, for the run to end.
export function composer({ placeholder = "", disabled = false, locked: lockedIn = false, multiline = false, submitLabel = "", submitIcon = null, primary = true, highlight = false, onSubmit, running = false, stopping = false, stopLabel = "", onStop, attach = null } = {}) {
  const locked = lockedIn;
  let isDisabled = disabled;
  const field = h("textarea", {
    class: "composer__field",
    rows: multiline ? 3 : 1,
    placeholder,
    "aria-label": placeholder,
    disabled: locked,
  });
  // The submit is the round, icon-only Send; its words stay for screen readers and the tooltip.
  const stop = running
    ? h(
        "button",
        {
          class: "js-btn js-send js-send--stop",
          type: "button",
          title: stopLabel,
          disabled: stopping,
          onclick: () => {
            if (!stopping && onStop) onStop();
          },
        },
        icon("square", 14),
        h("span", { class: "sr-only" }, stopLabel),
      )
    : null;
  const label = h("span", { class: "sr-only" }, submitLabel);
  const button = h(
    "button",
    {
      class: `js-btn js-send${primary ? "" : " js-send--quiet"}`,
      type: "submit",
      title: submitLabel,
      disabled: isDisabled || locked,
    },
    icon(submitIcon || "arrow-up", 18),
    label,
  );
  // While running, only one of Stop and Send shows: Send once there is text to send.
  function syncRunning() {
    if (!stop) return;
    const typed = String(field.value || "").trim().length > 0;
    stop.hidden = typed;
    button.hidden = !typed;
  }
  field.addEventListener("input", syncRunning);
  syncRunning();
  // The attachment: a native file input behind a button, so it works by keyboard too.
  let file = null;
  const fileSlot = attach ? h("div", { class: "composer__file", hidden: true }) : null;
  const picker = attach
    ? h("input", { type: "file", accept: attach.accept, hidden: true, "aria-hidden": "true", tabindex: "-1" })
    : null;
  const attachButton = attach
    ? h(
        "button",
        { class: "js-btn js-btn--ghost composer__attach", type: "button", title: attach.label, disabled: isDisabled || locked, onclick: () => picker.click() },
        icon("paperclip", 16),
        attach.label,
      )
    : null;
  function setFile(next) {
    file = next || null;
    const words = file && attach.placeholder ? attach.placeholder : placeholder;
    field.setAttribute("placeholder", words);
    field.setAttribute("aria-label", words);
    if (attach.onChange) attach.onChange(file);
    fileSlot.hidden = !file;
    mount(
      fileSlot,
      file
        ? [
            h(
              "span",
              { class: "composer__chip text-body-sm" },
              icon("file-text", 16),
              h("span", { class: "composer__filename" }, file.name),
              h(
                "button",
                {
                  class: "js-btn js-btn--ghost js-icon-btn js-icon-btn--sm composer__remove",
                  type: "button",
                  title: attach.removeLabel,
                  "aria-label": attach.removeLabel,
                  onclick: () => {
                    if (isDisabled) return;
                    setFile(null);
                    attachButton.focus();
                  },
                },
                icon("x", 14),
              ),
            ),
            h("p", { class: "text-body-sm composer__hint" }, attach.hint),
          ]
        : null,
    );
  }
  function attachFile(next) {
    if (!next || isDisabled || locked) return;
    setFile(next);
    field.focus();
  }
  if (picker) {
    picker.addEventListener("change", () => {
      attachFile(picker.files && picker.files[0]);
      picker.value = ""; // so the same file can be picked again after being removed
    });
  }

  const el = h(
    "form",
    { class: `js-pref composer${multiline ? " composer--multiline" : ""}${highlight ? " js-highlight" : ""}`, novalidate: true },
    fileSlot,
    field,
    picker,
    h("div", { class: "js-pref__foot composer__foot" }, locked ? icon("lock") : attachButton || h("span", {}), stop, button),
  );

  function submit() {
    if (!shouldSubmit(field.value, { disabled: isDisabled || locked, file })) return;
    if (onSubmit) onSubmit(field.value.trim(), file);
  }
  el.addEventListener("submit", (event) => {
    event.preventDefault();
    submit();
  });
  field.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      submit();
    }
  });

  return {
    el,
    attachFile,
    // Dropping a file anywhere on `target` attaches it. Without this, one dropped beside the
    // field makes the browser leave the page to open it.
    acceptDrops: (target) => {
      const carriesFiles = (event) => Boolean(event.dataTransfer) && [...event.dataTransfer.types].includes("Files");
      const mark = (on) => el.setAttribute("data-dropping", String(on));
      target.addEventListener("dragover", (event) => {
        if (!carriesFiles(event)) return;
        event.preventDefault();
        mark(!isDisabled && !locked);
      });
      target.addEventListener("dragleave", (event) => {
        if (!target.contains(event.relatedTarget)) mark(false);
      });
      target.addEventListener("drop", (event) => {
        if (!carriesFiles(event)) return;
        event.preventDefault();
        mark(false);
        attachFile(event.dataTransfer.files[0]);
      });
    },
    // end: put the caret after the text (a redraw rebuilt the field under the user's typing).
    focus: ({ end = false } = {}) => {
      field.focus();
      if (end && typeof field.setSelectionRange === "function") {
        const n = String(field.value || "").length;
        field.setSelectionRange(n, n);
      }
    },
    hasFocus: () => typeof document !== "undefined" && document.activeElement === field,
    getText: () => field.value,
    setText: (s) => {
      field.value = s;
      syncRunning();
    },
    setPlaceholder: (s) => {
      field.setAttribute("placeholder", s);
      field.setAttribute("aria-label", s);
    },
    setDisabled: (b) => {
      isDisabled = b;
      for (const control of [button, attachButton]) {
        if (!control) continue;
        if (b || locked) control.setAttribute("disabled", "");
        else control.removeAttribute("disabled");
      }
    },
    setSubmitLabel: (s) => {
      label.textContent = s;
      button.setAttribute("title", s);
    },
  };
}
