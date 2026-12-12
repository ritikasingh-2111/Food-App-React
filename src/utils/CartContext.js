import {
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import { FASTAPI_BASE_URL } from "./constants";
import { useAuth } from "./AuthContext";

const CART_STORAGE_KEY = "smartbite-cart";
const CartContext = createContext(null);

const getCartKey = (restaurantId, itemId) => `${restaurantId}:${itemId}`;

const readStoredCart = () => {
  try {
    const storedCart = window.localStorage.getItem(CART_STORAGE_KEY);
    if (!storedCart) return [];

    const parsedCart = JSON.parse(storedCart);
    if (!Array.isArray(parsedCart)) {
      throw new Error("Stored cart must be an array.");
    }

    return parsedCart.filter(
      (item) =>
        item &&
        typeof item.id === "string" &&
        typeof item.restaurantId === "string" &&
        typeof item.name === "string" &&
        Number.isFinite(item.price) &&
        Number.isInteger(item.quantity) &&
        item.quantity > 0
    );
  } catch (error) {
    console.error("Could not restore the saved guest cart:", error);
    return [];
  }
};

const requestCart = async (method, items, signal) => {
  let response;
  try {
    response = await fetch(`${FASTAPI_BASE_URL}/cart`, {
      method,
      credentials: "include",
      signal,
      headers: items ? { "Content-Type": "application/json" } : undefined,
      body: items ? JSON.stringify({ items }) : undefined,
    });
  } catch (error) {
    if (error.name === "AbortError") throw error;
    if (error instanceof TypeError) {
      throw new Error("Could not reach the cart service. Check that FastAPI is running.");
    }
    throw error;
  }

  let payload;
  try {
    payload = await response.json();
  } catch {
    throw new Error("The cart service returned an invalid response.");
  }

  if (!response.ok) {
    throw new Error(payload.detail || "Could not update your cart.");
  }
  if (!Array.isArray(payload.items)) {
    throw new Error("The cart service returned an invalid items list.");
  }
  return payload.items;
};

const mergeCartItems = (savedItems, guestItems) => {
  const mergedItems = savedItems.map((item) => ({ ...item }));

  guestItems.forEach((guestItem) => {
    const key = getCartKey(guestItem.restaurantId, guestItem.id);
    const existing = mergedItems.find(
      (item) => getCartKey(item.restaurantId, item.id) === key
    );

    if (existing) {
      existing.quantity += guestItem.quantity;
    } else {
      mergedItems.push({
        ...guestItem,
        restaurantName: guestItem.restaurantName || "Restaurant",
        imageId: guestItem.imageId || "",
      });
    }
  });

  return mergedItems;
};

const writeGuestCart = (items) => {
  try {
    window.localStorage.setItem(CART_STORAGE_KEY, JSON.stringify(items));
  } catch (error) {
    console.error("Could not save the guest cart to this browser:", error);
  }
};

export const CartProvider = ({ children }) => {
  const { user, loading: authLoading } = useAuth();
  const [guestItems, setGuestItems] = useState(readStoredCart);
  const [accountItems, setAccountItems] = useState([]);
  const [cartLoading, setCartLoading] = useState(true);
  const [cartError, setCartError] = useState("");
  const [loadRetry, setLoadRetry] = useState(0);
  const [saveRetry, setSaveRetry] = useState(0);
  const activeUserIdRef = useRef(null);
  const hydratedUserIdRef = useRef(null);
  const lastSavedRef = useRef({ userId: null, snapshot: "" });
  const saveQueueRef = useRef(Promise.resolve());
  const accountItemsRef = useRef(accountItems);
  const userId = user?.id || null;

  activeUserIdRef.current = authLoading ? null : userId;
  accountItemsRef.current = accountItems;

  useEffect(() => {
    if (!authLoading && !user) {
      writeGuestCart(guestItems);
    }
  }, [authLoading, guestItems, user]);

  useEffect(() => {
    if (authLoading) {
      setCartLoading(true);
      return undefined;
    }

    if (!userId) {
      hydratedUserIdRef.current = null;
      lastSavedRef.current = { userId: null, snapshot: "" };
      setAccountItems([]);
      setCartError("");
      setCartLoading(false);
      return undefined;
    }

    const controller = new AbortController();
    hydratedUserIdRef.current = null;
    lastSavedRef.current = { userId, snapshot: "" };
    setAccountItems([]);
    setCartError("");
    setCartLoading(true);

    const loadAccountCart = async () => {
      try {
        const savedItems = await requestCart("GET", undefined, controller.signal);
        const mergedItems = mergeCartItems(savedItems, guestItems);
        const accountCart =
          guestItems.length > 0
            ? await requestCart("PUT", mergedItems, controller.signal)
            : savedItems;

        if (controller.signal.aborted || activeUserIdRef.current !== userId) return;

        if (guestItems.length > 0) {
          setGuestItems([]);
          writeGuestCart([]);
        }

        hydratedUserIdRef.current = userId;
        lastSavedRef.current = {
          userId,
          snapshot: JSON.stringify(accountCart),
        };
        setAccountItems(accountCart);
        setCartLoading(false);
      } catch (error) {
        if (error.name !== "AbortError" && activeUserIdRef.current === userId) {
          console.error("Could not load the account cart:", error);
          setCartError(error.message);
          setCartLoading(false);
        }
      }
    };

    loadAccountCart();
    return () => controller.abort();
  }, [authLoading, userId, loadRetry]);

  useEffect(() => {
    if (authLoading || !userId || cartLoading || hydratedUserIdRef.current !== userId) {
      return undefined;
    }

    const snapshot = JSON.stringify(accountItems);
    if (
      lastSavedRef.current.userId === userId &&
      lastSavedRef.current.snapshot === snapshot
    ) {
      return undefined;
    }

    const save = saveQueueRef.current
      .catch(() => undefined)
      .then(async () => {
        if (
          activeUserIdRef.current !== userId ||
          hydratedUserIdRef.current !== userId
        ) {
          return;
        }

        const savedItems = await requestCart("PUT", accountItems, undefined);
        if (activeUserIdRef.current !== userId) return;

        lastSavedRef.current = {
          userId,
          snapshot: JSON.stringify(savedItems),
        };
        if (JSON.stringify(accountItemsRef.current) === snapshot) {
          setAccountItems(savedItems);
        }
        setCartError("");
      })
      .catch((error) => {
        if (activeUserIdRef.current === userId) {
          console.error("Could not save the account cart:", error);
          setCartError(error.message);
        }
      });

    saveQueueRef.current = save;
  }, [accountItems, authLoading, cartLoading, saveRetry, userId]);

  const cartReady =
    !authLoading && (!userId || hydratedUserIdRef.current === userId);
  const items = authLoading
    ? []
    : userId
      ? cartReady
        ? accountItems
        : []
      : guestItems;
  const itemCount = items.reduce((count, item) => count + item.quantity, 0);

  const updateItems = (update) => {
    if (!cartReady) return;
    if (userId) {
      setAccountItems(update);
    } else {
      setGuestItems(update);
    }
  };

  const addItem = (restaurant, menuItem) => {
    const id = String(menuItem.id || "");
    const restaurantId = String(restaurant.id || "");
    const price = menuItem.price;

    if (
      !id ||
      !restaurantId ||
      !menuItem.name ||
      typeof price !== "number" ||
      !Number.isFinite(price) ||
      price < 0
    ) {
      console.error("Could not add a menu item with incomplete cart details.");
      return;
    }

    const key = getCartKey(restaurantId, id);
    const cartItem = {
      id,
      restaurantId,
      restaurantName: restaurant.name || "Restaurant",
      name: menuItem.name,
      price,
      imageId: menuItem.imageId || "",
    };

    updateItems((currentItems) => {
      const existingItem = currentItems.find(
        (item) => getCartKey(item.restaurantId, item.id) === key
      );

      if (existingItem) {
        return currentItems.map((item) =>
          getCartKey(item.restaurantId, item.id) === key
            ? { ...item, quantity: item.quantity + 1 }
            : item
        );
      }

      return [...currentItems, { ...cartItem, quantity: 1 }];
    });
  };

  const incrementItem = (key) => {
    updateItems((currentItems) =>
      currentItems.map((item) =>
        getCartKey(item.restaurantId, item.id) === key
          ? { ...item, quantity: item.quantity + 1 }
          : item
      )
    );
  };

  const decrementItem = (key) => {
    updateItems((currentItems) =>
      currentItems
        .map((item) =>
          getCartKey(item.restaurantId, item.id) === key
            ? { ...item, quantity: item.quantity - 1 }
            : item
        )
        .filter((item) => item.quantity > 0)
    );
  };

  const removeItem = (key) => {
    updateItems((currentItems) =>
      currentItems.filter(
        (item) => getCartKey(item.restaurantId, item.id) !== key
      )
    );
  };

  const clearCart = () => updateItems([]);

  const retry = () => {
    if (userId && hydratedUserIdRef.current === userId) {
      setSaveRetry((count) => count + 1);
    } else {
      setLoadRetry((count) => count + 1);
    }
  };

  const flushCart = async () => {
    if (!userId || !cartReady) return;

    await saveQueueRef.current.catch(() => undefined);
    if (activeUserIdRef.current !== userId) return;

    const currentItems = accountItemsRef.current;
    const snapshot = JSON.stringify(currentItems);
    if (
      lastSavedRef.current.userId === userId &&
      lastSavedRef.current.snapshot === snapshot
    ) {
      return;
    }

    try {
      const savedItems = await requestCart("PUT", currentItems, undefined);
      if (activeUserIdRef.current !== userId) return;
      lastSavedRef.current = {
        userId,
        snapshot: JSON.stringify(savedItems),
      };
      setAccountItems(savedItems);
      setCartError("");
    } catch (error) {
      setCartError(error.message);
      throw error;
    }
  };

  const value = {
    items,
    itemCount,
    loading: authLoading || cartLoading,
    ready: cartReady,
    error: cartError,
    retry,
    flushCart,
    addItem,
    incrementItem,
    decrementItem,
    removeItem,
    clearCart,
  };

  return <CartContext.Provider value={value}>{children}</CartContext.Provider>;
};

export const useCart = () => {
  const context = useContext(CartContext);
  if (!context) {
    throw new Error("useCart must be used within a CartProvider.");
  }
  return context;
};

export const getCartItemKey = (item) =>
  getCartKey(item.restaurantId, item.id);
