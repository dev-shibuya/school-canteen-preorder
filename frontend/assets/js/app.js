const API_BASE_URL = "http://127.0.0.1:5000";

async function checkBackendHealth() {
  const statusEl = document.getElementById("api-status");
  if (!statusEl) return;

  try {
    const response = await fetch(`${API_BASE_URL}/api/health`);
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }
    const data = await response.json();
    statusEl.className = "status-box ok";
    statusEl.textContent = `Backend Connected: ${data.service} (status: ${data.status}, supabase_configured: ${data.supabase_configured})`;
  } catch (error) {
    statusEl.className = "status-box err";
    statusEl.textContent = `Backend offline or unreachable at ${API_BASE_URL}/api/health (${error.message})`;
  }
}

document.addEventListener("DOMContentLoaded", checkBackendHealth);
