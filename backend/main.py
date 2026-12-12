
import httpx

from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pymongo.errors import PyMongoError

from auth import router as auth_router
from cart import router as cart_router
from database import restaurants_collection, client


class Restaurant(BaseModel):
    name: str
    cuisine: str
    rating: float


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await client.close()


app = FastAPI(lifespan=lifespan)

# Authentication and cart routers
app.include_router(auth_router, prefix="/auth", tags=["auth"])
app.include_router(cart_router, prefix="/cart", tags=["cart"])


# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:1234",
        "http://127.0.0.1:1234",
        "https://food-app-react-pied.vercel.app"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def home():
    return {"message": "Welcome to SmartBite API!"}


@app.get("/health")
def health():
    return {"status": "Backend is running"}


# Add restaurant to MongoDB
@app.post("/restaurants")
async def add_restaurant(restaurant: Restaurant):
    try:
        result = await restaurants_collection.insert_one(
            restaurant.model_dump()
        )
    except PyMongoError as err:
        raise HTTPException(
            status_code=503,
            detail="MongoDB is unavailable; restaurant storage is temporarily unavailable.",
        ) from err

    return {
        "message": "Restaurant added successfully",
        "id": str(result.inserted_id)
    }


# Get restaurants from MongoDB
@app.get("/restaurants")
async def get_restaurants():
    restaurants = []

    try:
        async for restaurant in restaurants_collection.find():
            restaurant["_id"] = str(restaurant["_id"])
            restaurants.append(restaurant)
    except PyMongoError as err:
        raise HTTPException(
            status_code=503,
            detail="MongoDB is unavailable; restaurant storage is temporarily unavailable.",
        ) from err

    return restaurants


# Get restaurants from Swiggy
@app.get("/api/restaurants")
async def get_swiggy_restaurants(lat: float, lng: float):

    url = (
        "https://www.swiggy.com/dapi/restaurants/list/v5"
        f"?lat={lat}&lng={lng}"
        "&is-seo-homepage-enabled=true"
        "&page_type=DESKTOP_WEB_LISTING"
    )

    try:
        async with httpx.AsyncClient(timeout=30) as http_client:
            response = await http_client.get(
                url,
                headers={"User-Agent": "Mozilla/5.0"}
            )

            response.raise_for_status()
            return response.json()

    except httpx.HTTPError as err:
        raise HTTPException(
            status_code=502,
            detail=f"Swiggy restaurant request failed: {err}"
        )


# Get restaurant menu from Swiggy
@app.get("/api/menu")
async def get_swiggy_menu(
    lat: float,
    lng: float,
    restaurantId: str = Query(
        ...,
        min_length=1,
        pattern="^[0-9]+$"
    )
):
    url = "https://www.swiggy.com/mapi/menu/pl"

    params = {
        "page-type": "REGULAR_MENU",
        "complete-menu": "true",
        "lat": lat,
        "lng": lng,
        "restaurantId": restaurantId,
    }

    try:
        async with httpx.AsyncClient(timeout=30) as http_client:
            response = await http_client.get(
                url,
                params=params,
                headers={"User-Agent": "Mozilla/5.0"}
            )

            response.raise_for_status()

    except httpx.HTTPStatusError as err:
        raise HTTPException(
            status_code=502,
            detail=(
                "Swiggy menu request failed with status "
                f"{err.response.status_code}."
            ),
        ) from err

    except httpx.RequestError as err:
        raise HTTPException(
            status_code=502,
            detail="Swiggy menu service could not be reached.",
        ) from err

    try:
        return response.json()

    except ValueError as err:
        raise HTTPException(
            status_code=502,
            detail="Swiggy returned an invalid menu response.",
        ) from err
