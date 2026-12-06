window.ordersModule = {
  STEPS: ["Pending", "Confirmed", "Preparing", "Ready for Pickup", "Completed"],

  renderStepper(status) {
    if (status === "Cancelled") {
      return `<div class="badge badge-error" style="margin:0.75rem 0;">Order Cancelled</div>`;
    }
    const idx = this.STEPS.indexOf(status);
    return `
      <div class="stepper">
        ${this.STEPS.map((step, i) => {
          const cls = i < idx ? "done" : i === idx ? "current" : "";
          return `<div class="step-item ${cls}">${step}</div>`;
        }).join("")}
      </div>
    `;
  },

  async initStudentDashboard() {
    const user = window.authModule.requireAuth();
    if (!user) return;

    const welcomeEl = document.getElementById("student-welcome");
    const statsEl = document.getElementById("student-stats");
    const notifEl = document.getElementById("notifications-list");
    const activeOrdersEl = document.getElementById("dashboard-active-orders");

    if (welcomeEl) {
      welcomeEl.textContent = `Welcome back, ${user.full_name}`;
    }

    try {
      const [ordRes, notifRes] = await Promise.all([
        window.api.request("/api/orders"),
        window.api.request("/api/notifications"),
      ]);
      const orders = ordRes.data.orders || [];
      const notifications = notifRes.data.notifications || [];
      const active = orders.filter((o) => !["Completed", "Cancelled"].includes(o.order_status));
      const unread = notifications.filter((n) => !n.is_read);

      if (statsEl) {
        statsEl.innerHTML = `
          <div class="card card-gold"><p class="eyebrow">Active Orders</p><h2>${active.length}</h2></div>
          <div class="card"><p class="eyebrow">Total Orders</p><h2>${orders.length}</h2></div>
          <div class="card"><p class="eyebrow">Unread Alerts</p><h2>${unread.length}</h2></div>
          <div class="card"><p class="eyebrow">Cart Items</p><h2>${window.ui.getCartCount()}</h2></div>
        `;
      }

      if (activeOrdersEl) {
        activeOrdersEl.innerHTML = active.length
          ? active
              .slice(0, 3)
              .map((o) => this.renderOrderCard(o))
              .join("")
          : `<div class="empty-state">No active orders right now. <a href="menu.html">Order a meal</a>.</div>`;
        this.bindOrderButtons(activeOrdersEl);
      }

      if (notifEl) {
        notifEl.innerHTML = notifications.length
          ? notifications
              .map(
                (n) => `
              <div class="card" style="padding:0.9rem 1.1rem; border-left:3px solid ${
                n.is_read ? "var(--border-subtle)" : "var(--accent-champagne)"
              };">
                <div style="display:flex; justify-content:space-between; gap:0.75rem; align-items:center;">
                  <p style="font-size:0.9rem;">${window.escapeHtml(n.message)}</p>
                  ${
                    n.is_read
                      ? `<span class="text-muted" style="font-size:0.75rem;">Read</span>`
                      : `<button class="btn btn-outline btn-sm" data-read-notif="${n.id}">Mark Read</button>`
                  }
                </div>
              </div>
            `
              )
              .join("")
          : `<div class="empty-state">No notifications yet.</div>`;

        notifEl.querySelectorAll("[data-read-notif]").forEach((btn) => {
          btn.addEventListener("click", async () => {
            await window.api.request(`/api/notifications/${btn.dataset.readNotif}/read`, {
              method: "PATCH",
            });
            this.initStudentDashboard();
          });
        });
      }
    } catch (err) {
      window.ui.showToast(err.message, "error");
    }
  },

  renderOrderCard(order) {
    const itemsHtml = (order.items || [])
      .map(
        (it) =>
          `<li>${window.escapeHtml(it.food_items?.name || "Item")} x ${it.quantity} — ${window.formatPrice(it.subtotal)}</li>`
      )
      .join("");

    const canCancel = ["Pending", "Confirmed"].includes(order.order_status);
    const needsPayment =
      order.order_status === "Pending" && order.payment?.payment_status !== "paid";
    const code = order.verification?.verification_code || "Pending";

    return `
      <div class="card" style="margin-bottom:1rem;">
        <div style="display:flex; flex-wrap:wrap; justify-content:space-between; gap:0.75rem; align-items:center;">
          <div>
            <p class="eyebrow">Pickup: ${window.escapeHtml(order.pickup_date)} | ${window.escapeHtml(order.pickup_slot)}</p>
            <h3>Order #${window.escapeHtml(order.id.slice(0, 8).toUpperCase())}</h3>
          </div>
          <div style="display:flex; gap:0.5rem; align-items:center;">
            ${window.ui.statusBadge(order.order_status)}
            <strong class="text-gold">${window.formatPrice(order.total_amount)}</strong>
          </div>
        </div>
        ${this.renderStepper(order.order_status)}
        <ul style="padding-left:1.25rem; color:var(--text-muted); margin-bottom:1rem;">${itemsHtml}</ul>
        <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:0.75rem; border-top:1px solid var(--border-subtle); padding-top:0.85rem;">
          <span class="badge badge-gold">Pickup Code: ${window.escapeHtml(code)}</span>
          <div style="display:flex; gap:0.5rem; flex-wrap:wrap;">
            ${
              needsPayment
                ? `<button class="btn btn-primary btn-sm" data-pay-order="${order.id}">Pay Now</button>`
                : ""
            }
            <button class="btn btn-outline btn-sm" data-qr-order="${order.id}">View QR</button>
            ${
              canCancel
                ? `<button class="btn btn-danger btn-sm" data-cancel-order="${order.id}">Cancel Order</button>`
                : ""
            }
            ${
              order.order_status === "Completed"
                ? `<a href="menu.html" class="btn btn-outline btn-sm">Rate Items</a>`
                : ""
            }
          </div>
        </div>
      </div>
    `;
  },

  async initOrdersPage() {
    const user = window.authModule.requireAuth();
    if (!user) return;

    const listEl = document.getElementById("orders-list");
    if (!listEl) return;

    listEl.innerHTML = `<div class="spinner"></div>`;
    try {
      const res = await window.api.request("/api/orders");
      const orders = res.data.orders || [];
      if (!orders.length) {
        listEl.innerHTML = `
          <div class="empty-state">
            <h3>No orders yet</h3>
            <p style="margin:0.5rem 0 1rem;">Pre-order your next break or lunch meal in seconds.</p>
            <a href="menu.html" class="btn btn-primary">Browse Menu</a>
          </div>
        `;
        return;
      }
      listEl.innerHTML = orders.map((o) => this.renderOrderCard(o)).join("");
      this.bindOrderButtons(listEl);
    } catch (err) {
      listEl.innerHTML = `<div class="empty-state text-error">${window.escapeHtml(err.message)}</div>`;
    }
  },

  bindOrderButtons(container) {
    container.querySelectorAll("[data-cancel-order]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const ok = await window.ui.confirmDialog(
          "Cancel Order",
          "Orders can be cancelled up to 30 minutes before the pickup slot starts. Continue?"
        );
        if (!ok) return;
        try {
          const res = await window.api.request(`/api/orders/${btn.dataset.cancelOrder}/cancel`, {
            method: "POST",
            body: { reason: "Cancelled by student" },
          });
          window.ui.showToast(res.message, "success");
          if (document.getElementById("orders-list")) this.initOrdersPage();
          if (document.getElementById("dashboard-active-orders")) this.initStudentDashboard();
        } catch (err) {
          window.ui.showToast(err.message, "error");
        }
      });
    });

    container.querySelectorAll("[data-qr-order]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const modal = document.getElementById("qr-modal");
        const bodyEl = document.getElementById("qr-modal-body");
        if (!modal || !bodyEl) return;
        modal.classList.add("open");
        bodyEl.innerHTML = `<div class="spinner"></div>`;
        try {
          const res = await window.api.request(`/api/orders/${btn.dataset.qrOrder}/qr`);
          bodyEl.innerHTML = `
            <h3>Pickup Verification</h3>
            <p class="text-muted">Show this QR code or code at the canteen counter.</p>
            <div class="qr-box">${res.data.qr_svg}</div>
            <p class="text-gold" style="font-size:1.35rem; font-weight:700; letter-spacing:0.1em;">
              ${window.escapeHtml(res.data.verification_code)}
            </p>
          `;
        } catch (err) {
          bodyEl.innerHTML = `<p class="text-error">${window.escapeHtml(err.message)}</p>`;
        }
      });
    });

    container.querySelectorAll("[data-pay-order]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          const payInit = await window.api.request("/api/payments/create-order", {
            method: "POST",
            body: { order_id: btn.dataset.payOrder },
          });
          window.cartModule.openRazorpayModal(btn.dataset.payOrder, payInit.data);
        } catch (err) {
          window.ui.showToast(err.message, "error");
        }
      });
    });
  },
};
