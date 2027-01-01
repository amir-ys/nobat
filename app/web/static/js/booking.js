import { api } from "./api.js";
import { byId, createElement, setButtonBusy, setHidden, showFormError } from "./dom.js";
import {
  formatAppointmentDateTime,
  formatDuration,
  formatJalaliDate,
  formatJalaliDay,
  formatJalaliYear,
  formatNumber,
  formatPrice,
  formatTime,
  formatWeekday,
  isValidEmail,
  isValidPhone,
  normalizePhone,
  relativeDayLabel,
  upcomingDates,
} from "./format.js";

const state = {
  providers: [],
  services: [],
  provider: null,
  service: null,
  date: null,
  slot: null,
  timezone: "Asia/Tehran",
  slotRequest: 0,
};

const elements = {};

function cacheElements() {
  [
    "catalog-loading",
    "catalog-empty",
    "catalog-error",
    "catalog-error-message",
    "catalog-content",
    "service-options",
    "provider-options",
    "date-options",
    "slot-context",
    "slot-loading",
    "slot-empty",
    "slot-error",
    "slot-error-message",
    "slot-options",
    "booking-form",
    "booking-form-error",
    "booking-submit",
    "booking-workspace",
    "booking-success",
    "success-copy",
    "success-details",
    "summary-service",
    "summary-provider",
    "summary-date",
    "summary-time",
    "summary-duration",
    "summary-price",
  ].forEach((id) => {
    elements[id] = byId(id);
  });
}

function selectedById(items, id) {
  return items.find((item) => item.id === Number(id)) || null;
}

function choiceCard({ name, item, title, description, meta }) {
  const label = createElement("label", "choice-card");
  const input = createElement("input");
  input.type = "radio";
  input.name = name;
  input.value = String(item.id);
  input.checked =
    name === "service" ? state.service?.id === item.id : state.provider?.id === item.id;

  const titleElement = createElement("span", "choice-title", title);
  label.append(input, titleElement);
  if (description) {
    label.append(createElement("span", "choice-description", description));
  }
  if (meta.length) {
    const metaElement = createElement("span", "choice-meta");
    meta.forEach((value) => metaElement.append(createElement("span", "meta-pill", value)));
    label.append(metaElement);
  }
  return label;
}

function renderCatalog() {
  elements["service-options"].replaceChildren(
    ...state.services.map((service) =>
      choiceCard({
        name: "service",
        item: service,
        title: service.name,
        description: service.description || "خدمت قابل رزرو آنلاین",
        meta: [formatDuration(service.duration_minutes), formatPrice(service.price)],
      }),
    ),
  );

  elements["provider-options"].replaceChildren(
    ...state.providers.map((provider) =>
      choiceCard({
        name: "provider",
        item: provider,
        title: provider.name,
        description: provider.description || "ارائه‌دهنده خدمت",
        meta: [provider.timezone === "Asia/Tehran" ? "وقت تهران" : provider.timezone],
      }),
    ),
  );
}

function renderDates() {
  const dates = upcomingDates(state.timezone, 14);
  if (!state.date || !dates.includes(state.date)) state.date = dates[0];

  elements["date-options"].replaceChildren(
    ...dates.map((date) => {
      const button = createElement("button", "date-button");
      button.type = "button";
      button.dataset.date = date;
      button.setAttribute("aria-pressed", String(date === state.date));
      button.setAttribute(
        "aria-label",
        formatJalaliDate(date, { weekday: true, year: true }),
      );
      button.append(
        createElement("span", "", relativeDayLabel(date, state.timezone)),
        createElement("strong", "", formatJalaliDay(date)),
        createElement(
          "small",
          "",
          relativeDayLabel(date, state.timezone) === formatWeekday(date)
            ? formatJalaliYear(date)
            : formatWeekday(date),
        ),
      );
      return button;
    }),
  );
}

function updateSummary() {
  elements["summary-service"].textContent = state.service?.name || "انتخاب نشده";
  elements["summary-provider"].textContent = state.provider?.name || "انتخاب نشده";
  elements["summary-date"].textContent = state.date
    ? formatJalaliDate(state.date, { weekday: true, year: true })
    : "انتخاب نشده";
  elements["summary-time"].textContent = state.slot
    ? `ساعت ${formatTime(state.slot.starts_at, state.timezone)}`
    : "انتخاب نشده";
  elements["summary-duration"].textContent = state.service
    ? formatDuration(state.service.duration_minutes)
    : "—";
  elements["summary-price"].textContent = state.service
    ? formatPrice(state.service.price)
    : "—";
  elements["slot-context"].textContent =
    state.provider && state.service
      ? `${state.provider.name} · ${state.service.name}`
      : "";
}

function setSlotState({ loading = false, empty = false, error = "" } = {}) {
  setHidden(elements["slot-loading"], !loading);
  setHidden(elements["slot-empty"], !empty);
  setHidden(elements["slot-error"], !error);
  if (error) elements["slot-error-message"].textContent = error;
}

async function loadSlots() {
  state.slot = null;
  updateSummary();
  elements["slot-options"].replaceChildren();

  if (!state.provider || !state.service || !state.date) {
    setSlotState({ empty: true });
    return;
  }

  const requestId = ++state.slotRequest;
  setSlotState({ loading: true });
  try {
    const availability = await api.getAvailability(
      state.provider.id,
      state.service.id,
      state.date,
    );
    if (requestId !== state.slotRequest) return;

    state.timezone = availability.timezone || state.provider.timezone;
    const slots = availability.slots || [];
    setSlotState({ empty: slots.length === 0 });
    elements["slot-options"].replaceChildren(
      ...slots.map((slot) => {
        const button = createElement(
          "button",
          "slot-button",
          formatTime(slot.starts_at, state.timezone),
        );
        button.type = "button";
        button.dataset.startsAt = slot.starts_at;
        button.setAttribute("aria-pressed", "false");
        button.setAttribute(
          "aria-label",
          `ساعت ${formatTime(slot.starts_at, state.timezone)}`,
        );
        button.addEventListener("click", () => selectSlot(slot, button));
        return button;
      }),
    );
  } catch (error) {
    if (requestId !== state.slotRequest) return;
    setSlotState({ error: error.message });
  }
  updateSummary();
}

function selectSlot(slot, selectedButton) {
  state.slot = slot;
  elements["slot-options"]
    .querySelectorAll(".slot-button")
    .forEach((button) => button.setAttribute("aria-pressed", String(button === selectedButton)));
  showFormError(elements["booking-form-error"]);
  updateSummary();
}

async function loadCatalog() {
  setHidden(elements["catalog-loading"], false);
  setHidden(elements["catalog-empty"], true);
  setHidden(elements["catalog-error"], true);
  setHidden(elements["catalog-content"], true);

  try {
    const [providers, services] = await Promise.all([
      api.listProviders(),
      api.listServices(),
    ]);
    state.providers = providers;
    state.services = services;
    state.provider =
      selectedById(providers, state.provider?.id) || providers[0] || null;
    state.service = selectedById(services, state.service?.id) || services[0] || null;
    state.timezone = state.provider?.timezone || "Asia/Tehran";

    const hasCatalog = providers.length > 0 && services.length > 0;
    setHidden(elements["catalog-loading"], true);
    setHidden(elements["catalog-empty"], hasCatalog);
    setHidden(elements["catalog-content"], !hasCatalog);
    renderCatalog();
    renderDates();
    updateSummary();
    await loadSlots();
  } catch (error) {
    setHidden(elements["catalog-loading"], true);
    setHidden(elements["catalog-error"], false);
    elements["catalog-error-message"].textContent = error.message;
    renderDates();
    setSlotState({ empty: true });
    updateSummary();
  }
}

function formValue(id) {
  return byId(id).value.trim();
}

function validateBooking() {
  const name = formValue("customer-name");
  const phone = normalizePhone(formValue("customer-phone"));
  const email = formValue("customer-email");

  if (!state.service || !state.provider) {
    return "ابتدا خدمت و ارائه‌دهنده را انتخاب کنید.";
  }
  if (!state.slot) return "یک ساعت خالی انتخاب کنید.";
  if (name.length < 2) return "نام و نام خانوادگی را کامل وارد کنید.";
  if (!isValidPhone(phone)) {
    return "شماره موبایل معتبر نیست؛ آن را با ۰۹ یا کد کشور وارد کنید.";
  }
  if (email && !isValidEmail(email)) return "نشانی ایمیل معتبر نیست.";
  return "";
}

function successDetail(label, value) {
  const wrapper = createElement("div");
  wrapper.append(createElement("dt", "", label), createElement("dd", "", value));
  return wrapper;
}

function showSuccess(appointment) {
  elements["success-copy"].textContent =
    `شماره نوبت شما ${formatNumber(appointment.id)} است. این شماره را نگه دارید.`;
  elements["success-details"].replaceChildren(
    successDetail("شماره نوبت", formatNumber(appointment.id)),
    successDetail("خدمت", state.service.name),
    successDetail("ارائه‌دهنده", state.provider.name),
    successDetail("زمان", formatAppointmentDateTime(appointment)),
  );
  setHidden(elements["booking-workspace"], true);
  setHidden(elements["booking-success"], false);
  elements["booking-success"].scrollIntoView({ behavior: "smooth", block: "start" });
}

async function submitBooking(event) {
  event.preventDefault();
  const validationError = validateBooking();
  if (validationError) {
    showFormError(elements["booking-form-error"], validationError);
    return;
  }

  const email = formValue("customer-email");
  const notes = formValue("booking-notes");
  const payload = {
    provider_id: state.provider.id,
    service_id: state.service.id,
    starts_at: state.slot.starts_at,
    customer: {
      full_name: formValue("customer-name"),
      phone: normalizePhone(formValue("customer-phone")),
      ...(email ? { email } : {}),
    },
    ...(notes ? { notes } : {}),
  };

  showFormError(elements["booking-form-error"]);
  setButtonBusy(elements["booking-submit"], true, "در حال ثبت نوبت…");
  try {
    const appointment = await api.createAppointment(payload);
    showSuccess(appointment);
  } catch (error) {
    showFormError(elements["booking-form-error"], error.message);
    if (error.status === 409) await loadSlots();
  } finally {
    setButtonBusy(elements["booking-submit"], false);
  }
}

function bindEvents() {
  elements["catalog-content"].addEventListener("change", async (event) => {
    const input = event.target;
    if (!(input instanceof HTMLInputElement)) return;
    if (input.name === "service") {
      state.service = selectedById(state.services, input.value);
    }
    if (input.name === "provider") {
      state.provider = selectedById(state.providers, input.value);
      state.timezone = state.provider?.timezone || "Asia/Tehran";
      renderDates();
    }
    updateSummary();
    await loadSlots();
  });

  elements["date-options"].addEventListener("click", async (event) => {
    const button = event.target.closest(".date-button");
    if (!button) return;
    state.date = button.dataset.date;
    renderDates();
    updateSummary();
    await loadSlots();
  });

  byId("catalog-retry").addEventListener("click", loadCatalog);
  byId("slot-retry").addEventListener("click", loadSlots);
  elements["booking-form"].addEventListener("submit", submitBooking);
  byId("new-booking").addEventListener("click", async () => {
    setHidden(elements["booking-success"], true);
    setHidden(elements["booking-workspace"], false);
    await loadSlots();
    byId("booking-title").scrollIntoView({ behavior: "smooth" });
  });
}

export function initBooking() {
  cacheElements();
  bindEvents();
  renderDates();
  updateSummary();
  return {
    loadCatalog,
    getCatalog: () => ({ providers: state.providers, services: state.services }),
  };
}
