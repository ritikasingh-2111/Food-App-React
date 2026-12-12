export const CDN_URL="https://media-assets.swiggy.com/swiggy/image/upload/fl_lossy,f_auto,q_auto,w_660/";

export const LOGO_URL="https://www.logodesign.net/logo/smoking-burger-with-lettuce-3624ld.png";

const pageProtocol = typeof window === "undefined" ? "http:" : window.location.protocol;
const pageHostname = typeof window === "undefined" ? "127.0.0.1" : window.location.hostname;

const isLocalhost =
  window.location.hostname === "localhost" ||
  window.location.hostname === "127.0.0.1";

export const FASTAPI_BASE_URL = isLocalhost
  ? "http://localhost:8001"
  : "https://smartbite-api-112n.onrender.com";
export const SWIGGY_API_URL =
  `${FASTAPI_BASE_URL}/api/restaurants?lat=20.2503058&lng=85.8000129`;

export const FASTAPI_MENU_URL =
  `${FASTAPI_BASE_URL}/api/menu?lat=20.2503058&lng=85.8000129&restaurantId=`;

