import { Link } from "react-router-dom";
import { CDN_URL } from "../utils/constants";
import { getCartItemKey, useCart } from "../utils/CartContext";

const formatPrice = (price) =>
  `₹${price.toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;

const Cart = () => {
  const {
    items,
    incrementItem,
    decrementItem,
    removeItem,
    clearCart,
    loading,
    ready,
    error,
    retry,
  } = useCart();

  if (loading) {
    return (
      <main className="cart-page">
        <section className="cart-empty" role="status">
          <h2>Loading your cart...</h2>
        </section>
      </main>
    );
  }

  if (!ready) {
    return (
      <main className="cart-page">
        <section className="menu-state" role="alert">
          <h1>We couldn't load your saved cart</h1>
          <p>{error || "Your cart is not available right now."}</p>
          <button className="primary-link-btn" type="button" onClick={retry}>
            Try again
          </button>
        </section>
      </main>
    );
  }

  const subtotal = items.reduce(
    (total, item) => total + item.price * item.quantity,
    0
  );

  return (
    <main className="cart-page">
      <div className="cart-heading">
        <div>
          <p className="menu-eyebrow">SmartBite</p>
          <h1>Your cart</h1>
          <p>Review your items before you dig in.</p>
        </div>
        {items.length > 0 && (
          <button className="clear-cart-btn" onClick={clearCart} disabled={!ready}>
            Clear cart
          </button>
        )}
      </div>
      {error && (
        <div className="cart-api-error" role="alert">
          <p>{error}</p>
          <button type="button" onClick={retry}>Try again</button>
        </div>
      )}

      {items.length === 0 ? (
        <section className="cart-empty">
          <i className="ri-shopping-bag-3-line" aria-hidden="true"></i>
          <h2>Your cart is empty</h2>
          <p>Explore a restaurant menu and add something delicious.</p>
          <Link className="primary-link-btn" to="/">
            Browse restaurants
          </Link>
        </section>
      ) : (
        <div className="cart-layout">
          <section className="cart-items" aria-label="Items in your cart">
            {items.map((item) => {
              const key = getCartItemKey(item);
              return (
                <article className="cart-item" key={key}>
                  {item.imageId ? (
                    <img
                      className="cart-item-image"
                      src={CDN_URL + item.imageId}
                      alt=""
                    />
                  ) : (
                    <div className="cart-item-image cart-image-placeholder">
                      <i className="ri-restaurant-line" aria-hidden="true"></i>
                    </div>
                  )}
                  <div className="cart-item-details">
                    <p className="cart-restaurant-name">{item.restaurantName}</p>
                    <h2>{item.name}</h2>
                    <p className="cart-item-price">{formatPrice(item.price)} each</p>
                    <div className="cart-item-controls">
                      <div className="quantity-control" aria-label={`Quantity: ${item.quantity}`}>
                        <button
                          aria-label={`Decrease ${item.name} quantity`}
                          disabled={!ready}
                          onClick={() => decrementItem(key)}
                        >
                          −
                        </button>
                        <span>{item.quantity}</span>
                        <button
                          aria-label={`Increase ${item.name} quantity`}
                          disabled={!ready}
                          onClick={() => incrementItem(key)}
                        >
                          +
                        </button>
                      </div>
                      <button
                        className="remove-item-btn"
                        disabled={!ready}
                        onClick={() => removeItem(key)}
                      >
                        Remove
                      </button>
                    </div>
                  </div>
                  <strong className="cart-line-total">
                    {formatPrice(item.price * item.quantity)}
                  </strong>
                </article>
              );
            })}
          </section>

          <aside className="cart-summary">
            <h2>Bill details</h2>
            <div className="cart-summary-row">
              <span>Subtotal</span>
              <strong>{formatPrice(subtotal)}</strong>
            </div>
            <div className="cart-summary-row cart-total-row">
              <span>Total (items only)</span>
              <strong>{formatPrice(subtotal)}</strong>
            </div>
            <p>Delivery fees and taxes are not included.</p>
            <Link className="continue-shopping-link" to="/">
              Continue browsing
            </Link>
          </aside>
        </div>
      )}
    </main>
  );
};

export default Cart;
