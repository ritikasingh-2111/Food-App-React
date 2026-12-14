import unittest
from types import SimpleNamespace

import httpx

from database import Restaurant, get_db
from main import app


class FakeSession:
    def __init__(self):
        self.restaurants = []
        self.pending = []

    def add(self, restaurant):
        self.pending.append(restaurant)

    async def commit(self):
        self.restaurants.extend(self.pending)
        self.pending.clear()

    async def rollback(self):
        self.pending.clear()

    async def scalars(self, statement):
        return SimpleNamespace(all=lambda: list(self.restaurants))


class RestaurantApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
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

    async def test_restaurant_create_and_list_contract(self):
        created = await self.client.post(
            "/restaurants",
            json={"name": "Test Restaurant", "cuisine": "Italian", "rating": 4.5},
        )
        self.assertEqual(created.status_code, 200)
        self.assertEqual(created.json()["message"], "Restaurant added successfully")

        listed = await self.client.get("/restaurants")
        self.assertEqual(
            listed.json(),
            [
                {
                    "_id": created.json()["id"],
                    "name": "Test Restaurant",
                    "cuisine": "Italian",
                    "rating": 4.5,
                }
            ],
        )
        self.assertEqual(len(self.session.restaurants), 1)


if __name__ == "__main__":
    unittest.main()
