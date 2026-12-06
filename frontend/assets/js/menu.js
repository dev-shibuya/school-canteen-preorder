window.menuModule = {
  items: [],
  categories: [],
  activeCategory: "all",
  searchTerm: "",

  async loadData() {
    try {
      const [catRes, itemRes] = await Promise.all([
        window.api.request("/api/menu/categories"),
        window.api.request("/api/menu/items"),
      ]);
      this.categories = catRes.data.categories || [];
      this.items = itemRes.data.items || [];
    } catch {
      this.categories = window.APP_CONFIG.SAMPLE_CATEGORIES;
      this.items = window.APP_CONFIG.SAMPLE_ITEMS;
    }
  },

  renderFoodCard(item) {
    const available = item.is_available && Number(item.stock_quantity) > 0;
    const catName = item.categories?.category_name || "Canteen Special";
    const ratingText = item.review_count
      ? `★ ${item.average_rating} (${item.review_count})`
      : "★ New";

    const thumbHtml = item.image_url
      ? `<img src="${window.escapeHtml(item.image_url)}" alt="${window.escapeHtml(item.name)}" />`
      : `<div class="food-placeholder">&#9733;</div>`;

    return `
      <article class="food-card">
        <div class="food-thumb">
          ${thumbHtml}
        </div>
        <div class="food-body">
          <div class="food-meta">
            <span class="badge badge-umber">${window.escapeHtml(catName)}</span>
            <span class="text-gold">${ratingText}</span>
          </div>
          <h3>${window.escapeHtml(item.name)}</h3>
          <p class="text-muted" style="font-size:0.88rem;">${window.escapeHtml(item.description || "")}</p>
          <div class="food-meta">
            <span class="${available ? "text-success" : "text-error"}" style="font-weight:600;">
              ${available ? `In Stock (${item.stock_quantity})` : "Sold Out"}
            </span>
            <button type="button" class="btn btn-outline btn-sm" data-reviews="${item.id}">Reviews</button>
          </div>
          <div class="food-footer">
            <span class="food-price">${window.formatPrice(item.price)}</span>
            <button
              type="button"
              class="btn btn-primary btn-sm"
              data-add="${item.id}"
              ${available ? "" : "disabled"}
            >
              ${available ? "Add to Cart" : "Unavailable"}
            </button>
          </div>
        </div>
      </article>
    `;
  },

  async initLandingPage() {
    const featuredEl = document.getElementById("featured-menu-grid");
    const slotsEl = document.getElementById("landing-slots-grid");
    if (!featuredEl) return;

    await this.loadData();
    featuredEl.innerHTML = this.items.slice(0, 4).map((i) => this.renderFoodCard(i)).join("");
    this.bindCardActions(featuredEl);

    if (slotsEl) {
      let slots = window.APP_CONFIG.SAMPLE_SLOTS;
      try {
        const res = await window.api.request("/api/menu/pickup-slots");
        if (res.data?.pickup_slots?.length) slots = res.data.pickup_slots;
      } catch {
        // Fallback already set
      }
      slotsEl.innerHTML = slots
        .map(
          (s) => `
          <div class="card card-gold">
            <p class="eyebrow">Pickup Window</p>
            <h3>${window.escapeHtml(s.slot_name)}</h3>
            <p class="text-gold" style="font-size:1.1rem; margin:0.4rem 0;">
              ${s.start_time.slice(0, 5)} – ${s.end_time.slice(0, 5)}
            </p>
            <p class="text-muted" style="font-size:0.85rem;">Max Capacity: ${s.max_capacity} pre-orders</p>
          </div>
        `
        )
        .join("");
    }
  },

  async initMenuPage() {
    const gridEl = document.getElementById("menu-grid");
    const chipsEl = document.getElementById("category-chips");
    const searchEl = document.getElementById("menu-search");
    if (!gridEl) return;

    gridEl.innerHTML = `<div class="spinner"></div>`;
    await this.loadData();

    if (chipsEl) {
      chipsEl.innerHTML =
        `<button class="chip active" data-cat="all">All Items</button>` +
        this.categories
          .map(
            (c) => `<button class="chip" data-cat="${c.id}">${window.escapeHtml(c.category_name)}</button>`
          )
          .join("");

      chipsEl.querySelectorAll(".chip").forEach((chip) => {
        chip.addEventListener("click", () => {
          chipsEl.querySelectorAll(".chip").forEach((x) => x.classList.remove("active"));
          chip.classList.add("active");
          this.activeCategory = chip.dataset.cat;
          this.renderFilteredMenu(gridEl);
        });
      });
    }

    if (searchEl) {
      searchEl.addEventListener("input", () => {
        this.searchTerm = searchEl.value.trim().toLowerCase();
        this.renderFilteredMenu(gridEl);
      });
    }

    this.renderFilteredMenu(gridEl);
  },

  renderFilteredMenu(gridEl) {
    const filtered = this.items.filter((item) => {
      const catMatch =
        this.activeCategory === "all" || item.category_id === this.activeCategory;
      const textMatch =
        !this.searchTerm ||
        item.name.toLowerCase().includes(this.searchTerm) ||
        (item.description || "").toLowerCase().includes(this.searchTerm);
      return catMatch && textMatch;
    });

    if (!filtered.length) {
      gridEl.innerHTML = `
        <div class="empty-state" style="grid-column: 1 / -1;">
          <h3>No dishes match your filter</h3>
          <p>Try clearing your search or choosing another category.</p>
        </div>
      `;
      return;
    }

    gridEl.innerHTML = filtered.map((i) => this.renderFoodCard(i)).join("");
    this.bindCardActions(gridEl);
  },

  bindCardActions(container) {
    container.querySelectorAll("[data-add]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const item = this.items.find((i) => i.id === btn.dataset.add);
        if (item) window.cartModule.addItem(item, 1);
      });
    });

    container.querySelectorAll("[data-reviews]").forEach((btn) => {
      btn.addEventListener("click", () => this.openReviewsModal(btn.dataset.reviews));
    });
  },

  async openReviewsModal(itemId) {
    const modal = document.getElementById("reviews-modal");
    const bodyEl = document.getElementById("reviews-modal-body");
    if (!modal || !bodyEl) return;

    modal.classList.add("open");
    bodyEl.innerHTML = `<div class="spinner"></div>`;

    let item = this.items.find((i) => i.id === itemId);
    let reviews = [];
    try {
      const res = await window.api.request(`/api/menu/items/${itemId}`);
      item = res.data.item;
      reviews = item.reviews || [];
    } catch {
      // Sample fallback has no live reviews
    }

    const user = window.api.getUser();
    bodyEl.innerHTML = `
      <h3>${window.escapeHtml(item?.name || "Food Reviews")}</h3>
      <p class="text-gold" style="margin:0.35rem 0 1rem;">
        Average Rating: ★ ${item?.average_rating || 0} (${item?.review_count || 0} reviews)
      </p>
      <div style="display:flex; flex-direction:column; gap:0.75rem; margin-bottom:1.25rem;">
        ${
          reviews.length
            ? reviews
                .map(
                  (r) => `
              <div style="background:var(--bg-obsidian); padding:0.75rem; border-radius:8px; border:1px solid var(--border-subtle);">
                <div style="display:flex; justify-content:space-between;">
                  <strong>${window.escapeHtml(r.profiles?.full_name || "Student")}</strong>
                  <span class="text-gold">★ ${r.rating}/5</span>
                </div>
                <p class="text-muted" style="font-size:0.88rem; margin-top:0.3rem;">${window.escapeHtml(r.comment || "")}</p>
              </div>
            `
                )
                .join("")
            : `<p class="text-muted">No reviews yet for this dish.</p>`
        }
      </div>
      ${
        user
          ? `<form id="submit-review-form">
               <p class="eyebrow">Rate this Dish</p>
               <div class="form-group">
                 <select id="review-rating" class="form-control">
                   <option value="5">5 - Excellent</option>
                   <option value="4">4 - Good</option>
                   <option value="3">3 - Average</option>
                   <option value="2">2 - Fair</option>
                   <option value="1">1 - Poor</option>
                 </select>
               </div>
               <div class="form-group">
                 <textarea id="review-comment" class="form-control" rows="2" placeholder="Share your feedback..."></textarea>
               </div>
               <button type="submit" class="btn btn-primary btn-sm">Submit Review</button>
             </form>`
          : `<p class="text-muted" style="font-size:0.85rem;">Log in and order this item to leave a review.</p>`
      }
    `;

    const reviewForm = document.getElementById("submit-review-form");
    if (reviewForm) {
      reviewForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          await window.api.request(`/api/menu/items/${itemId}/reviews`, {
            method: "POST",
            body: {
              rating: Number(document.getElementById("review-rating").value),
              comment: document.getElementById("review-comment").value.trim(),
            },
          });
          window.ui.showToast("Review submitted!", "success");
          this.openReviewsModal(itemId);
        } catch (err) {
          window.ui.showToast(err.message, "error");
        }
      });
    }
  },
};
