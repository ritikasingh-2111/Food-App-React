import copy
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from bson import ObjectId

import auth
import cart
from main import app


class InMemoryUsersCollection:
    def __init__(self):
        self.documents = []

    async def find_one(self, query):
        return next(
            (
                copy.deepcopy(user)
                for user in self.documents
                if user["_id"] == query.get("_id")
            ),
            None,
        )


class InMemoryCartsCollection:
    def __init__(self):
        self.documents = []
        self.unique_user_index = False

    async def create_index(self, field, unique=False):
        self.unique_user_index = field == "user_id" and unique
        return "user_id_1"

    async def find_one(self, query):
        return next(
            (
                copy.deepcopy(cart_document)
                for cart_document in self.documents
                if cart_document["user_id"] == query["user_id"]
            ),
            None,
        )

    async def update_one(self, query, update, upsert=False):
        cart_document = next(
            (
                document
                for document in self.documents
                if document["user_id"] == query["user_id"]
            ),
            None,
        )
        inserted = cart_document is None
        if inserted and upsert:
            cart_document = {"user_id": query["user_id"], "items": []}
            self.documents.append(cart_document)

        if cart_document is None:
            return SimpleNamespace(matched_count=0)

        cart_document.update(copy.deepcopy(update.get("$set", {})))
        if inserted:
            cart_document.update(copy.deepcopy(update.get("$setOnInsert", {})))

        pull = update.get("$pull", {}).get("items")
        if pull:
            cart_document["items"] = [
                item
                for item in cart_document.get("items", [])
                if not all(item.get(key) == value for key, value in pull.items())
            ]
        return SimpleNamespace(matched_count=1)


class CartApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.env_patch = patch.dict(
            os.environ,
            {"JWT_SECRET": "test-only-signing-secret-with-adequate-length"},
        )
        self.env_patch.start()
        self.original_users_collection = auth.users_collection
        self.original_carts_collection = cart.carts_collection
        self.users = InMemoryUsersCollection()
        self.carts = InMemoryCartsCollection()
        self.user_a = {"_id": ObjectId(), "name": "User A"}
        self.user_b = {"_id": ObjectId(), "name": "User B"}
        self.users.documents = [self.user_a, self.user_b]
        auth.users_collection = self.users
        cart.carts_collection = self.carts
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        )

    async def asyncTearDown(self):
        await self.client.aclose()
        auth.users_collection = self.original_users_collection
        cart.carts_collection = self.original_carts_collection
        self.env_patch.stop()

    def authenticate_as(self, user):
        token = auth._create_access_token(user["_id"], 60)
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

    async def test_cart_is_scoped_to_user_and_supports_all_operations(self):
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
        stored_cart = self.carts.documents[0]
        self.assertIsInstance(stored_cart["user_id"], ObjectId)
        self.assertEqual(stored_cart["user_id"], self.user_a["_id"])
        self.assertTrue(self.carts.unique_user_index)

        self.authenticate_as(self.user_b)
        user_b_cart = await self.client.get("/cart")
        self.assertEqual(user_b_cart.json(), {"items": []})
        await self.client.put("/cart", json={"items": [items[0]]})
        self.assertEqual(len(self.carts.documents), 2)

        self.authenticate_as(self.user_a)
        removed = await self.client.delete(
            "/cart/items/restaurant-a/shared-item-id"
        )
        self.assertEqual(removed.status_code, 200)
        self.assertEqual(
            [item["restaurantId"] for item in removed.json()["items"]],
            ["restaurant-b"],
        )

        replaced_with_empty = await self.client.put("/cart", json={"items": []})
        self.assertEqual(replaced_with_empty.json(), {"items": []})
        cleared = await self.client.delete("/cart")
        self.assertEqual(cleared.status_code, 200)
        self.assertEqual(cleared.json(), {"items": []})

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
        self.assertEqual(self.carts.documents, [])


if __name__ == "__main__":
    unittest.main()
