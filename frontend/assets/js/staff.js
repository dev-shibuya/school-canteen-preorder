window.staffModule = {
  menuItemsCache: [],

  async init() {
    const user = window.authModule.requireAuth(["staff", "admin"]);
    if (!user) return;

    this.bindTabs();
    this.bindVerifyForm();
    this.bindMenuForm();
    this.bindEditForm();
    this.bindCategoryForm();
    await Promise.all([
      this.loadSalesSummary(),
      this.loadPickupSlotFilter(),
      this.loadOrders(),
      this.loadMenuManagement(),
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

    const statusFilter = document.getElementById("staff-status-filter");
    const dateFilter = document.getElementById("staff-date-filter");
    const slotFilter = document.getElementById("staff-slot-filter");
    const clearBtn = document.getElementById("staff-clear-filters");

    if (statusFilter) statusFilter.addEventListener("change", () => this.loadOrders());
    if (dateFilter) dateFilter.addEventListener("change", () => this.loadOrders());
    if (slotFilter) slotFilter.addEventListener("change", () => this.loadOrders());
    if (clearBtn) {
      clearBtn.addEventListener("click", () => {
        if (statusFilter) statusFilter.value = "all";
        if (dateFilter) dateFilter.value = "";
        if (slotFilter) slotFilter.value = "all";
        this.loadOrders();
      });
    }
  },

  async loadPickupSlotFilter() {
    const slotFilter = document.getElementById("staff-slot-filter");
    if (!slotFilter) return;
    try {
      const res = await window.api.request("/api/menu/pickup-slots");
      const slots = res.data.pickup_slots || [];
      slotFilter.innerHTML =
        `<option value="all">All Pickup Slots</option>` +
        slots
          .map(
            (s) =>
              `<option value="${s.id}">${window.escapeHtml(s.slot_name)} (${s.start_time.slice(0, 5)})</option>`
          )
          .join("");
    } catch {
      // Ignore if offline
    }
  },

  async loadSalesSummary() {
    const el = document.getElementById("staff-sales-kpis");
    if (!el) return;
    try {
      const res = await window.api.request("/api/staff/sales-summary");
      const s = res.data;
      el.innerHTML = `
        <div class="card card-gold"><p class="eyebrow">Today's Orders</p><h2>${s.total_orders_today}</h2></div>
        <div class="card"><p class="eyebrow">Completed</p><h2>${s.completed_orders_today}</h2></div>
        <div class="card"><p class="eyebrow">Active Queue</p><h2>${s.pending_or_active_today}</h2></div>
        <div class="card card-gold"><p class="eyebrow">Today's Revenue</p><h2>${window.formatPrice(s.estimated_revenue_today)}</h2></div>
      `;
    } catch (err) {
      el.innerHTML = `<div class="card text-error">${window.escapeHtml(err.message)}</div>`;
    }
  },

  async loadOrders() {
    const container = document.getElementById("staff-orders-list");
    const statusFilter = document.getElementById("staff-status-filter")?.value || "all";
    const dateFilter = document.getElementById("staff-date-filter")?.value || "";
    const slotFilter = document.getElementById("staff-slot-filter")?.value || "all";
    if (!container) return;

    container.innerHTML = `<div class="spinner"></div>`;
    try {
      const qs = new URLSearchParams({ status: statusFilter, pickup_slot_id: slotFilter });
      if (dateFilter) qs.set("pickup_date", dateFilter);
      const res = await window.api.request(`/api/staff/orders?${qs.toString()}`);
      const orders = res.data.orders || [];
      if (!orders.length) {
        container.innerHTML = `<div class="empty-state">No orders found for this filter.</div>`;
        return;
      }

      const nextMap = {
        Pending: "Confirmed",
        Confirmed: "Preparing",
        Preparing: "Ready for Pickup",
        "Ready for Pickup": "Completed",
      };

      container.innerHTML = orders
        .map((o) => {
          const nextStatus = nextMap[o.order_status];
          const items = (o.order_items || [])
            .map((i) => `${window.escapeHtml(i.food_items?.name || "Item")} x${i.quantity}`)
            .join(", ");
          const pv = Array.isArray(o.pickup_verifications)
            ? o.pickup_verifications[0]
            : o.pickup_verifications;
          const code = pv?.verification_code || "-";
          return `
            <div class="card" style="margin-bottom:1rem;">
              <div style="display:flex; justify-content:space-between; flex-wrap:wrap; gap:0.5rem;">
                <div>
                  <strong>${window.escapeHtml(o.profiles?.full_name || "Student")}</strong>
                  <span class="text-muted">(${window.escapeHtml(o.profiles?.email || "")})</span>
                  <p class="text-gold" style="font-size:0.85rem;">${window.escapeHtml(o.pickup_date)} | ${window.escapeHtml(o.pickup_slot)} | Code: ${window.escapeHtml(code)}</p>
                </div>
                <div style="display:flex; gap:0.5rem; align-items:center;">
                  ${window.ui.statusBadge(o.order_status)}
                  <strong>${window.formatPrice(o.total_amount)}</strong>
                </div>
              </div>
              <p class="text-muted" style="margin:0.65rem 0;">Items: ${items}</p>
              <div style="display:flex; gap:0.5rem; flex-wrap:wrap;">
                ${
                  nextStatus
                    ? `<button class="btn btn-primary btn-sm" data-id="${o.id}" data-next="${nextStatus}">Mark ${nextStatus}</button>`
                    : ""
                }
                ${
                  !["Completed", "Cancelled"].includes(o.order_status)
                    ? `<button class="btn btn-danger btn-sm" data-id="${o.id}" data-next="Cancelled">Reject / Cancel</button>`
                    : ""
                }
              </div>
            </div>
          `;
        })
        .join("");

      container.querySelectorAll("[data-next]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await window.api.request(`/api/staff/orders/${btn.dataset.id}/status`, {
              method: "PATCH",
              body: { order_status: btn.dataset.next },
            });
            window.ui.showToast(`Order marked ${btn.dataset.next}.`, "success");
            await Promise.all([this.loadOrders(), this.loadSalesSummary()]);
          } catch (err) {
            window.ui.showToast(err.message, "error");
          }
        });
      });
    } catch (err) {
      container.innerHTML = `<div class="empty-state text-error">${window.escapeHtml(err.message)}</div>`;
    }
  },

  bindVerifyForm() {
    const form = document.getElementById("verify-pickup-form");
    const resultEl = document.getElementById("verify-pickup-result");
    if (!form) return;

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const code = document.getElementById("pickup-code-input").value.trim().toUpperCase();
      try {
        const res = await window.api.request("/api/staff/verify-pickup", {
          method: "POST",
          body: { verification_code: code },
        });
        resultEl.innerHTML = `<div class="badge badge-success">${window.escapeHtml(res.message)} (Code: ${window.escapeHtml(code)})</div>`;
        form.reset();
        await Promise.all([this.loadOrders(), this.loadSalesSummary()]);
      } catch (err) {
        resultEl.innerHTML = `<div class="badge badge-error">${window.escapeHtml(err.message)}</div>`;
      }
    });
  },

  async loadMenuManagement() {
    const catSelect = document.getElementById("item-category");
    const tbody = document.getElementById("staff-menu-table");
    if (!tbody) return;

    try {
      const [catRes, itemRes] = await Promise.all([
        window.api.request("/api/menu/categories?include_inactive=true"),
        window.api.request("/api/menu/items"),
      ]);
      const cats = catRes.data.categories || [];
      const items = itemRes.data.items || [];
      this.menuItemsCache = items;

      if (catSelect) {
        catSelect.innerHTML = cats
          .map((c) => `<option value="${c.id}">${window.escapeHtml(c.category_name)}</option>`)
          .join("");
      }

      tbody.innerHTML = items
        .map(
          (it) => `
          <tr>
            <td><strong>${window.escapeHtml(it.name)}</strong></td>
            <td>${window.escapeHtml(it.categories?.category_name || "-")}</td>
            <td>${window.formatPrice(it.price)}</td>
            <td>${it.stock_quantity}</td>
            <td>${it.is_available ? `<span class="badge badge-success">Available</span>` : `<span class="badge badge-error">Hidden</span>`}</td>
            <td style="display:flex; gap:0.4rem; flex-wrap:wrap;">
              <button class="btn btn-outline btn-sm" data-edit-id="${it.id}">Edit</button>
              <button class="btn btn-outline btn-sm" data-toggle-id="${it.id}" data-avail="${!it.is_available}">
                ${it.is_available ? "Disable" : "Enable"}
              </button>
              <button class="btn btn-outline btn-sm" data-restock-id="${it.id}" data-stock="${Number(it.stock_quantity) + 10}">+10 Stock</button>
              <button class="btn btn-danger btn-sm" data-del-id="${it.id}">Delete</button>
            </td>
          </tr>
        `
        )
        .join("");

      tbody.querySelectorAll("[data-edit-id]").forEach((btn) =>
        btn.addEventListener("click", () => {
          const item = this.menuItemsCache.find((x) => x.id === btn.dataset.editId);
          if (!item) return;
          document.getElementById("edit-item-id").value = item.id;
          document.getElementById("edit-item-name").value = item.name;
          document.getElementById("edit-item-desc").value = item.description || "";
          document.getElementById("edit-item-price").value = item.price;
          document.getElementById("edit-item-stock").value = item.stock_quantity;
          document.getElementById("edit-item-modal").classList.add("open");
        })
      );

      tbody.querySelectorAll("[data-toggle-id]").forEach((btn) =>
        btn.addEventListener("click", async () => {
          await window.api.request(`/api/staff/menu/items/${btn.dataset.toggleId}`, {
            method: "PUT",
            body: { is_available: btn.dataset.avail === "true" },
          });
          this.loadMenuManagement();
        })
      );

      tbody.querySelectorAll("[data-restock-id]").forEach((btn) =>
        btn.addEventListener("click", async () => {
          await window.api.request(`/api/staff/menu/items/${btn.dataset.restockId}`, {
            method: "PUT",
            body: { stock_quantity: Number(btn.dataset.stock), is_available: true },
          });
          this.loadMenuManagement();
        })
      );

      tbody.querySelectorAll("[data-del-id]").forEach((btn) =>
        btn.addEventListener("click", async () => {
          const ok = await window.ui.confirmDialog("Remove Food Item", "Delete or deactivate this dish?");
          if (!ok) return;
          const res = await window.api.request(`/api/staff/menu/items/${btn.dataset.delId}`, {
            method: "DELETE",
          });
          window.ui.showToast(res.message, "success");
          this.loadMenuManagement();
        })
      );
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="6" class="text-error">${window.escapeHtml(err.message)}</td></tr>`;
    }
  },

  bindMenuForm() {
    const form = document.getElementById("add-food-form");
    if (!form) return;

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        let image_url = document.getElementById("item-image-url").value.trim();
        const fileInput = document.getElementById("item-image-file");
        if (fileInput?.files?.length) {
          const fd = new FormData();
          fd.append("file", fileInput.files[0]);
          const upRes = await window.api.request("/api/staff/menu/upload-image", {
            method: "POST",
            body: fd,
          });
          image_url = upRes.data.image_url;
        }

        await window.api.request("/api/staff/menu/items", {
          method: "POST",
          body: {
            category_id: document.getElementById("item-category").value,
            name: document.getElementById("item-name").value.trim(),
            description: document.getElementById("item-desc").value.trim(),
            price: Number(document.getElementById("item-price").value),
            stock_quantity: Number(document.getElementById("item-stock").value),
            image_url,
          },
        });
        window.ui.showToast("Food item added!", "success");
        form.reset();
        this.loadMenuManagement();
      } catch (err) {
        window.ui.showToast(err.message, "error");
      }
    });
  },

  bindEditForm() {
    const form = document.getElementById("edit-food-form");
    if (!form) return;

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const id = document.getElementById("edit-item-id").value;
      const stock = Number(document.getElementById("edit-item-stock").value);
      try {
        await window.api.request(`/api/staff/menu/items/${id}`, {
          method: "PUT",
          body: {
            name: document.getElementById("edit-item-name").value.trim(),
            description: document.getElementById("edit-item-desc").value.trim(),
            price: Number(document.getElementById("edit-item-price").value),
            stock_quantity: stock,
            is_available: stock > 0,
          },
        });
        document.getElementById("edit-item-modal").classList.remove("open");
        window.ui.showToast("Food item updated!", "success");
        this.loadMenuManagement();
      } catch (err) {
        window.ui.showToast(err.message, "error");
      }
    });
  },

  bindCategoryForm() {
    const form = document.getElementById("add-category-form");
    if (!form) return;

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await window.api.request("/api/staff/menu/categories", {
          method: "POST",
          body: {
            category_name: document.getElementById("cat-name").value.trim(),
            description: document.getElementById("cat-desc").value.trim(),
          },
        });
        window.ui.showToast("Category added!", "success");
        form.reset();
        this.loadMenuManagement();
      } catch (err) {
        window.ui.showToast(err.message, "error");
      }
    });
  },
};
