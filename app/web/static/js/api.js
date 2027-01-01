const STATUS_MESSAGES = {
  400: "درخواست قابل انجام نیست. اطلاعات را بررسی و دوباره تلاش کنید.",
  401: "کلید مدیریت درست نیست یا دسترسی کافی وجود ندارد.",
  403: "اجازه انجام این کار را ندارید.",
  404: "اطلاعات درخواستی پیدا نشد؛ شاید حذف یا غیرفعال شده باشد.",
  409: "این زمان تازه رزرو شده است. لطفاً ساعت دیگری انتخاب کنید.",
  422: "بعضی اطلاعات کامل یا معتبر نیست. فرم را بررسی کنید.",
  503: "سامانه در حال حاضر آماده پاسخ‌گویی نیست. کمی بعد دوباره تلاش کنید.",
};

export class ApiError extends Error {
  constructor(message, status = 0, detail = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

function validationMessage(detail) {
  if (!Array.isArray(detail) || detail.length === 0) return null;
  return "بعضی اطلاعات کامل یا معتبر نیست. فرم را بررسی کنید.";
}

async function readPayload(response) {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}

export async function apiRequest(path, options = {}) {
  const { adminKey = "", body, headers = {}, ...fetchOptions } = options;
  const requestHeaders = { Accept: "application/json", ...headers };

  if (body !== undefined) requestHeaders["Content-Type"] = "application/json";
  if (adminKey) requestHeaders["X-API-Key"] = adminKey;

  let response;
  try {
    response = await fetch(path, {
      ...fetchOptions,
      headers: requestHeaders,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(
      "ارتباط با سامانه برقرار نشد. اتصال اینترنت را بررسی و دوباره تلاش کنید.",
    );
  }

  const payload = await readPayload(response);
  if (response.ok) return payload;

  const detail = payload?.detail;
  const message =
    validationMessage(detail) ||
    STATUS_MESSAGES[response.status] ||
    "خطایی پیش آمد. لطفاً دوباره تلاش کنید.";
  throw new ApiError(message, response.status, detail);
}

export const api = {
  listProviders(adminKey = "") {
    const query = adminKey ? "?include_inactive=true&limit=100" : "?limit=100";
    return apiRequest(`/providers${query}`, { adminKey });
  },

  listServices(adminKey = "") {
    const query = adminKey ? "?include_inactive=true&limit=100" : "?limit=100";
    return apiRequest(`/services${query}`, { adminKey });
  },

  getAvailability(providerId, serviceId, date) {
    const query = new URLSearchParams({
      provider_id: String(providerId),
      service_id: String(serviceId),
      date,
    });
    return apiRequest(`/availability?${query}`);
  },

  createAppointment(payload) {
    return apiRequest("/appointments", { method: "POST", body: payload });
  },

  listAppointments(adminKey, status = "") {
    const query = new URLSearchParams({ limit: "100" });
    if (status) query.set("status", status);
    return apiRequest(`/appointments?${query}`, { adminKey });
  },

  createProvider(adminKey, payload) {
    return apiRequest("/providers", { method: "POST", body: payload, adminKey });
  },

  createService(adminKey, payload) {
    return apiRequest("/services", { method: "POST", body: payload, adminKey });
  },

  createWorkingHours(adminKey, providerId, payload) {
    return apiRequest(`/providers/${providerId}/working-hours`, {
      method: "POST",
      body: payload,
      adminKey,
    });
  },

  updateAppointmentStatus(adminKey, appointmentId, status) {
    return apiRequest(`/appointments/${appointmentId}/status`, {
      method: "PATCH",
      body: { status },
      adminKey,
    });
  },
};
