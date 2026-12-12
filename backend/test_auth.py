import copy
import os
import re
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from bson import ObjectId

import auth
from main import app


class InMemoryUsersCollection:
    def __init__(self):
        self.documents = []
        self.unique_email_index = False

    async def create_index(self, field, unique=False, sparse=False):
        self.unique_email_index = unique and sparse and field == "email_normalized"
        return "email_normalized_1"

    async def find_one(self, query):
        if "email_normalized" in query:
            return next(
                (
                    copy.deepcopy(user)
                    for user in self.documents
                    if user.get("email_normalized") == query["email_normalized"]
                ),
                None,
            )

        if "email" in query:
            expression = query["email"]["$regex"]
            return next(
                (
                    copy.deepcopy(user)
                    for user in self.documents
                    if re.search(expression, user.get("email", ""), re.IGNORECASE)
                ),
                None,
            )

        if "_id" in query:
            return next(
                (
                    copy.deepcopy(user)
                    for user in self.documents
                    if user["_id"] == query["_id"]
                ),
                None,
            )
        return None

    async def insert_one(self, document):
        stored_document = copy.deepcopy(document)
        stored_document["_id"] = ObjectId()
        self.documents.append(stored_document)
        return SimpleNamespace(inserted_id=stored_document["_id"])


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
        self.original_collection = auth.users_collection
        self.users = InMemoryUsersCollection()
        auth.users_collection = self.users
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        )

    async def asyncTearDown(self):
        await self.client.aclose()
        auth.users_collection = self.original_collection
        self.env_patch.stop()

    async def test_register_login_profile_and_logout(self):
        registration = {
            "name": "SmartBite Test User",
            "email": "Test.User@example.com",
            "password": "secure-test-password",
            "confirm_password": "secure-test-password",
        }

        unauthenticated_profile = await self.client.get("/auth/me")
        self.assertEqual(unauthenticated_profile.status_code, 401)

        self.client.cookies.set(auth.COOKIE_NAME, "invalid-token")
        invalid_profile = await self.client.get("/auth/me")
        self.assertEqual(invalid_profile.status_code, 401)
        self.assertIn("max-age=0", invalid_profile.headers["set-cookie"].lower())

        response = await self.client.post("/auth/register", json=registration)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            set(response.json()),
            {"id", "name", "email"},
        )
        stored_user = self.users.documents[0]
        self.assertTrue(self.users.unique_email_index)
        self.assertNotIn("password", stored_user)
        self.assertNotEqual(stored_user["password_hash"], registration["password"])
        self.assertTrue(
            auth.PASSWORD_HASHER.verify(
                registration["password"],
                stored_user["password_hash"],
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

        profile = await self.client.get("/auth/me")
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.json()["email"], "test.user@example.com")
        self.assertNotIn("password_hash", profile.json())

        logout = await self.client.post("/auth/logout")
        self.assertEqual(logout.status_code, 200)
        self.assertIn("max-age=0", logout.headers["set-cookie"].lower())
        profile_after_logout = await self.client.get("/auth/me")
        self.assertEqual(profile_after_logout.status_code, 401)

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
        self.assertIn("; secure", login.headers["set-cookie"].lower())


if __name__ == "__main__":
    unittest.main()
