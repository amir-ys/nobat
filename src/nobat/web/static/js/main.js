import { initAdmin } from "./admin.js";
import { initBooking } from "./booking.js";
import { byId } from "./dom.js";

const booking = initBooking();
initAdmin({ refreshBookingCatalog: booking.loadCatalog });

function showView(view, { updateHash = true } = {}) {
  const isAdmin = view === "admin";
  byId("booking-view").hidden = isAdmin;
  byId("admin-view").hidden = !isAdmin;

  document.querySelectorAll("[data-view-target]").forEach((button) => {
    const isActive = button.dataset.viewTarget === view;
    button.classList.toggle("is-active", isActive);
    if (button.classList.contains("nav-button")) {
      if (isActive) button.setAttribute("aria-current", "page");
      else button.removeAttribute("aria-current");
    }
  });

  if (updateHash) {
    history.replaceState(null, "", isAdmin ? "#admin" : "#booking");
  }
  window.scrollTo({ top: 0, behavior: "smooth" });
}

document.querySelectorAll("[data-view-target]").forEach((button) => {
  button.addEventListener("click", () => showView(button.dataset.viewTarget));
});

showView(window.location.hash === "#admin" ? "admin" : "booking", {
  updateHash: false,
});
booking.loadCatalog();
