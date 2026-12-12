import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import Shimmer from "./Shimmer";
import { CDN_URL, FASTAPI_MENU_URL } from "../utils/constants";
import { useCart } from "../utils/CartContext";

const ITEM_CATEGORY_TYPE =
  "type.googleapis.com/swiggy.presentation.food.v2.ItemCategory";

const formatPrice = (price) =>
  `₹${price.toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;

const getMenuCategories = (menuData) => {
  const groupedCard = menuData?.cards?.find(
    (card) => card?.groupedCard?.cardGroupMap?.REGULAR
  );
  const regularCards =
    groupedCard?.groupedCard?.cardGroupMap?.REGULAR?.cards || [];

  return regularCards
    .map((group) => group?.card?.card)
    .filter(
      (category) =>
        category &&
        (category["@type"] === ITEM_CATEGORY_TYPE ||
          Array.isArray(category.itemCards))
    )
    .map((category, categoryIndex) => ({
      id: category.categoryId || category.title || `menu-category-${categoryIndex}`,
      title: category.title || "Menu",
      items: (category.itemCards || [])
        .map((menuItem) => menuItem?.card?.info || menuItem?.info)
        .filter((item) => item?.name)
        .map((item) => {
          const priceValue = item.price ?? item.defaultPrice;
          const priceInPaise =
            priceValue === undefined || priceValue === null
              ? null
              : Number(priceValue);

          return {
            id: item.id ? String(item.id) : "",
            name: item.name,
            description: item.description || "",
            imageId: item.imageId || "",
            price:
              priceInPaise !== null && Number.isFinite(priceInPaise)
                ? priceInPaise / 100
                : null,
            isVeg:
              item.isVeg === true ||
              item.itemAttribute?.vegClassifier?.toLowerCase() === "veg",
          };
        }),
    }))
    .filter((category) => category.items.length > 0);
};

const RestaurantsMenu = () => {
  const { resId } = useParams();
  const {
    items,
    addItem,
    incrementItem,
    decrementItem,
    ready: cartReady,
    error: cartError,
    retry: retryCart,
  } = useCart();
  const [resInfo, setResInfo] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [retryCount, setRetryCount] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    const fetchMenu = async () => {
      setLoading(true);
      setError("");

      try {
        const response = await fetch(
          FASTAPI_MENU_URL + encodeURIComponent(resId),
          { signal: controller.signal }
        );

        if (!response.ok) {
          throw new Error(`Menu service returned status ${response.status}.`);
        }

        const payload = await response.json();
        if (!payload?.data) {
          throw new Error("The menu service returned no restaurant menu.");
        }
        setResInfo(payload.data);
      } catch (requestError) {
        if (requestError.name !== "AbortError") {
          console.error("Menu fetch error:", requestError);
          setError(requestError.message || "Unable to load this menu.");
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    };

    fetchMenu();
    return () => controller.abort();
  }, [resId, retryCount]);

  if (loading) {
    return <Shimmer />;
  }

  if (error) {
    return (
      <main className="menu-state" role="alert">
        <i className="ri-error-warning-line" aria-hidden="true"></i>
        <h1>We couldn't load this menu</h1>
        <p>{error}</p>
        <button
          className="primary-link-btn"
          onClick={() => setRetryCount((count) => count + 1)}
        >
          Try again
        </button>
      </main>
    );
  }

  const infoCard = resInfo?.cards?.find((card) => card?.card?.card?.info?.name);
  const restaurant =
    infoCard?.card?.card?.info || {};
  const restaurantName = restaurant.name || "Restaurant menu";
  const cuisines = Array.isArray(restaurant.cuisines)
    ? restaurant.cuisines.join(", ")
    : "";
  const categories = getMenuCategories(resInfo);

  return (
    <main className="menu-page">
      <header className="menu-header">
        <div>
          <p className="menu-eyebrow">Restaurant menu</p>
          <h1>{restaurantName}</h1>
          {(cuisines || restaurant.costForTwoMessage) && (
            <p className="menu-restaurant-meta">
              {[cuisines, restaurant.costForTwoMessage]
                .filter(Boolean)
                .join(" · ")}
            </p>
          )}
        </div>
        <Link className="menu-back-link" to="/">
          <i className="ri-arrow-left-line" aria-hidden="true"></i>
          Browse restaurants
        </Link>
      </header>

      {cartError && (
        <div className="cart-api-error" role="alert">
          <p>{cartError}</p>
          <button type="button" onClick={retryCart}>Try again</button>
        </div>
      )}

      {categories.length > 0 ? (
        <div className="menu-categories">
          {categories.map((category) => (
            <section
              className="menu-category"
              key={category.id}
              aria-labelledby={`category-${category.id}`}
            >
              <div className="menu-category-heading">
                <h2 id={`category-${category.id}`}>{category.title}</h2>
                <span>{category.items.length} items</span>
              </div>
              <div className="menu-item-list">
                {category.items.map((item, index) => {
                  const cartKey = `${resId}:${item.id}`;
                  const quantity =
                    items.find(
                      (cartItem) =>
                        cartItem.restaurantId === String(resId) &&
                        cartItem.id === item.id
                    )?.quantity || 0;

                  return (
                    <article
                      className="menu-item-card"
                      key={item.id || `${category.id}-${index}`}
                    >
                      <div className="menu-item-copy">
                        {item.isVeg && (
                          <span className="veg-indicator" aria-label="Vegetarian">
                            <span></span>
                          </span>
                        )}
                        <h3>{item.name}</h3>
                        <p className="menu-item-price">
                          {item.price === null
                            ? "Price unavailable"
                            : formatPrice(item.price)}
                        </p>
                        {item.description && (
                          <p className="menu-item-description">{item.description}</p>
                        )}
                      </div>
                      <div className="menu-item-action">
                        {item.imageId ? (
                          <img
                            src={CDN_URL + item.imageId}
                            alt={item.name}
                            loading="lazy"
                          />
                        ) : (
                          <div className="menu-image-placeholder" aria-hidden="true">
                            <i className="ri-restaurant-line"></i>
                          </div>
                        )}
                        {quantity > 0 ? (
                          <div
                            className="menu-quantity-selector"
                            role="group"
                            aria-label={`${item.name} quantity`}
                          >
                            <button
                              aria-label={`Decrease ${item.name} quantity`}
                              disabled={!cartReady}
                              onClick={() => decrementItem(cartKey)}
                            >
                              −
                            </button>
                            <span aria-live="polite">{quantity}</span>
                            <button
                              aria-label={`Increase ${item.name} quantity`}
                              disabled={!cartReady}
                              onClick={() => incrementItem(cartKey)}
                            >
                              +
                            </button>
                          </div>
                        ) : (
                          <button
                            className="menu-add-btn"
                            disabled={!item.id || item.price === null || !cartReady}
                            onClick={() =>
                              addItem(
                                { id: resId, name: restaurantName },
                                item
                              )
                            }
                          >
                            ADD
                          </button>
                        )}
                      </div>
                    </article>
                  );
                })}
              </div>
            </section>
          ))}
        </div>
      ) : (
        <section className="menu-state">
          <i className="ri-restaurant-line" aria-hidden="true"></i>
          <h2>No menu items are currently available.</h2>
          <p>Please check back later or choose another restaurant.</p>
        </section>
      )}
    </main>
  );
};

export default RestaurantsMenu;
