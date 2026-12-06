window.cartModule = {
  KEY: "canteen_cart",

  getCart() {
    try {
      return JSON.parse(localStorage.getItem(this.KEY) || "[]");
    } catch {
      return [];
    }
  },

  saveCart(cart) {
    localStorage.setItem(this.KEY, JSON.stringify(cart));
    window.ui.updateCartBadge();
  },

  clearCart() {
    localStorage.removeItem(this.KEY);
    window.ui.updateCartBadge();
  },

  addItem(item, qty = 1) {
    const cart = this.getCart();
    const existing = cart.find((c) => c.food_item_id === item.id);
    const maxStock = Number(item.stock_quantity ?? 20);

    if (existing) {
      if (existing.quantity + qty > maxStock) {
        window.ui.showToast(`Only ${maxStock} left in stock.`, "error");
        return;
      }
      existing.quantity += qty;
      existing.stock_quantity = maxStock;
    } else {
      if (qty > maxStock || !item.is_available || maxStock <= 0) {
        window.ui.showToast("Item is currently out of stock.", "error");
        return;
      }
      cart.push({
        food_item_id: item.id,
        name: item.name,
        price: Number(item.price),
        image_url: item.image_url || "",
        stock_quantity: maxStock,
        quantity: qty,
      });
    }
    this.saveCart(cart);
    window.ui.showToast(`${item.name} added to cart.`, "success");
  },

  updateQuantity(foodItemId, delta) {
    const cart = this.getCart();
    const idx = cart.findIndex((c) => c.food_item_id === foodItemId);
    if (idx === -1) return;

    const nextQty = cart[idx].quantity + delta;
    if (nextQty <= 0) {
      cart.splice(idx, 1);
    } else if (nextQty > cart[idx].stock_quantity) {
      window.ui.showToast(`Max available stock is ${cart[idx].stock_quantity}.`, "error");
      return;
    } else {
      cart[idx].quantity = nextQty;
    }
    this.saveCart(cart);
  },

  removeItem(foodItemId) {
    const cart = this.getCart().filter((c) => c.food_item_id !== foodItemId);
    this.saveCart(cart);
  },

  getTotal() {
    return this.getCart().reduce((sum, item) => sum + Number(item.price) * Number(item.quantity), 0);
  },

  renderCartPage() {
    const listEl = document.getElementById("cart-items-container");
    const summaryEl = document.getElementById("cart-summary");
    if (!listEl || !summaryEl) return;

    const cart = this.getCart();
    if (!cart.length) {
      listEl.innerHTML = `
        <div class="empty-state">
          <h3>Your cart is empty</h3>
          <p style="margin:0.5rem 0 1rem;">Browse the Obsidian Canteen menu to add fresh meals.</p>
          <a href="menu.html" class="btn btn-primary">Explore Menu</a>
        </div>
      `;
      summaryEl.innerHTML = "";
      return;
    }

    listEl.innerHTML = `
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Item</th>
              <th>Price</th>
              <th>Quantity</th>
              <th>Subtotal</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            ${cart
              .map(
                (item) => `
              <tr>
                <td><strong>${window.escapeHtml(item.name)}</strong></td>
                <td>${window.formatPrice(item.price)}</td>
                <td>
                  <div style="display:flex; align-items:center; gap:0.5rem;">
                    <button class="btn btn-outline btn-sm" data-dec="${item.food_item_id}">-</button>
                    <span>${item.quantity}</span>
                    <button class="btn btn-outline btn-sm" data-inc="${item.food_item_id}">+</button>
                  </div>
                </td>
                <td class="text-gold"><strong>${window.formatPrice(item.price * item.quantity)}</strong></td>
                <td>
                  <button class="btn btn-danger btn-sm" data-rem="${item.food_item_id}">Remove</button>
                </td>
              </tr>
            `
              )
              .join("")}
          </tbody>
        </table>
      </div>
    `;

    const total = this.getTotal();
    summaryEl.innerHTML = `
      <div class="card card-gold">
        <p class="eyebrow">Bill Summary</p>
        <div style="display:flex; justify-content:space-between; margin:1rem 0;">
          <span class="text-muted">Items (${window.ui.getCartCount()})</span>
          <span>${window.formatPrice(total)}</span>
        </div>
        <div style="display:flex; justify-content:space-between; border-top:1px solid var(--border-subtle); padding-top:0.85rem; margin-bottom:1.25rem;">
          <strong>Total Payable</strong>
          <strong class="text-gold" style="font-size:1.2rem;">${window.formatPrice(total)}</strong>
        </div>
        <a href="checkout.html" class="btn btn-primary" style="width:100%;">Proceed to Checkout</a>
      </div>
    `;

    listEl.querySelectorAll("[data-dec]").forEach((btn) =>
      btn.addEventListener("click", () => {
        this.updateQuantity(btn.dataset.dec, -1);
        this.renderCartPage();
      })
    );
    listEl.querySelectorAll("[data-inc]").forEach((btn) =>
      btn.addEventListener("click", () => {
        this.updateQuantity(btn.dataset.inc, 1);
        this.renderCartPage();
      })
    );
    listEl.querySelectorAll("[data-rem]").forEach((btn) =>
      btn.addEventListener("click", () => {
        this.removeItem(btn.dataset.rem);
        this.renderCartPage();
      })
    );
  },

  async initCheckoutPage() {
    const user = window.authModule.requireAuth();
    if (!user) return;

    const cart = this.getCart();
    const summaryEl = document.getElementById("checkout-summary");
    const slotSelect = document.getElementById("checkout-slot");
    const dateInput = document.getElementById("checkout-date");
    const form = document.getElementById("checkout-form");

    if (!cart.length) {
      window.ui.showToast("Your cart is empty.", "error");
      window.location.href = "menu.html";
      return;
    }

    // Configure min/max pickup dates in local time (today .. +7 days)
    const today = new Date();
    const maxDate = new Date();
    maxDate.setDate(today.getDate() + 7);
    const fmtDate = (d) => {
      const y = d.getFullYear();
      const m = String(d.getMonth() + 1).padStart(2, "0");
      const day = String(d.getDate()).padStart(2, "0");
      return `${y}-${m}-${day}`;
    };
    dateInput.min = fmtDate(today);
    dateInput.max = fmtDate(maxDate);
    dateInput.value = fmtDate(today);

    const idempotencyKey =
      crypto.randomUUID ? crypto.randomUUID() : `ord_${Date.now()}_${Math.random()}`;

    // Render order summary
    const total = this.getTotal();
    summaryEl.innerHTML = `
      <div class="card card-gold">
        <p class="eyebrow">Order Summary</p>
        <div style="margin:0.75rem 0;">
          ${cart
            .map(
              (c) => `
            <div style="display:flex; justify-content:space-between; margin-bottom:0.45rem;">
              <span>${window.escapeHtml(c.name)} x ${c.quantity}</span>
              <span>${window.formatPrice(c.price * c.quantity)}</span>
            </div>
          `
            )
            .join("")}
        </div>
        <div style="display:flex; justify-content:space-between; border-top:1px solid var(--border-subtle); padding-top:0.75rem;">
          <strong>Total (Verified on Server)</strong>
          <strong class="text-gold">${window.formatPrice(total)}</strong>
        </div>
      </div>
    `;

    // Load pickup slots from backend (fallback to sample slots if offline)
    let slots = window.APP_CONFIG.SAMPLE_SLOTS;
    try {
      const res = await window.api.request("/api/menu/pickup-slots");
      if (res.data?.pickup_slots?.length) {
        slots = res.data.pickup_slots;
      }
    } catch {
      // Keep sample fallback
    }

    slotSelect.innerHTML = slots
      .map(
        (s) =>
          `<option value="${s.id}">${window.escapeHtml(s.slot_name)} (${s.start_time.slice(0, 5)} - ${s.end_time.slice(0, 5)})</option>`
      )
      .join("");

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const payBtn = document.getElementById("place-order-btn");
      payBtn.disabled = true;
      payBtn.textContent = "Creating Pre-Order...";

      try {
        const orderRes = await window.api.request("/api/orders", {
          method: "POST",
          body: {
            pickup_date: dateInput.value,
            pickup_slot_id: slotSelect.value,
            idempotency_key: idempotencyKey,
            items: cart.map((c) => ({
              food_item_id: c.food_item_id,
              quantity: c.quantity,
            })),
          },
        });

        const createdOrder = orderRes.data.order;
        this.clearCart();
        window.ui.showToast("Pre-order created! Initializing payment...", "success");

        // Trigger Razorpay Checkout if configured; otherwise guide user to Orders page
        try {
          const payInit = await window.api.request("/api/payments/create-order", {
            method: "POST",
            body: { order_id: createdOrder.id },
          });
          this.openRazorpayModal(createdOrder.id, payInit.data);
        } catch (payErr) {
          window.ui.showToast(
            `${payErr.message} Redirecting to Orders page...`,
            "info"
          );
          setTimeout(() => (window.location.href = "orders.html"), 1400);
        }
      } catch (err) {
        window.ui.showToast(err.message, "error");
        payBtn.disabled = false;
        payBtn.textContent = "Place Pre-Order & Pay";
      }
    });
  },

  openRazorpayModal(orderId, payData) {
    if (typeof window.Razorpay === "undefined") {
      window.ui.showToast("Razorpay Checkout script not loaded. Pay from Orders page.", "error");
      window.location.href = "orders.html";
      return;
    }

    const rzp = new window.Razorpay({
      key: payData.razorpay_key_id,
      amount: payData.amount_paise,
      currency: payData.currency,
      name: "Obsidian Canteen",
      description: "School Canteen Pre-Order",
      order_id: payData.razorpay_order_id,
      prefill: payData.prefill || {},
      theme: { color: "#B1945E" },
      handler: async function (response) {
        try {
          await window.api.request("/api/payments/verify", {
            method: "POST",
            body: {
              order_id: orderId,
              razorpay_order_id: response.razorpay_order_id,
              razorpay_payment_id: response.razorpay_payment_id,
              razorpay_signature: response.razorpay_signature,
            },
          });
          window.ui.showToast("Payment verified! Order Confirmed.", "success");
          setTimeout(() => (window.location.href = "orders.html"), 900);
        } catch (err) {
          window.ui.showToast(err.message, "error");
          setTimeout(() => (window.location.href = "orders.html"), 1200);
        }
      },
      modal: {
        ondismiss: async function () {
          await window.api
            .request("/api/payments/failure", {
              method: "POST",
              body: { razorpay_order_id: payData.razorpay_order_id },
            })
            .catch(() => {});
          window.ui.showToast("Payment cancelled. You can retry from Orders.", "error");
          setTimeout(() => (window.location.href = "orders.html"), 1000);
        },
      },
    });
    rzp.open();
  },
};
