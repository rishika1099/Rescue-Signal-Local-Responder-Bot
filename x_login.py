"""Interactive X OAuth 2.0 login. Keep tokens and authorization codes in memory."""

import base64
from getpass import getpass
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from pathlib import Path
import secrets
import sys
import time
from urllib.parse import parse_qs, urlencode, urlsplit
import webbrowser

import requests

HOST = "127.0.0.1"
PORT = 8080
CALLBACK = f"http://{HOST}:{PORT}/callback"


class LoginError(Exception):
    pass


def receive_code(url, state):
    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # The request path contains the authorization code.

        def setup(self):
            self.request.settimeout(5)
            super().setup()

        def do_GET(self):
            target = urlsplit(self.path)
            params = parse_qs(target.query)
            if (
                self.headers.get("Host") != f"{HOST}:{PORT}"
                or target.path != "/callback"
                or params.get("state") != [state]
            ):
                self.send_error(400)
                return
            codes = params.get("code", [])
            self.server.code = (
                codes[0] if len(codes) == 1 and "error" not in params else ""
            )
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(
                b"Return to the Rescue Signal terminal to check authorization."
            )

    with HTTPServer((HOST, PORT), Callback) as server:
        server.code = None
        server.timeout = 1
        if not webbrowser.open(url):
            raise LoginError("Could not launch your browser.")
        deadline = time.monotonic() + 180
        while server.code is None and time.monotonic() < deadline:
            server.handle_request()
        if not server.code:
            raise LoginError("X authorization was declined or timed out.")
        return server.code


def login(*, write=False, confidential=False):
    client = os.environ.get("X_CLIENT_ID", "").strip()
    path = Path(__file__).parent / "data" / "x-client-id"
    if not client and path.is_file():
        client = path.read_text().strip()
    if not client:
        raise LoginError("Set X_CLIENT_ID for your X app.")
    auth = None
    if confidential:
        if not sys.stdin.isatty():
            raise LoginError("Run confidential login in an interactive terminal.")
        secret = getpass("X OAuth client secret (hidden): ").strip()
        if not secret:
            raise LoginError("Missing client secret.")
        auth = (client, secret)
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    state = secrets.token_urlsafe(32)
    scope = "tweet.read users.read" + (" tweet.write" if write else "")
    query = urlencode(
        dict(
            response_type="code",
            client_id=client,
            redirect_uri=CALLBACK,
            scope=scope,
            state=state,
            code_challenge=challenge,
            code_challenge_method="S256",
        )
    )
    code = receive_code("https://x.com/i/oauth2/authorize?" + query, state)
    fields = dict(
        grant_type="authorization_code",
        code=code,
        redirect_uri=CALLBACK,
        code_verifier=verifier,
    )
    if not confidential:
        fields["client_id"] = client
    with requests.post(
        "https://api.x.com/2/oauth2/token",
        data=fields,
        auth=auth,
        allow_redirects=False,
        timeout=20,
    ) as response:
        if response.status_code != 200:
            raise LoginError(
                f"Token exchange failed (HTTP {response.status_code}). Check the app type, credentials and callback."
            )
        token = response.json().get("access_token")
    if not isinstance(token, str) or not token.strip():
        raise LoginError("X did not return a user access token.")
    return token
