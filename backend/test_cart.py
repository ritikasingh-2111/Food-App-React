import os
import unittest
from uuid import uuid4
from unittest.mock import patch

import httpx

import auth
from database import Cart, User, get_db
from main import app


class FakeSession:
    def __init__(self, users):
        self.users = users
        self.carts = []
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
        records = self.carts if model is Cart else self.users
        return next(
            (record for record in records if getattr(record, field) == value),
            None,
        )

    def add(self, record):
        self.pending.append(record)

    async def commit(self):
        self.carts.extend(
            record for record in self.pending if isinstance(record, Cart)
        )
        self.pending.clear()

    async def rollback(self):
        self.pending.clear()


class CartApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.env_patch = patch.dict(
            os.environ,
            {
                "JWT_SECRET": "test-only-signing-secret-with-adequate-length",
                "AUTH_COOKIE_SECURE": "false",
            },
        )
        self.env_patch.start()
        self.user_a = User(
            id=uuid4(),
            name="User A",
            email="user-a@example.com",
            password_hash=auth.PASSWORD_HASHER.hash("password-for-user-a"),
        )
        self.user_b = User(
            id=uuid4(),
            name="User B",
            email="user-b@example.com",
            password_hash=auth.PASSWORD_HASHER.hash("password-for-user-b"),
        )
        self.session = FakeSession([self.user_a, self.user_b])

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

    def authenticate_as(self, user):
        token = auth._create_access_token(user.id, 60)
        self.client.cookies.clear()
        self.client.cookies.set(auth.COOKIE_NAME, token)

    async def test_cart_requires_authentication_on_every_endpoint(self):
        item = {
            "id": "item-1",
            "restaurantId": "restaurant-1",
            "restaurantName": "Test Restaurant",
            "name": "Test Meal",
            "price": 10,
            "quantity": 1,
        }
        responses = [
            await self.client.get("/cart"),
            await self.client.put("/cart", json={"items": [item]}),
            await self.client.delete("/cart"),
            await self.client.delete("/cart/items/restaurant-1/item-1"),
        ]
        self.assertEqual([response.status_code for response in responses], [401] * 4)

    async def test_cart_persists_and_is_scoped_to_authenticated_user(self):
        self.authenticate_as(self.user_a)
        empty_cart = await self.client.get("/cart")
        self.assertEqual(empty_cart.status_code, 200)
        self.assertEqual(empty_cart.json(), {"items": []})

        items = [
            {
                "id": "shared-item-id",
                "restaurantId": "restaurant-a",
                "restaurantName": "Restaurant A",
                "name": "Paneer Pizza",
                "price": 250,
                "imageId": "image-a",
                "quantity": 2,
            },
            {
                "id": "shared-item-id",
                "restaurantId": "restaurant-b",
                "restaurantName": "Restaurant B",
                "name": "Veg Burger",
                "price": 120,
                "quantity": 1,
            },
        ]
        saved = await self.client.put("/cart", json={"items": items})
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(
            saved.json()["items"],
            [
                {**items[0], "price": 250.0},
                {**items[1], "price": 120.0, "imageId": ""},
            ],
        )
        persisted_after_refresh = await self.client.get("/cart")
        self.assertEqual(persisted_after_refresh.json(), saved.json())

        incremented = [{**items[0], "quantity": 3}, items[1]]
        saved_increment = await self.client.put(
            "/cart",
            json={"items": incremented},
        )
        self.assertEqual(saved_increment.json()["items"][0]["quantity"], 3)
        decremented = [{**items[0], "quantity": 2}, items[1]]
        saved_decrement = await self.client.put(
            "/cart",
            json={"items": decremented},
        )
        self.assertEqual(saved_decrement.json()["items"][0]["quantity"], 2)

        await self.client.post("/auth/logout")
        login = await self.client.post(
            "/auth/login",
            json={
                "email": self.user_a.email,
                "password": "password-for-user-a",
            },
        )
        self.assertEqual(login.status_code, 200)
        persisted_after_login = await self.client.get("/cart")
        self.assertEqual(persisted_after_login.json(), saved_decrement.json())

        self.authenticate_as(self.user_b)
        user_b_cart = await self.client.get("/cart")
        self.assertEqual(user_b_cart.json(), {"items": []})
        await self.client.put("/cart", json={"items": [items[0]]})
        self.assertEqual(len(self.session.carts), 2)

        self.authenticate_as(self.user_a)
        removed = await self.client.delete(
            "/cart/items/restaurant-a/shared-item-id"
        )
        self.assertEqual(removed.status_code, 200)
        self.assertEqual(
            [item["restaurantId"] for item in removed.json()["items"]],
            ["restaurant-b"],
        )

        cleared = await self.client.delete("/cart")
        self.assertEqual(cleared.json(), {"items": []})
        self.assertEqual((await self.client.get("/cart")).json(), {"items": []})

        replaced_with_empty = await self.client.put("/cart", json={"items": []})
        self.assertEqual(replaced_with_empty.json(), {"items": []})

    async def test_cart_rejects_invalid_price_and_quantity(self):
        self.authenticate_as(self.user_a)
        invalid_items = [
            {
                "id": "item-1",
                "restaurantId": "restaurant-1",
                "restaurantName": "Test Restaurant",
                "name": "Test Meal",
                "price": -1,
                "quantity": 1,
            },
            {
                "id": "item-1",
                "restaurantId": "restaurant-1",
                "restaurantName": "Test Restaurant",
                "name": "Test Meal",
                "price": 10,
                "quantity": 0,
            },
        ]
        for item in invalid_items:
            response = await self.client.put("/cart", json={"items": [item]})
            self.assertEqual(response.status_code, 422)
        self.assertEqual(self.session.carts, [])


if __name__ == "__main__":
    unittest.main()
