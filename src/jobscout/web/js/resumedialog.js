// The text of the attached résumé, as it was sent to the model.
import { h } from "./dom.js";
import { t } from "./i18n.js";

export function openResumeDialog({ filename, text }) {
  const close = h("button", { class: "js-btn js-btn--secondary", type: "button", onclick: () => dialog.close() }, t("close"));
  const dialog = h(
    "dialog",
    {
      class: "em rd",
      "aria-labelledby": "rd-title",
      onclick: (e) => { if (e.target === dialog) dialog.close(); },
      onclose: () => dialog.remove(),
    },
    h("h2", { class: "text-h2 em-title", id: "rd-title" }, filename),
    h("p", { class: "text-body-sm rd-note" }, t("resume_sent_note")),
    // Focusable, so the keyboard can scroll it.
    h("div", { class: "text-body-sm rd-text", tabindex: "0", role: "region", "aria-label": filename }, text),
    h("div", { class: "em-actions" }, close),
  );
  document.body.appendChild(dialog);
  dialog.showModal();
  close.focus();
}
