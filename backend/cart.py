from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StringConstraints
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from auth import _current_user
from database import Cart, CartItem as CartItemModel, User, get_db


router = APIRouter()

CartText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
ImageId = Annotated[str, StringConstraints(max_length=1000)]


class CartItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: CartText
    restaurantId: CartText
    restaurantName: CartText
    name: CartText
    price: float = Field(ge=0, allow_inf_nan=False)
    imageId: ImageId = ""
    quantity: StrictInt = Field(gt=0)


class CartUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[CartItem] = Field(max_length=500)


class CartResponse(BaseModel):
    items: list[CartItem]


async def _authenticated_user(
    user: User | None = Depends(_current_user),
):
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated.",
        )
    return user


async def _get_cart(session: AsyncSession, user_id):
    return await session.scalar(
        select(Cart)
        .options(selectinload(Cart.items))
        .where(Cart.user_id == user_id)
    )


def _serialize_item(item: CartItemModel):
    return {
        "id": item.item_id,
        "restaurantId": item.restaurant_id,
        "restaurantName": item.restaurant_name,
        "name": item.name,
        "price": item.price,
        "imageId": item.image_id,
        "quantity": item.quantity,
    }


def _item_model(item: CartItem, position: int):
    return CartItemModel(
        id=uuid4(),
        item_id=item.id,
        restaurant_id=item.restaurantId,
        restaurant_name=item.restaurantName,
        name=item.name,
        price=item.price,
        image_id=item.imageId,
        quantity=item.quantity,
        position=position,
    )


@router.get("", response_model=CartResponse)
async def get_cart(
    user=Depends(_authenticated_user),
    session: AsyncSession = Depends(get_db),
):
    try:
        cart = await _get_cart(session, user.id)
    except SQLAlchemyError as err:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="PostgreSQL is unavailable; cart storage is temporarily unavailable.",
        ) from err
    return {"items": [_serialize_item(item) for item in cart.items] if cart else []}


@router.put("", response_model=CartResponse)
async def replace_cart(
    request: CartUpdate,
    user=Depends(_authenticated_user),
    session: AsyncSession = Depends(get_db),
):
    try:
        cart = await _get_cart(session, user.id)
        if cart is None:
            cart = Cart(id=uuid4(), user_id=user.id)
            session.add(cart)

        cart.items = [
            _item_model(item, position)
            for position, item in enumerate(request.items)
        ]
        await session.commit()
    except SQLAlchemyError as err:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="PostgreSQL is unavailable; cart storage is temporarily unavailable.",
        ) from err

    return {"items": [item.model_dump() for item in request.items]}


@router.delete("", response_model=CartResponse)
async def clear_cart(
    user=Depends(_authenticated_user),
    session: AsyncSession = Depends(get_db),
):
    try:
        cart = await _get_cart(session, user.id)
        if cart is not None:
            cart.items = []
            await session.commit()
    except SQLAlchemyError as err:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="PostgreSQL is unavailable; cart storage is temporarily unavailable.",
        ) from err
    return {"items": []}


@router.delete(
    "/items/{restaurant_id}/{item_id}",
    response_model=CartResponse,
)
async def remove_cart_item(
    restaurant_id: str,
    item_id: str,
    user=Depends(_authenticated_user),
    session: AsyncSession = Depends(get_db),
):
    try:
        cart = await _get_cart(session, user.id)
        if cart is None:
            return {"items": []}

        cart.items = [
            item
            for item in cart.items
            if not (
                item.restaurant_id == restaurant_id
                and item.item_id == item_id
            )
        ]
        await session.commit()
    except SQLAlchemyError as err:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="PostgreSQL is unavailable; cart storage is temporarily unavailable.",
        ) from err
    return {"items": [_serialize_item(item) for item in cart.items]}
