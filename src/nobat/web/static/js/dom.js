export function byId(id) {
  const element = document.getElementById(id);
  if (!element) throw new Error(`Missing element: ${id}`);
  return element;
}

export function createElement(tagName, className = "", text = "") {
  const element = document.createElement(tagName);
  if (className) element.className = className;
  if (text) element.textContent = text;
  return element;
}

export function setHidden(element, hidden) {
  element.hidden = hidden;
}

export function setButtonBusy(button, busy, busyLabel = "") {
  const label = button.querySelector(".button-label");
  const spinner = button.querySelector(".spinner");
  if (label && !button.dataset.originalLabel) {
    button.dataset.originalLabel = label.textContent;
  }
  button.disabled = busy;
  button.setAttribute("aria-busy", String(busy));
  if (label) {
    label.textContent = busy && busyLabel ? busyLabel : button.dataset.originalLabel;
  }
  if (spinner) spinner.hidden = !busy;
}

let alertTimer = null;

export function showAlert(message, type = "success") {
  const alert = byId("global-alert");
  alert.textContent = message;
  alert.className = `alert alert-${type}`;
  alert.hidden = false;
  window.clearTimeout(alertTimer);
  alertTimer = window.setTimeout(() => {
    alert.hidden = true;
  }, 6500);
}

export function showFormError(element, message = "") {
  element.textContent = message;
  element.hidden = !message;
}
