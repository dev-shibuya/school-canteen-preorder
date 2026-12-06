window.ui = {
  showToast(message, type = "info") {
    let container = document.getElementById("toast-container");
    if (!container) {
      container = document.createElement("div");
      container.id = "toast-container";
      container.className = "toast-container";
      document.body.appendChild(container);
    }

    const toast = document.createElement("div");
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);

    setTimeout(() => {
      toast.remove();
    }, 3600);
  },

  getCartCount() {
    try {
      const cart = JSON.parse(localStorage.getItem("canteen_cart") || "[]");
      return cart.reduce((sum, item) => sum + Number(item.quantity || 0), 0);
    } catch {
      return 0;
    }
  },

  renderNavbar(activePage = "") {
    const header = document.getElementById("navbar-mount");
    if (!header) return;

    const user = window.api.getUser();
    const role = user?.role || null;
    const cartCount = this.getCartCount();

    let dashboardLink = "";
    if (role === "student") {
      dashboardLink = `<a href="student-dashboard.html" class="nav-link ${activePage === "dashboard" ? "active" : ""}">Dashboard</a>`;
    } else if (role === "staff") {
      dashboardLink = `<a href="staff-dashboard.html" class="nav-link ${activePage === "staff" ? "active" : ""}">Staff Portal</a>`;
    } else if (role === "admin") {
      dashboardLink = `<a href="staff-dashboard.html" class="nav-link ${activePage === "staff" ? "active" : ""}">Staff Portal</a>
                       <a href="admin-dashboard.html" class="nav-link ${activePage === "admin" ? "active" : ""}">Admin</a>`;
    }

    const authSection = user
      ? `<a href="orders.html" class="nav-link ${activePage === "orders" ? "active" : ""}">Orders</a>
         <a href="profile.html" class="nav-link ${activePage === "profile" ? "active" : ""}">${window.escapeHtml(user.full_name)}</a>
         <button type="button" id="logout-btn" class="btn btn-outline btn-sm">Logout</button>`
      : `<a href="login.html" class="nav-link ${activePage === "login" ? "active" : ""}">Login</a>
         <a href="register.html" class="btn btn-primary btn-sm">Register</a>`;

    header.innerHTML = `
      <nav class="navbar">
        <div class="container navbar-inner">
          <a href="index.html" class="brand">
            <span class="brand-mark">OD</span>
            <span>OBSIDIAN CANTEEN</span>
          </a>

          <button type="button" class="nav-toggle" id="nav-toggle-btn" aria-label="Toggle menu">&#9776;</button>

          <div class="nav-links" id="nav-links-menu">
            <a href="index.html" class="nav-link ${activePage === "home" ? "active" : ""}">Home</a>
            <a href="menu.html" class="nav-link ${activePage === "menu" ? "active" : ""}">Menu</a>
            ${dashboardLink}
            ${authSection}
            <a href="cart.html" class="cart-pill">
              Cart <span class="count-badge" id="nav-cart-count">${cartCount}</span>
            </a>
          </div>
        </div>
      </nav>
    `;

    const toggleBtn = document.getElementById("nav-toggle-btn");
    const menuEl = document.getElementById("nav-links-menu");
    if (toggleBtn && menuEl) {
      toggleBtn.addEventListener("click", () => menuEl.classList.toggle("open"));
    }

    const logoutBtn = document.getElementById("logout-btn");
    if (logoutBtn) {
      logoutBtn.addEventListener("click", async () => {
        try {
          await window.api.request("/api/auth/logout", { method: "POST" });
        } catch {
          // Clear client session even if token already expired
        }
        window.api.clearSession();
        window.ui.showToast("Logged out successfully.", "success");
        setTimeout(() => {
          window.location.href = "login.html";
        }, 400);
      });
    }
  },

  updateCartBadge() {
    const badge = document.getElementById("nav-cart-count");
    if (badge) {
      badge.textContent = String(this.getCartCount());
    }
  },

  statusBadge(status) {
    const s = String(status || "Pending");
    const map = {
      Pending: "badge-warning",
      Confirmed: "badge-gold",
      Preparing: "badge-umber",
      "Ready for Pickup": "badge-success",
      Completed: "badge-success",
      Cancelled: "badge-error",
      paid: "badge-success",
      pending: "badge-warning",
      failed: "badge-error",
    };
    return `<span class="badge ${map[s] || "badge-gold"}">${window.escapeHtml(s)}</span>`;
  },

  confirmDialog(title, message) {
    return new Promise((resolve) => {
      const backdrop = document.createElement("div");
      backdrop.className = "modal-backdrop open";
      backdrop.innerHTML = `
        <div class="modal-box">
          <h3>${window.escapeHtml(title)}</h3>
          <p class="text-muted" style="margin: 0.85rem 0 1.4rem;">${window.escapeHtml(message)}</p>
          <div style="display:flex; gap:0.75rem; justify-content:flex-end;">
            <button type="button" class="btn btn-outline btn-sm" id="dlg-cancel">Cancel</button>
            <button type="button" class="btn btn-primary btn-sm" id="dlg-ok">Confirm</button>
          </div>
        </div>
      `;
      document.body.appendChild(backdrop);

      backdrop.querySelector("#dlg-cancel").onclick = () => {
        backdrop.remove();
        resolve(false);
      };
      backdrop.querySelector("#dlg-ok").onclick = () => {
        backdrop.remove();
        resolve(true);
      };
    });
  },
};
