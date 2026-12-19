"""Sign-in fixtures use a throwaway issuer key. No browser or HTTP listener is opened."""

import asyncio
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from cryptography.hazmat.primitives.asymmetric import rsa
import httpx
import jwt

from engine import providers
from engine.providers import oauth, plan, ProviderError
from engine.providers.transport import API, AUTH

REDIRECT = "http://127.0.0.1:34567/auth/callback"
ISSUED = "oaiapp_test"
OWNER = "local-owner"


class TestAuth(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.signing_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.jwk = {**jwt.algorithms.RSAAlgorithm.to_jwk(cls.signing_key.public_key(), as_dict=True),
                   "kid": "test", "alg": "RS256", "use": "sig"}

    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "registration.json"
        self.enterContext(patch.dict(os.environ, {"HOOT_ENABLE_PLAN": "1"}, clear=True))
        self.enterContext(patch.object(plan, "_file", return_value=self.path))
        self.enterContext(patch.object(oauth, "browser", self.browser))
        self.enterContext(patch("httpx.AsyncClient", side_effect=self.client))
        self.grant = {"access_token": "fake-access", "refresh_token": "fake-refresh",
                      "token_type": "Bearer", "scope": oauth.SCOPES, "expires_in": 3600}
        self.claims = {}
        self.registrations, self.refreshes, self.revocations = [], [], []
        self.revocation = f"{AUTH}/test/revoke"
        plan.forget()
        self.addCleanup(plan.forget)

    def client(self, original=httpx.AsyncClient, **options):
        return original(transport=httpx.MockTransport(self.handle), **options)

    async def browser(self, host, registered, verifier, nonce):
        self.assertTrue(self.path.exists())
        self.assertTrue(host.startswith("urn:uuid:"))
        self.registrations.append((host, registered))
        self.verifier, self.nonce = verifier, nonce
        return REDIRECT, {"code": "test", **({} if registered else {"client_id": ISSUED})}

    def handle(self, request):
        route = str(request.url)
        self.assertEqual(request.url.host, "auth.openai.com")
        form = parse_qs(request.content.decode())
        if route == f"{AUTH}/api/accounts/oauth/token":
            self.assertEqual(form["client_id"], [ISSUED])
            self.assertEqual(form["resource"], [API])
            if form["grant_type"] == ["refresh_token"]:
                self.assertNotIn("scope", form)
                self.refreshes.append(form["refresh_token"])
                if self.grant.get("error"):
                    return httpx.Response(400, json=self.grant)
                return httpx.Response(200, json=self.grant)
            self.assertEqual(form["redirect_uri"], [REDIRECT])
            self.assertEqual(form["code_verifier"], [self.verifier])
            now = int(time.time())
            identity = {"aud": ISSUED, "iss": AUTH, "iat": now, "exp": now + 120,
                        "sub": "fixture-user", "nonce": self.nonce, **self.claims}
            signed = jwt.encode(identity, self.signing_key, algorithm="RS256", headers={"kid": "test"})
            return httpx.Response(200, json={**self.grant, "id_token": signed})
        if route == f"{AUTH}/.well-known/jwks.json":
            return httpx.Response(200, json={"keys": [self.jwk]})
        if route == f"{AUTH}/.well-known/openid-configuration":
            return httpx.Response(200, json={"revocation_endpoint": self.revocation})
        if route == self.revocation:
            self.revocations.append(form)
            return httpx.Response(200)
        self.fail("Unexpected network path.")

    def test_pkce_rfc7636_vector_and_callback_binding(self):
        verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
        for registration in (None, ISSUED):
            auth = oauth.authorization(REDIRECT, "host", registration, verifier, "state", "nonce")
            query = parse_qs(urlsplit(auth).query)
            self.assertEqual(query["client_id"], [registration or "dynamic_agent_client"])
            self.assertEqual(query.get("agent_name_hint"), None if registration else ["Hootorial"])
            self.assertEqual(query["code_challenge"], ["E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"])
            self.assertNotIn(verifier, auth)
        raw = (b"GET /auth/callback?state=ok&code=x HTTP/1.1\r\n"
               b"Host: 127.0.0.1:34567\r\n\r\n")
        host = "127.0.0.1:34567"
        self.assertEqual(oauth.callback(raw, host, "ok")["code"], "x")
        self.assertIsNone(oauth.callback(raw, host, "other"))
        self.assertIsNone(oauth.callback(raw, "localhost:34567", "ok"))
        self.assertIsNone(oauth.callback(raw.replace(b"code=x", b"code=x&code=y"), host, "ok"))
        for params, registered in [({"error": "access_denied"}, None), ({"code": "x"}, None),
                                   ({"code": "x", "client_id": "different"}, ISSUED)]:
            with self.assertRaises(ProviderError):
                oauth.exchange_form(REDIRECT, params, registered, verifier)

    async def test_identity_validation_before_activation(self):
        for failure in ({"nonce": "wrong"}, {"aud": "bad-client"}, {"iss": "elsewhere"}, {"exp": 1}):
            self.claims = failure
            with self.assertRaises(ProviderError):
                await providers.connect(owner=OWNER)
            self.assertFalse(providers.status()["connected"])
        self.assertEqual(json.loads(self.path.read_text())["accounts"], {})

    async def test_no_plan_without_grant_even_with_valid_id(self):
        self.grant["scope"] = "openid profile email"
        with self.assertRaisesRegex(ProviderError, "permission"):
            await providers.connect(owner=OWNER)
        self.assertFalse(providers.status()["connected"])
        self.grant["scope"] = oauth.SCOPES
        await providers.connect(owner=OWNER)
        self.assertEqual(self.registrations[-1][1], ISSUED)

    async def test_stable_host_owner_and_workspace_binding_without_saved_tokens(self):
        info = await providers.connect(owner=OWNER)
        self.assertTrue(info["connected"])
        self.assertNotIn("fake-access", str(info))
        providers.forget()
        await providers.connect(owner=OWNER)
        self.assertEqual(self.registrations[1], (self.registrations[0][0], ISSUED))
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        for sensitive in (OWNER, "fake-access", "fake-refresh", "fixture-user", self.nonce):
            self.assertNotIn(sensitive, self.path.read_text())
        providers.forget()
        self.claims = {"sub": "another-student"}
        with self.assertRaisesRegex(ProviderError, "linked"):
            await providers.connect(owner=OWNER)
        self.assertFalse(providers.status()["connected"])
        await providers.connect(owner="different-owner")
        self.assertEqual(self.registrations[-1], self.registrations[0])

    async def test_renewal_serialized_and_rotated_token_revoked(self):
        self.grant["expires_in"] = 10
        await providers.connect(owner=OWNER)
        self.grant = {"access_token": "new", "refresh_token": "rotated",
                      "expires_in": 1200, "token_type": "bearer"}
        results = await asyncio.gather(*(plan.access(plan.generation()) for _ in range(2)))
        self.assertEqual(results, ["new", "new"])
        self.assertEqual(self.refreshes, [["fake-refresh"]])
        self.assertFalse((await providers.disconnect())["connected"])
        self.assertEqual(self.revocations, [{"token": ["rotated"],
                                            "token_type_hint": ["refresh_token"],
                                            "client_id": [ISSUED]}])

    async def test_refresh_revocation_stops_use_and_preserves_registration(self):
        self.grant["expires_in"] = 10
        await providers.connect(owner=OWNER)
        self.grant = {"error": "invalid_grant"}
        with self.assertRaises(ProviderError):
            await plan.access(plan.generation())
        self.assertFalse(providers.status()["connected"])
        self.assertIn(ISSUED, self.path.read_text())

    async def test_sign_in_survives_a_restart_until_disconnect(self):
        await providers.connect(owner=OWNER)
        vault = self.path.with_name("credentials.json")
        self.assertEqual(vault.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("fake-access", vault.read_text())
        plan.forget()  # The process ends. Another profile must not get this sign-in.
        providers.restore("another-profile")
        self.assertFalse(providers.status()["connected"])
        providers.restore(OWNER)
        self.assertTrue(providers.status()["connected"])
        self.grant["refresh_token"] = "rotated"
        self.assertEqual(await plan.access(plan.generation()), "fake-access")
        self.assertIn("rotated", vault.read_text())
        await providers.disconnect()
        providers.restore(OWNER)
        self.assertFalse(providers.status()["connected"])

    async def test_untrusted_discovery_target_is_never_used(self):
        await providers.connect(owner=OWNER)
        self.revocation = "https://example.invalid/revoke"
        with self.assertRaisesRegex(ProviderError, "Disconnected locally"):
            await providers.disconnect()
        self.assertFalse(providers.status()["connected"])
        self.assertFalse(self.revocations)

    async def test_primary_sign_in_and_return(self):
        from types import SimpleNamespace
        account = SimpleNamespace(owner="emulated-owner")
        with patch("engine.materials.firebase.external_account", return_value=account) as provision:
            assert await plan.sign_in(None) is account
            assert plan.label()
            assert "fixture-user" not in str(provision.call_args)
            plan.forget()
            plan.restore(account.owner)
            assert plan.label()
            plan.forget()
            await plan.sign_in(None)
            assert self.registrations[-1][1] == ISSUED
            plan.forget()
            self.claims = {"sub":"wrong-user"}
            with self.assertRaises(ProviderError):
                await plan.sign_in(None)
            assert provision.call_count == 2
            self.claims = {}
            self.grant["scope"] = "openid email profile"
            assert await plan.sign_in(None) is account
            plan.restore(account.owner)
            assert not plan.label()

    async def test_google_desktop_fallback_checks_issuer_nonce_and_does_not_store_tokens(self):
        os.environ.update(HOOT_GOOGLE_CLIENT_ID="test.apps.googleusercontent.com",
                          HOOT_GOOGLE_CLIENT_SECRET="test-client-secret")
        redirect = "http://127.0.0.1:34567/"
        auth = {}

        async def local_browser(build_url, path):
            self.assertEqual(path, "/")
            route = urlsplit(build_url(redirect, "expected-state"))
            self.assertEqual(route.hostname, "accounts.google.com")
            auth.update(parse_qs(route.query))
            self.assertEqual(auth["code_challenge_method"], ["S256"])
            self.assertEqual(auth["state"], ["expected-state"])
            return redirect, {"code": "test-grant"}

        def google_http(req):
            if req.url.host == "www.googleapis.com":
                return httpx.Response(200, json={"keys": [self.jwk]})
            self.assertEqual(req.url.host, "oauth2.googleapis.com")
            self.assertIn("code_verifier", parse_qs(req.content.decode()))
            now = int(time.time())
            claims = dict(iss="https://accounts.google.com", sub="test-user", aud=auth["client_id"][0],
                          exp=now+120, iat=now, nonce=auth["nonce"][0])
            claims.update(self.claims)
            token = jwt.encode(claims, self.signing_key, algorithm="RS256", headers={"kid":"test"})
            return httpx.Response(200, json={"id_token":token})

        with patch.object(oauth, "browser_flow", local_browser), patch.object(self, "handle", google_http):
            self.assertEqual(len(await oauth.google_identity()),64)
            for invalid in ({"iss":AUTH},{"nonce":"wrong"}):
                self.claims = invalid
                with self.assertRaises(ProviderError):
                    await oauth.google_identity()
            self.assertFalse(self.path.exists())
