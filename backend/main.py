
import httpx

from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from auth import router as auth_router
from cart import router as cart_router
from database import (
    Restaurant as RestaurantModel,
    close_database,
    get_db,
    initialize_database,
)


class Restaurant(BaseModel):
    name: str
    cuisine: str
    rating: float


@asynccontextmanager
async def lifespan(app: FastAPI):
    await initialize_database()
    try:
        yield
    finally:
        await close_database()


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


@app.post("/restaurants")
async def add_restaurant(
    restaurant: Restaurant,
    session: AsyncSession = Depends(get_db),
):
    stored_restaurant = RestaurantModel(
        id=uuid4(),
        **restaurant.model_dump(),
    )
    try:
        session.add(stored_restaurant)
        await session.commit()
    except SQLAlchemyError as err:
        await session.rollback()
        raise HTTPException(
            status_code=503,
            detail="PostgreSQL is unavailable; restaurant storage is temporarily unavailable.",
        ) from err

    return {
        "message": "Restaurant added successfully",
        "id": str(stored_restaurant.id)
    }


@app.get("/restaurants")
async def get_restaurants(session: AsyncSession = Depends(get_db)):
    try:
        result = await session.scalars(select(RestaurantModel))
        restaurants = result.all()
    except SQLAlchemyError as err:
        raise HTTPException(
            status_code=503,
            detail="PostgreSQL is unavailable; restaurant storage is temporarily unavailable.",
        ) from err

    return [
        {
            "_id": str(restaurant.id),
            "name": restaurant.name,
            "cuisine": restaurant.cuisine,
            "rating": restaurant.rating,
        }
        for restaurant in restaurants
    ]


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
