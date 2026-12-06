window.adminModule = {
  async init() {
    const user = window.authModule.requireAuth(["admin"]);
    if (!user) return;

    this.bindTabs();
    this.bindSettingsForm();
    this.bindSlotForm();
    await Promise.all([
      this.loadDashboard(),
      this.loadAllOrders(),
      this.loadUsers(),
      this.loadPayments(),
      this.loadSettings(),
      this.loadSlots(),
      this.loadReviews(),
    ]);
  },

  bindTabs() {
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
        document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
        btn.classList.add("active");
        document.getElementById(btn.dataset.tab)?.classList.add("active");
      });
    });
  },

  async loadDashboard() {
    const kpiEl = document.getElementById("admin-kpis");
    const popEl = document.getElementById("admin-popular-items");
    const wasteEl = document.getElementById("admin-wastage-alerts");
    if (!kpiEl) return;

    try {
      const res = await window.api.request("/api/admin/dashboard");
      const { stats, users_summary, popular_items, wastage_and_stock_alerts } = res.data;

      kpiEl.innerHTML = `
        <div class="card card-gold"><p class="eyebrow">Daily Revenue</p><h2>${window.formatPrice(stats.daily.revenue)}</h2><p class="text-muted">${stats.daily.orders} orders</p></div>
        <div class="card"><p class="eyebrow">Weekly Revenue</p><h2>${window.formatPrice(stats.weekly.revenue)}</h2><p class="text-muted">${stats.weekly.orders} orders</p></div>
        <div class="card"><p class="eyebrow">Monthly Revenue</p><h2>${window.formatPrice(stats.monthly.revenue)}</h2><p class="text-muted">${stats.monthly.orders} orders</p></div>
        <div class="card"><p class="eyebrow">Accounts</p><h2>${users_summary.student + users_summary.staff + users_summary.admin}</h2><p class="text-muted">${users_summary.student} students, ${users_summary.staff} staff</p></div>
      `;

      popEl.innerHTML = popular_items.length
        ? popular_items
            .map(
              (p) => `
          <tr>
            <td><strong>${window.escapeHtml(p.name)}</strong></td>
            <td>${p.total_ordered}</td>
            <td class="text-gold">${window.formatPrice(p.revenue)}</td>
          </tr>`
            )
            .join("")
        : `<tr><td colspan="3" class="text-muted">No completed sales data yet.</td></tr>`;

      wasteEl.innerHTML = wastage_and_stock_alerts.length
        ? wastage_and_stock_alerts
            .map(
              (w) => `
          <div class="card" style="margin-bottom:0.65rem; padding:0.9rem;">
            <strong>${window.escapeHtml(w.name)}</strong> — Stock: ${w.stock_quantity} | Recent Demand: ${w.recent_orders}
            <p class="text-gold" style="font-size:0.85rem;">${window.escapeHtml(w.alert)}</p>
          </div>`
            )
            .join("")
        : `<p class="text-muted">All stock and demand levels look balanced.</p>`;
    } catch (err) {
      kpiEl.innerHTML = `<div class="card text-error">${window.escapeHtml(err.message)}</div>`;
    }
  },

  async loadAllOrders() {
    const tbody = document.getElementById("admin-orders-table");
    if (!tbody) return;
    try {
      const res = await window.api.request("/api/admin/orders");
      const orders = res.data.orders || [];
      tbody.innerHTML = orders.length
        ? orders
            .map((o) => {
              const items = (o.order_items || [])
                .map((i) => `${window.escapeHtml(i.food_items?.name || "Item")} x${i.quantity}`)
                .join(", ");
              return `
                <tr>
                  <td>${window.escapeHtml(o.profiles?.full_name || "-")}<br /><small class="text-muted">${window.escapeHtml(o.profiles?.email || "")}</small></td>
                  <td>${window.escapeHtml(o.pickup_date)}<br /><small class="text-gold">${window.escapeHtml(o.pickup_slot)}</small></td>
                  <td>${items}</td>
                  <td class="text-gold">${window.formatPrice(o.total_amount)}</td>
                  <td>${window.ui.statusBadge(o.order_status)}</td>
                </tr>`;
            })
            .join("")
        : `<tr><td colspan="5" class="text-muted">No orders recorded yet.</td></tr>`;
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="5" class="text-error">${window.escapeHtml(err.message)}</td></tr>`;
    }
  },

  async loadUsers() {
    const tbody = document.getElementById("admin-users-table");
    if (!tbody) return;
    try {
      const res = await window.api.request("/api/admin/users");
      const users = res.data.users || [];
      tbody.innerHTML = users
        .map(
          (u) => `
        <tr>
          <td>${window.escapeHtml(u.full_name)}</td>
          <td>${window.escapeHtml(u.email)}</td>
          <td>
            <select class="form-control" data-role-uid="${u.id}" style="padding:0.3rem;">
              <option value="student" ${u.role === "student" ? "selected" : ""}>student</option>
              <option value="staff" ${u.role === "staff" ? "selected" : ""}>staff</option>
              <option value="admin" ${u.role === "admin" ? "selected" : ""}>admin</option>
            </select>
          </td>
          <td>${u.is_active ? `<span class="badge badge-success">Active</span>` : `<span class="badge badge-error">Disabled</span>`}</td>
          <td>
            <button class="btn btn-outline btn-sm" data-status-uid="${u.id}" data-next="${!u.is_active}">
              ${u.is_active ? "Deactivate" : "Activate"}
            </button>
          </td>
        </tr>
      `
        )
        .join("");

      tbody.querySelectorAll("[data-role-uid]").forEach((sel) =>
        sel.addEventListener("change", async () => {
          try {
            await window.api.request(`/api/admin/users/${sel.dataset.roleUid}/role`, {
              method: "PATCH",
              body: { role: sel.value },
            });
            window.ui.showToast("Role updated.", "success");
            this.loadDashboard();
          } catch (err) {
            window.ui.showToast(err.message, "error");
            this.loadUsers();
          }
        })
      );

      tbody.querySelectorAll("[data-status-uid]").forEach((btn) =>
        btn.addEventListener("click", async () => {
          try {
            await window.api.request(`/api/admin/users/${btn.dataset.statusUid}/status`, {
              method: "PATCH",
              body: { is_active: btn.dataset.next === "true" },
            });
            window.ui.showToast("User status updated.", "success");
            this.loadUsers();
          } catch (err) {
            window.ui.showToast(err.message, "error");
          }
        })
      );
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="5" class="text-error">${window.escapeHtml(err.message)}</td></tr>`;
    }
  },

  async loadPayments() {
    const tbody = document.getElementById("admin-payments-table");
    if (!tbody) return;
    try {
      const res = await window.api.request("/api/admin/payments");
      const list = res.data.payments || [];
      tbody.innerHTML = list.length
        ? list
            .map(
              (p) => `
          <tr>
            <td>${window.escapeHtml(p.profiles?.full_name || "-")}</td>
            <td>${window.formatPrice(p.amount)}</td>
            <td>${window.ui.statusBadge(p.payment_status)}</td>
            <td><code>${window.escapeHtml(p.razorpay_order_id || "-")}</code></td>
            <td><code>${window.escapeHtml(p.razorpay_payment_id || "-")}</code></td>
          </tr>`
            )
            .join("")
        : `<tr><td colspan="5" class="text-muted">No payment records found.</td></tr>`;
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="5" class="text-error">${window.escapeHtml(err.message)}</td></tr>`;
    }
  },

  async loadSettings() {
    try {
      const res = await window.api.request("/api/admin/settings");
      const map = Object.fromEntries((res.data.settings || []).map((s) => [s.key, s.value]));
      document.getElementById("set-cancel-mins").value = map.cancellation_cutoff_minutes || "30";
      document.getElementById("set-preorder-mins").value = map.preorder_cutoff_minutes || "15";
      document.getElementById("set-advance-days").value = map.max_advance_days || "7";
      document.getElementById("set-canteen-open").value = map.canteen_open || "true";
    } catch {
      // Ignore until loaded
    }
  },

  bindSettingsForm() {
    const form = document.getElementById("admin-settings-form");
    if (!form) return;
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await window.api.request("/api/admin/settings", {
          method: "PUT",
          body: {
            settings: {
              cancellation_cutoff_minutes: document.getElementById("set-cancel-mins").value,
              preorder_cutoff_minutes: document.getElementById("set-preorder-mins").value,
              max_advance_days: document.getElementById("set-advance-days").value,
              canteen_open: document.getElementById("set-canteen-open").value,
            },
          },
        });
        window.ui.showToast("System settings saved!", "success");
      } catch (err) {
        window.ui.showToast(err.message, "error");
      }
    });
  },

  async loadSlots() {
    const tbody = document.getElementById("admin-slots-table");
    if (!tbody) return;
    try {
      const res = await window.api.request("/api/admin/pickup-slots");
      const slots = res.data.pickup_slots || [];
      tbody.innerHTML = slots
        .map(
          (s) => `
        <tr>
          <td><strong>${window.escapeHtml(s.slot_name)}</strong></td>
          <td>${s.start_time.slice(0, 5)} – ${s.end_time.slice(0, 5)}</td>
          <td>${s.max_capacity}</td>
          <td>${s.is_active ? `<span class="badge badge-success">Active</span>` : `<span class="badge badge-error">Paused</span>`}</td>
          <td>
            <button class="btn btn-outline btn-sm" data-slot-id="${s.id}" data-active="${!s.is_active}">
              ${s.is_active ? "Pause" : "Activate"}
            </button>
          </td>
        </tr>`
        )
        .join("");

      tbody.querySelectorAll("[data-slot-id]").forEach((btn) =>
        btn.addEventListener("click", async () => {
          await window.api.request(`/api/admin/pickup-slots/${btn.dataset.slotId}`, {
            method: "PUT",
            body: { is_active: btn.dataset.active === "true" },
          });
          this.loadSlots();
        })
      );
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="5" class="text-error">${window.escapeHtml(err.message)}</td></tr>`;
    }
  },

  bindSlotForm() {
    const form = document.getElementById("admin-slot-form");
    if (!form) return;
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await window.api.request("/api/admin/pickup-slots", {
          method: "POST",
          body: {
            slot_name: document.getElementById("slot-name").value.trim(),
            start_time: document.getElementById("slot-start").value,
            end_time: document.getElementById("slot-end").value,
            max_capacity: Number(document.getElementById("slot-cap").value),
          },
        });
        window.ui.showToast("Pickup slot added.", "success");
        form.reset();
        this.loadSlots();
      } catch (err) {
        window.ui.showToast(err.message, "error");
      }
    });
  },

  async loadReviews() {
    const tbody = document.getElementById("admin-reviews-table");
    if (!tbody) return;
    try {
      const res = await window.api.request("/api/admin/reviews");
      const reviews = res.data.reviews || [];
      tbody.innerHTML = reviews.length
        ? reviews
            .map(
              (r) => `
          <tr>
            <td>${window.escapeHtml(r.food_items?.name || "-")}</td>
            <td>${window.escapeHtml(r.profiles?.full_name || "-")}</td>
            <td class="text-gold">★ ${r.rating}</td>
            <td>${window.escapeHtml(r.comment || "")}</td>
            <td><button class="btn btn-danger btn-sm" data-del-rev="${r.id}">Delete</button></td>
          </tr>`
            )
            .join("")
        : `<tr><td colspan="5" class="text-muted">No customer feedback yet.</td></tr>`;

      tbody.querySelectorAll("[data-del-rev]").forEach((btn) =>
        btn.addEventListener("click", async () => {
          await window.api.request(`/api/admin/reviews/${btn.dataset.delRev}`, {
            method: "DELETE",
          });
          window.ui.showToast("Review removed.", "success");
          this.loadReviews();
        })
      );
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="5" class="text-error">${window.escapeHtml(err.message)}</td></tr>`;
    }
  },
};
