import requests
from flask import current_app


class SupabaseError(Exception):
    """Raised when a Supabase REST, Auth, or Storage API call fails."""

    def __init__(self, message: str, status_code: int = 400, details=None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.details = details


class SupabaseClient:
    """Lightweight HTTP wrapper for Supabase Auth, PostgREST, and Storage."""

    def __init__(self, url: str, anon_key: str, service_role_key: str):
        self.url = url.rstrip("/")
        self.anon_key = anon_key
        self.service_role_key = service_role_key

    @classmethod
    def from_app_config(cls):
        return cls(
            url=current_app.config["SUPABASE_URL"],
            anon_key=current_app.config["SUPABASE_ANON_KEY"],
            service_role_key=current_app.config["SUPABASE_SERVICE_ROLE_KEY"],
        )

    def _ensure_configured(self):
        if not self.url or not self.anon_key or not self.service_role_key:
            raise SupabaseError("Supabase environment variables are not configured.", 500)


    def _service_headers(self, extra=None):
        self._ensure_configured()
    
        headers = {
            "apikey": self.service_role_key,
            "Content-Type": "application/json",
        }
    
        # New Supabase sb_secret keys are API keys,
        # not JWTs. Do not send them as Bearer tokens.
        if self.service_role_key.startswith("eyJ"):
            headers["Authorization"] = (
                f"Bearer {self.service_role_key}"
            )
    
        if extra:
            headers.update(extra)
    
        return headers


    def _anon_headers(self, access_token: str = None):
        self._ensure_configured()
        headers = {
            "apikey": self.anon_key,
            "Content-Type": "application/json",
        }
        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"
        return headers

    @staticmethod
    def _handle_response(resp: requests.Response):
        try:
            body = resp.json() if resp.text else None
        except ValueError:
            body = resp.text

        if not resp.ok:
            msg = "Supabase request failed."
            if isinstance(body, dict):
                msg = (
                    body.get("msg")
                    or body.get("error_description")
                    or body.get("message")
                    or body.get("error")
                    or msg
                )
            raise SupabaseError(msg, resp.status_code, body)
        return body

    # ------------------------------------------------------------------
    # Auth Endpoints (/auth/v1)
    # ------------------------------------------------------------------
    def sign_up(self, email: str, password: str, full_name: str):
        resp = requests.post(
            f"{self.url}/auth/v1/signup",
            headers=self._anon_headers(),
            json={
                "email": email,
                "password": password,
                "data": {"full_name": full_name},
            },
            timeout=15,
        )
        return self._handle_response(resp)

    def sign_in_with_password(self, email: str, password: str):
        resp = requests.post(
            f"{self.url}/auth/v1/token?grant_type=password",
            headers=self._anon_headers(),
            json={"email": email, "password": password},
            timeout=15,
        )
        return self._handle_response(resp)

    def get_user(self, access_token: str):
        resp = requests.get(
            f"{self.url}/auth/v1/user",
            headers=self._anon_headers(access_token=access_token),
            timeout=15,
        )
        return self._handle_response(resp)

    def sign_out(self, access_token: str):
        resp = requests.post(
            f"{self.url}/auth/v1/logout",
            headers=self._anon_headers(access_token=access_token),
            timeout=15,
        )
        if resp.status_code in (200, 204):
            return True
        return self._handle_response(resp)

    def recover_password(self, email: str, redirect_to: str = None):
        payload = {"email": email}
        if redirect_to:
            payload["redirect_to"] = redirect_to
        resp = requests.post(
            f"{self.url}/auth/v1/recover",
            headers=self._anon_headers(),
            json=payload,
            timeout=15,
        )
        return self._handle_response(resp)

    def refresh_session(self, refresh_token: str):
        resp = requests.post(
            f"{self.url}/auth/v1/token?grant_type=refresh_token",
            headers=self._anon_headers(),
            json={"refresh_token": refresh_token},
            timeout=15,
        )
        return self._handle_response(resp)

    def update_user_password(self, access_token: str, new_password: str):
        resp = requests.put(
            f"{self.url}/auth/v1/user",
            headers=self._anon_headers(access_token=access_token),
            json={"password": new_password},
            timeout=15,
        )
        return self._handle_response(resp)

    # ------------------------------------------------------------------
    # PostgREST Table Operations (/rest/v1) using service_role
    # ------------------------------------------------------------------
    def select(self, table: str, params: dict = None, single: bool = False):
        headers = self._service_headers()
        if single:
            headers["Accept"] = "application/vnd.pgrst.object+json"
        resp = requests.get(
            f"{self.url}/rest/v1/{table}",
            headers=headers,
            params=params or {},
            timeout=15,
        )
        if single and resp.status_code == 406:
            return None
        return self._handle_response(resp)

    def insert(self, table: str, payload, single: bool = False):
        headers = self._service_headers({"Prefer": "return=representation"})
        if single:
            headers["Accept"] = "application/vnd.pgrst.object+json"
        resp = requests.post(
            f"{self.url}/rest/v1/{table}",
            headers=headers,
            json=payload,
            timeout=15,
        )
        return self._handle_response(resp)

    def upsert(self, table: str, payload, on_conflict: str, single: bool = False):
        headers = self._service_headers(
            {"Prefer": "resolution=merge-duplicates,return=representation"}
        )
        if single:
            headers["Accept"] = "application/vnd.pgrst.object+json"
        resp = requests.post(
            f"{self.url}/rest/v1/{table}",
            headers=headers,
            params={"on_conflict": on_conflict},
            json=payload,
            timeout=15,
        )
        return self._handle_response(resp)

    def update(self, table: str, params: dict, payload: dict, single: bool = False):
        headers = self._service_headers({"Prefer": "return=representation"})
        if single:
            headers["Accept"] = "application/vnd.pgrst.object+json"
        resp = requests.patch(
            f"{self.url}/rest/v1/{table}",
            headers=headers,
            params=params,
            json=payload,
            timeout=15,
        )
        return self._handle_response(resp)

    def delete(self, table: str, params: dict):
        headers = self._service_headers({"Prefer": "return=representation"})
        resp = requests.delete(
            f"{self.url}/rest/v1/{table}",
            headers=headers,
            params=params,
            timeout=15,
        )
        return self._handle_response(resp)

    # ------------------------------------------------------------------
    # Storage Operations (/storage/v1)
    # ------------------------------------------------------------------
    def upload_storage_file(self, bucket: str, path: str, file_bytes: bytes, content_type: str):
        self._ensure_configured()
        headers = {
            "apikey": self.service_role_key,
            "Authorization": f"Bearer {self.service_role_key}",
            "Content-Type": content_type,
            "x-upsert": "true",
        }
        resp = requests.post(
            f"{self.url}/storage/v1/object/{bucket}/{path}",
            headers=headers,
            data=file_bytes,
            timeout=20,
        )
        self._handle_response(resp)
        return f"{self.url}/storage/v1/object/public/{bucket}/{path}"
