window.api = {
  getSession() {
    try {
      const raw = localStorage.getItem("canteen_session");
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  },

  setSession(sessionData) {
    localStorage.setItem("canteen_session", JSON.stringify(sessionData));
  },

  clearSession() {
    localStorage.removeItem("canteen_session");
  },

  getToken() {
    const session = this.getSession();
    return session?.access_token || null;
  },

  getUser() {
    const session = this.getSession();
    return session?.user || null;
  },

  async tryRefreshSession() {
    const session = this.getSession();
    if (!session?.refresh_token) return false;
    try {
      const resp = await fetch(`${window.APP_CONFIG.API_BASE_URL}/api/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: session.refresh_token }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || !data.ok || !data.data?.session?.access_token) {
        return false;
      }
      this.setSession({
        access_token: data.data.session.access_token,
        refresh_token: data.data.session.refresh_token || session.refresh_token,
        user: data.data.user || session.user,
      });
      return true;
    } catch {
      return false;
    }
  },

  async request(path, options = {}, _retried = false) {
    const url = `${window.APP_CONFIG.API_BASE_URL}${path}`;
    const headers = { ...(options.headers || {}) };
    const token = this.getToken();

    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }

    const isFormData = options.body instanceof FormData;
    if (!isFormData && options.body && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }

    const response = await fetch(url, {
      ...options,
      headers,
      body: isFormData || typeof options.body === "string"
        ? options.body
        : options.body
        ? JSON.stringify(options.body)
        : undefined,
    });

    if (response.status === 401 && token && !_retried && !path.startsWith("/api/auth/")) {
      const refreshed = await this.tryRefreshSession();
      if (refreshed) {
        return this.request(path, options, true);
      }
    }

    const data = await response.json().catch(() => ({}));
    if (!response.ok || data.ok === false) {
      if (response.status === 401 && token) {
        this.clearSession();
      }
      throw new Error(data.error || `Request failed (${response.status})`);
    }
    return data;
  },
};
