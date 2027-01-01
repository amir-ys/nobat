import { api } from "./api.js";
import {
  byId,
  createElement,
  setButtonBusy,
  setHidden,
  showAlert,
  showFormError,
} from "./dom.js";
import {
  STATUS_LABELS,
  WEEKDAYS,
  formatAppointmentDateTime,
  formatNumber,
} from "./format.js";

const SESSION_KEY = "nobat.adminKey";

const state = {
  adminKey: window.sessionStorage.getItem(SESSION_KEY) || "",
  providers: [],
  services: [],
};

const elements = {};

function cacheElements() {
  [
    "admin-connection-state",
    "admin-key-form",
    "admin-key",
    "admin-connect",
    "admin-disconnect",
    "admin-key-error",
    "admin-tools",
    "provider-form",
    "service-form",
    "working-hours-form",
    "working-hours-provider",
    "weekday-options",
    "appointment-status-filter",
    "appointments-loading",
    "appointments-empty",
    "appointments-error",
    "appointments-error-message",
    "appointments-table-wrap",
    "appointments-body",
  ].forEach((id) => {
    elements[id] = byId(id);
  });
}

function setConnected(connected) {
  const pill = elements["admin-connection-state"];
  pill.textContent = connected ? "متصل است" : "متصل نیست";
  pill.classList.toggle("is-connected", connected);
  setHidden(elements["admin-tools"], !connected);
  setHidden(elements["admin-disconnect"], !connected);
  elements["admin-key"].placeholder = connected
    ? "کلید در همین نشست ذخیره شده است"
    : "ADMIN_API_KEY";
}

function renderWeekdays() {
  elements["weekday-options"].replaceChildren(
    ...WEEKDAYS.map((day) => {
      const label = createElement("label", "weekday-option");
      const input = createElement("input");
      input.type = "checkbox";
      input.name = "weekday";
      input.value = String(day.value);
      input.checked = [5, 6, 0, 1, 2].includes(day.value);
      label.append(input, createElement("span", "", day.label));
      return label;
    }),
  );
}

function renderProviderOptions() {
  const select = elements["working-hours-provider"];
  const previous = select.value;
  select.replaceChildren(
    ...state.providers.map((provider) => {
      const option = createElement(
        "option",
        "",
        provider.is_active ? provider.name : `${provider.name} (غیرفعال)`,
      );
      option.value = String(provider.id);
      return option;
    }),
  );
  if ([...select.options].some((option) => option.value === previous)) {
    select.value = previous;
  }
  select.disabled = state.providers.length === 0;
}

async function loadAdminCatalog() {
  const [providers, services] = await Promise.all([
    api.listProviders(state.adminKey),
    api.listServices(state.adminKey),
  ]);
  state.providers = providers;
  state.services = services;
  renderProviderOptions();
}

function nameById(items, id, fallback) {
  return items.find((item) => item.id === id)?.name || fallback;
}

function statusSelect(currentStatus) {
  const select = createElement("select");
  select.setAttribute("aria-label", "وضعیت جدید نوبت");
  Object.entries(STATUS_LABELS).forEach(([value, label]) => {
    const option = createElement("option", "", label);
    option.value = value;
    option.selected = value === currentStatus;
    select.append(option);
  });
  return select;
}

function appointmentRow(appointment) {
  const row = createElement("tr");

  const timeCell = createElement("td");
  timeCell.append(
    createElement("strong", "", formatAppointmentDateTime(appointment)),
    createElement("small", "", `شماره نوبت ${formatNumber(appointment.id)}`),
  );

  const customerCell = createElement("td");
  const phone = createElement("small", "customer-phone", appointment.customer.phone);
  customerCell.append(
    createElement("strong", "", appointment.customer.full_name),
    phone,
  );
  if (appointment.customer.email) {
    customerCell.append(createElement("small", "customer-phone", appointment.customer.email));
  }

  const catalogCell = createElement("td");
  catalogCell.append(
    createElement(
      "strong",
      "",
      nameById(state.services, appointment.service_id, "خدمت حذف‌شده"),
    ),
    createElement(
      "small",
      "",
      nameById(state.providers, appointment.provider_id, "ارائه‌دهنده حذف‌شده"),
    ),
  );
  if (appointment.notes) {
    catalogCell.append(createElement("small", "", appointment.notes));
  }

  const statusCell = createElement("td");
  statusCell.append(
    createElement(
      "span",
      `status-badge status-${appointment.status}`,
      STATUS_LABELS[appointment.status] || appointment.status,
    ),
  );

  const actionCell = createElement("td");
  const actions = createElement("div", "status-actions");
  const select = statusSelect(appointment.status);
  const save = createElement("button", "secondary-button", "ثبت");
  save.type = "button";
  save.addEventListener("click", async () => {
    if (select.value === appointment.status) {
      showAlert("وضعیت نوبت تغییری نکرده است.", "error");
      return;
    }
    save.disabled = true;
    select.disabled = true;
    try {
      await api.updateAppointmentStatus(state.adminKey, appointment.id, select.value);
      showAlert("وضعیت نوبت به‌روزرسانی شد.");
      await loadAppointments();
    } catch (error) {
      showAlert(error.message, "error");
      save.disabled = false;
      select.disabled = false;
    }
  });
  actions.append(select, save);
  actionCell.append(actions);

  row.append(timeCell, customerCell, catalogCell, statusCell, actionCell);
  return row;
}

async function loadAppointments() {
  if (!state.adminKey) return;
  setHidden(elements["appointments-loading"], false);
  setHidden(elements["appointments-empty"], true);
  setHidden(elements["appointments-error"], true);

  try {
    const appointments = await api.listAppointments(
      state.adminKey,
      elements["appointment-status-filter"].value,
    );
    elements["appointments-body"].replaceChildren(
      ...appointments.map(appointmentRow),
    );
    setHidden(elements["appointments-empty"], appointments.length > 0);
    setHidden(elements["appointments-table-wrap"], appointments.length === 0);
  } catch (error) {
    setHidden(elements["appointments-table-wrap"], true);
    setHidden(elements["appointments-error"], false);
    elements["appointments-error-message"].textContent = error.message;
  } finally {
    setHidden(elements["appointments-loading"], true);
  }
}

async function refreshAdminData() {
  await loadAdminCatalog();
  await loadAppointments();
}

async function connect(adminKey) {
  state.adminKey = adminKey;
  await refreshAdminData();
  window.sessionStorage.setItem(SESSION_KEY, adminKey);
  elements["admin-key"].value = "";
  setConnected(true);
}

function disconnect({ announce = true } = {}) {
  state.adminKey = "";
  state.providers = [];
  state.services = [];
  window.sessionStorage.removeItem(SESSION_KEY);
  elements["admin-key"].value = "";
  elements["appointments-body"].replaceChildren();
  setHidden(elements["appointments-table-wrap"], true);
  setConnected(false);
  if (announce) showAlert("اتصال مدیریت قطع و کلید از نشست مرورگر حذف شد.");
}

function optionalText(value) {
  const text = String(value || "").trim();
  return text || undefined;
}

async function withFormBusy(form, action) {
  const button = form.querySelector('button[type="submit"]');
  button.disabled = true;
  try {
    await action();
  } finally {
    button.disabled = false;
  }
}

export function initAdmin({ refreshBookingCatalog }) {
  cacheElements();
  renderWeekdays();
  setConnected(false);

  elements["admin-key-form"].addEventListener("submit", async (event) => {
    event.preventDefault();
    const enteredKey = elements["admin-key"].value.trim();
    const adminKey = enteredKey || state.adminKey;
    if (!adminKey) {
      showFormError(elements["admin-key-error"], "کلید مدیریت را وارد کنید.");
      return;
    }

    showFormError(elements["admin-key-error"]);
    setButtonBusy(elements["admin-connect"], true, "در حال اتصال…");
    try {
      await connect(adminKey);
      showAlert("اتصال مدیریت برقرار شد.");
    } catch (error) {
      state.adminKey = "";
      window.sessionStorage.removeItem(SESSION_KEY);
      setConnected(false);
      showFormError(elements["admin-key-error"], error.message);
    } finally {
      setButtonBusy(elements["admin-connect"], false);
    }
  });

  elements["admin-disconnect"].addEventListener("click", () => disconnect());
  byId("admin-refresh-catalog").addEventListener("click", async () => {
    try {
      await refreshAdminData();
      await refreshBookingCatalog();
      showAlert("فهرست‌ها تازه‌سازی شدند.");
    } catch (error) {
      showAlert(error.message, "error");
    }
  });
  byId("appointments-refresh").addEventListener("click", loadAppointments);
  elements["appointment-status-filter"].addEventListener("change", loadAppointments);

  elements["provider-form"].addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const timezone = String(data.get("timezone") || "Asia/Tehran").trim();
    try {
      Intl.DateTimeFormat("fa-IR", { timeZone: timezone });
    } catch {
      showAlert("منطقه زمانی معتبر نیست؛ نمونه درست: Asia/Tehran", "error");
      return;
    }

    await withFormBusy(form, async () => {
      try {
        await api.createProvider(state.adminKey, {
          name: String(data.get("name")).trim(),
          description: optionalText(data.get("description")),
          timezone,
        });
        form.reset();
        form.elements.timezone.value = "Asia/Tehran";
        await refreshAdminData();
        await refreshBookingCatalog();
        showAlert("ارائه‌دهنده ساخته شد.");
      } catch (error) {
        showAlert(error.message, "error");
      }
    });
  });

  elements["service-form"].addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const price = String(data.get("price") || "").trim();

    await withFormBusy(form, async () => {
      try {
        await api.createService(state.adminKey, {
          name: String(data.get("name")).trim(),
          description: optionalText(data.get("description")),
          duration_minutes: Number(data.get("duration_minutes")),
          ...(price ? { price: Number(price) } : {}),
        });
        form.reset();
        form.elements.duration_minutes.value = "30";
        await refreshAdminData();
        await refreshBookingCatalog();
        showAlert("خدمت ساخته شد.");
      } catch (error) {
        showAlert(error.message, "error");
      }
    });
  });

  elements["working-hours-form"].addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const providerId = Number(data.get("provider_id"));
    const weekdays = data.getAll("weekday").map(Number);
    const startTime = String(data.get("start_time"));
    const endTime = String(data.get("end_time"));

    if (!providerId) {
      showAlert("ابتدا یک ارائه‌دهنده بسازید.", "error");
      return;
    }
    if (weekdays.length === 0) {
      showAlert("دست‌کم یک روز هفته را انتخاب کنید.", "error");
      return;
    }
    if (endTime <= startTime) {
      showAlert("ساعت پایان باید بعد از ساعت شروع باشد.", "error");
      return;
    }

    await withFormBusy(form, async () => {
      let created = 0;
      let firstError = null;
      for (const weekday of weekdays) {
        try {
          await api.createWorkingHours(state.adminKey, providerId, {
            weekday,
            start_time: startTime,
            end_time: endTime,
          });
          created += 1;
        } catch (error) {
          firstError ||= error;
        }
      }

      if (created > 0) {
        await refreshBookingCatalog();
        showAlert(
          firstError
            ? `ساعت کاری برای ${formatNumber(created)} روز ثبت شد؛ بعضی روزها ثبت نشدند.`
            : `ساعت کاری برای ${formatNumber(created)} روز ثبت شد.`,
          firstError ? "error" : "success",
        );
      } else {
        showAlert(firstError?.message || "ثبت ساعت کاری ممکن نشد.", "error");
      }
    });
  });

  if (state.adminKey) {
    connect(state.adminKey).catch(() => {
      disconnect({ announce: false });
      showFormError(
        elements["admin-key-error"],
        "کلید ذخیره‌شده در نشست معتبر نیست؛ دوباره وارد کنید.",
      );
    });
  }
}
