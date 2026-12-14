import os
import unittest
from uuid import UUID
from unittest.mock import patch

import httpx

import auth
from database import User, get_db
from main import app


class FakeSession:
    def __init__(self):
        self.users = []
        self.pending = []

    async def get(self, model, key):
        if model is User:
            return next((user for user in self.users if user.id == key), None)
        return None

    async def scalar(self, statement):
        model = statement.column_descriptions[0]["entity"]
        condition = statement.whereclause
        field = condition.left.key
        value = condition.right.value
        records = self.users if model is User else []
        return next(
            (record for record in records if getattr(record, field) == value),
            None,
        )

    def add(self, record):
        self.pending.append(record)

    async def commit(self):
        self.users.extend(self.pending)
        self.pending.clear()

    async def rollback(self):
        self.pending.clear()


class AuthApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.env_patch = patch.dict(
            os.environ,
            {
                "JWT_SECRET": "test-only-signing-secret-with-adequate-length",
                "AUTH_COOKIE_SECURE": "false",
                "JWT_ACCESS_TOKEN_EXPIRE_MINUTES": "60",
            },
        )
        self.env_patch.start()
        self.session = FakeSession()

        async def override_get_db():
            yield self.session

        app.dependency_overrides[get_db] = override_get_db
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        )

    async def asyncTearDown(self):
        await self.client.aclose()
        app.dependency_overrides.pop(get_db, None)
        self.env_patch.stop()

    async def test_register_login_profile_duplicate_and_logout(self):
        registration = {
            "name": "SmartBite Test User",
            "email": "Test.User@example.com",
            "password": "secure-test-password",
            "confirm_password": "secure-test-password",
        }

        unauthenticated_profile = await self.client.get("/auth/me")
        self.assertEqual(unauthenticated_profile.status_code, 401)

        response = await self.client.post("/auth/register", json=registration)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(set(response.json()), {"id", "name", "email"})
        self.assertEqual(response.json()["email"], "test.user@example.com")
        stored_user = self.session.users[0]
        self.assertIsInstance(stored_user.id, UUID)
        self.assertNotEqual(stored_user.password_hash, registration["password"])
        self.assertTrue(
            auth.PASSWORD_HASHER.verify(
                registration["password"],
                stored_user.password_hash,
            )
        )

        duplicate = await self.client.post(
            "/auth/register",
            json={**registration, "email": "test.user@EXAMPLE.com"},
        )
        self.assertEqual(duplicate.status_code, 409)

        incorrect_login = await self.client.post(
            "/auth/login",
            json={"email": registration["email"], "password": "incorrect-password"},
        )
        self.assertEqual(incorrect_login.status_code, 401)

        login = await self.client.post(
            "/auth/login",
            json={"email": registration["email"], "password": registration["password"]},
        )
        self.assertEqual(login.status_code, 200)
        self.assertNotIn("access_token", login.json())
        self.assertNotIn("password_hash", login.json())
        cookie = login.headers["set-cookie"].lower()
        self.assertIn("httponly", cookie)
        self.assertIn("samesite=lax", cookie)
        self.assertNotIn("; secure", cookie)

        profile = await self.client.get("/auth/me")
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.json()["email"], "test.user@example.com")
        self.assertNotIn("password_hash", profile.json())

        logout = await self.client.post("/auth/logout")
        self.assertEqual(logout.status_code, 200)
        self.assertIn("max-age=0", logout.headers["set-cookie"].lower())
        profile_after_logout = await self.client.get("/auth/me")
        self.assertEqual(profile_after_logout.status_code, 401)

    async def test_invalid_token_is_cleared(self):
        self.client.cookies.set(auth.COOKIE_NAME, "invalid-token")
        invalid_profile = await self.client.get("/auth/me")
        self.assertEqual(invalid_profile.status_code, 401)
        self.assertIn("max-age=0", invalid_profile.headers["set-cookie"].lower())

    async def test_production_login_cookie_is_secure(self):
        registration = {
            "name": "Secure Cookie Test User",
            "email": "secure-cookie@example.com",
            "password": "secure-test-password",
            "confirm_password": "secure-test-password",
        }
        await self.client.post("/auth/register", json=registration)

        with patch.dict(os.environ, {"AUTH_COOKIE_SECURE": "true"}):
            login = await self.client.post(
                "/auth/login",
                json={
                    "email": registration["email"],
                    "password": registration["password"],
                },
            )

        self.assertEqual(login.status_code, 200)
        cookie = login.headers["set-cookie"].lower()
        self.assertIn("; secure", cookie)
        self.assertIn("samesite=none", cookie)


if __name__ == "__main__":
    unittest.main()
