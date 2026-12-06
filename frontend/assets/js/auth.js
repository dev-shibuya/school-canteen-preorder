window.authModule = {
  redirectByRole(role) {
    if (role === "admin") window.location.href = "admin-dashboard.html";
    else if (role === "staff") window.location.href = "staff-dashboard.html";
    else window.location.href = "student-dashboard.html";
  },

  requireAuth(allowedRoles = null) {
    const user = window.api.getUser();
    const token = window.api.getToken();
    if (!user || !token) {
      window.location.href = "login.html";
      return null;
    }
    if (Array.isArray(allowedRoles) && !allowedRoles.includes(user.role)) {
      window.ui.showToast("Access denied for your role.", "error");
      this.redirectByRole(user.role);
      return null;
    }
    return user;
  },

  initLoginPage() {
    const existing = window.api.getUser();
    if (existing && window.api.getToken()) {
      this.redirectByRole(existing.role);
      return;
    }

    const form = document.getElementById("login-form");
    const forgotBtn = document.getElementById("forgot-password-btn");
    if (!form) return;

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const btn = form.querySelector('button[type="submit"]');
      const email = document.getElementById("login-email").value.trim();
      const password = document.getElementById("login-password").value;

      btn.disabled = true;
      btn.textContent = "Signing in...";
      try {
        const res = await window.api.request("/api/auth/login", {
          method: "POST",
          body: { email, password },
        });
        window.api.setSession({
          access_token: res.data.session.access_token,
          refresh_token: res.data.session.refresh_token,
          user: res.data.user,
        });
        window.ui.showToast("Welcome back!", "success");
        setTimeout(() => this.redirectByRole(res.data.user.role), 400);
      } catch (err) {
        window.ui.showToast(err.message, "error");
      } finally {
        btn.disabled = false;
        btn.textContent = "Sign In";
      }
    });

    if (forgotBtn) {
      forgotBtn.addEventListener("click", async () => {
        const email = document.getElementById("login-email").value.trim();
        if (!email) {
          window.ui.showToast("Enter your email first to receive a reset link.", "error");
          return;
        }
        try {
          const resetUrl = `${window.location.origin}/reset-password.html`;
          const res = await window.api.request("/api/auth/forgot-password", {
            method: "POST",
            body: { email, redirect_to: resetUrl },
          });
          window.ui.showToast(res.message, "success");
        } catch (err) {
          window.ui.showToast(err.message, "error");
        }
      });
    }
  },

  initRegisterPage() {
    const existing = window.api.getUser();
    if (existing && window.api.getToken()) {
      this.redirectByRole(existing.role);
      return;
    }

    const form = document.getElementById("register-form");
    if (!form) return;

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const full_name = document.getElementById("reg-name").value.trim();
      const email = document.getElementById("reg-email").value.trim();
      const password = document.getElementById("reg-password").value;
      const confirm = document.getElementById("reg-confirm").value;

      if (password !== confirm) {
        window.ui.showToast("Passwords do not match.", "error");
        return;
      }

      const btn = form.querySelector('button[type="submit"]');
      btn.disabled = true;
      btn.textContent = "Creating account...";

      try {
        const res = await window.api.request("/api/auth/register", {
          method: "POST",
          body: { full_name, email, password },
        });
        if (res.data.session?.access_token) {
          window.api.setSession({
            access_token: res.data.session.access_token,
            refresh_token: res.data.session.refresh_token,
            user: res.data.user,
          });
          window.ui.showToast("Account created! Redirecting...", "success");
          setTimeout(() => (window.location.href = "student-dashboard.html"), 500);
        } else {
          window.ui.showToast(res.message, "success");
          setTimeout(() => (window.location.href = "login.html"), 1500);
        }
      } catch (err) {
        window.ui.showToast(err.message, "error");
      } finally {
        btn.disabled = false;
        btn.textContent = "Create Student Account";
      }
    });
  },

  async initProfilePage() {
    const user = this.requireAuth();
    if (!user) return;

    const nameInput = document.getElementById("profile-name");
    const emailEl = document.getElementById("profile-email");
    const roleEl = document.getElementById("profile-role");
    const form = document.getElementById("profile-form");
    const paymentsBox = document.getElementById("payment-history-body");

    try {
      const me = await window.api.request("/api/auth/me");
      const freshUser = me.data.user;
      const sess = window.api.getSession();
      window.api.setSession({ ...sess, user: freshUser });

      nameInput.value = freshUser.full_name || "";
      emailEl.textContent = freshUser.email || "";
      roleEl.innerHTML = `<span class="badge badge-gold">${window.escapeHtml(freshUser.role)}</span>`;
    } catch {
      nameInput.value = user.full_name || "";
      emailEl.textContent = user.email || "";
      roleEl.innerHTML = `<span class="badge badge-gold">${window.escapeHtml(user.role)}</span>`;
    }

    if (form) {
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          const res = await window.api.request("/api/auth/me", {
            method: "PUT",
            body: { full_name: nameInput.value.trim() },
          });
          const sess = window.api.getSession();
          window.api.setSession({ ...sess, user: res.data.user });
          window.ui.renderNavbar("profile");
          window.ui.showToast("Profile updated.", "success");
        } catch (err) {
          window.ui.showToast(err.message, "error");
        }
      });
    }

    if (paymentsBox) {
      try {
        const payRes = await window.api.request("/api/payments/history");
        const list = payRes.data.payments || [];
        if (!list.length) {
          paymentsBox.innerHTML = `<tr><td colspan="5" class="text-muted">No payment transactions yet.</td></tr>`;
          return;
        }
        paymentsBox.innerHTML = list
          .map(
            (p) => `
          <tr>
            <td>${new Date(p.created_at).toLocaleString()}</td>
            <td>${window.escapeHtml(p.orders?.pickup_date || "-")} (${window.escapeHtml(p.orders?.pickup_slot || "-")})</td>
            <td>${window.formatPrice(p.amount)}</td>
            <td>${window.ui.statusBadge(p.payment_status)}</td>
            <td><code>${window.escapeHtml(p.razorpay_payment_id || p.razorpay_order_id || "-")}</code></td>
          </tr>
        `
          )
          .join("");
      } catch (err) {
        paymentsBox.innerHTML = `<tr><td colspan="5" class="text-error">${window.escapeHtml(err.message)}</td></tr>`;
      }
    }
  },

  initResetPasswordPage() {
    const form = document.getElementById("reset-password-form");
    if (!form) return;

    const hashParams = new URLSearchParams(window.location.hash.replace(/^#/, ""));
    const accessToken = hashParams.get("access_token") || window.api.getToken();

    if (!accessToken) {
      window.ui.showToast("Missing or expired password reset token.", "error");
    }

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const pw = document.getElementById("new-password").value;
      const confirm = document.getElementById("confirm-new-password").value;
      if (pw !== confirm) {
        window.ui.showToast("Passwords do not match.", "error");
        return;
      }
      if (!accessToken) {
        window.ui.showToast("No valid recovery token found.", "error");
        return;
      }

      try {
        await window.api.request("/api/auth/update-password", {
          method: "POST",
          headers: { Authorization: `Bearer ${accessToken}` },
          body: { password: pw },
        });
        window.ui.showToast("Password updated! Please sign in.", "success");
        setTimeout(() => (window.location.href = "login.html"), 1200);
      } catch (err) {
        window.ui.showToast(err.message, "error");
      }
    });
  },
};
