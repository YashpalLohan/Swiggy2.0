import base64
import hashlib
import secrets
from urllib.parse import urlencode

import httpx


class SwiggyOAuth:
    """Small server-side OAuth 2.1 PKCE client for the local demo."""
    def __init__(self, redirect_uri: str):
        self.redirect_uri = redirect_uri
        self.pending: dict[str, dict[str, str]] = {}
        self.access_token = ""
        self.refresh_token = ""

    async def begin(self) -> str:
        async with httpx.AsyncClient(timeout=20) as client:
            metadata = (await client.get("https://mcp.swiggy.com/.well-known/oauth-authorization-server")).json()
            registration_url = metadata.get("registration_endpoint", "https://mcp.swiggy.com/auth/register")
            registration = await client.post(registration_url, json={
                "client_name": "Swiggy Squad Local Demo", "redirect_uris": [self.redirect_uri],
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"], "token_endpoint_auth_method": "none",
            })
            registration.raise_for_status()
            client_id = registration.json()["client_id"]
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        state = secrets.token_urlsafe(24)
        self.pending[state] = {"code_verifier": verifier, "client_id": client_id}
        query = urlencode({"response_type":"code", "client_id":client_id, "redirect_uri":self.redirect_uri,
                           "code_challenge":challenge, "code_challenge_method":"S256", "state":state, "scope":"mcp:tools"})
        return f"{metadata['authorization_endpoint']}?{query}"

    async def finish(self, code: str, state: str) -> str:
        pending = self.pending.pop(state, None)
        if pending is None:
            raise ValueError("OAuth state is missing, expired, or already used")
        async with httpx.AsyncClient(timeout=20) as client:
            metadata = (await client.get("https://mcp.swiggy.com/.well-known/oauth-authorization-server")).json()
            response = await client.post(metadata["token_endpoint"], json={
                "grant_type":"authorization_code", "code":code,
                "code_verifier":pending["code_verifier"], "redirect_uri":self.redirect_uri,
                "client_id":pending["client_id"],
            })
            response.raise_for_status()
            tokens = response.json()
        self.access_token = tokens["access_token"]
        self.refresh_token = tokens.get("refresh_token", "")
        return self.access_token
