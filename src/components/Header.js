import { useState } from "react";
import { LOGO_URL } from "../utils/constants";
import { Link } from "react-router-dom";
import useOnlineStatus from "../utils/useOnlineStatus";
import { useCart } from "../utils/CartContext";
import { useAuth } from "../utils/AuthContext";

export const Header = () => {
  const [menuOpen, setMenuOpen] = useState(false);
  const [logoutError, setLogoutError] = useState("");
  const isOnline = useOnlineStatus();
  const { itemCount, flushCart } = useCart();
  const { user, loading: authLoading, logout } = useAuth();

  const handleLogout = async () => {
    setLogoutError("");
    try {
      await flushCart();
      await logout();
      setMenuOpen(false);
    } catch (error) {
      setLogoutError(error.message);
    }
  };

  return (
    <header className="header">
      <Link className="brand" to="/" onClick={() => setMenuOpen(false)} aria-label="SmartBite home">
        <img className="brand-logo" src={LOGO_URL} alt="" />
        <span className="brand-name">Smart<span>Bite</span></span>
      </Link>
      <button
        className="hamburger-btn"
        aria-label="Toggle navigation menu"
        aria-expanded={menuOpen}
        onClick={() => setMenuOpen((open) => !open)}
      >
        <i className={menuOpen ? "ri-close-line" : "ri-menu-line"} aria-hidden="true"></i>
      </button>

      <nav className={"nav-items" + (menuOpen ? " nav-items-open" : "")} aria-label="Main navigation">
        <ul>
          <li className="online-status" aria-label={isOnline ? "Service online" : "You are offline"}>
            <span className={"status-dot" + (isOnline ? "" : " offline")} aria-hidden="true"></span>
            {isOnline ? "Online" : "Offline"}
          </li>
          <li><Link to="/" onClick={() => setMenuOpen(false)}>Home</Link></li>
          <li><Link to="/about" onClick={() => setMenuOpen(false)}>About</Link></li>
          <li><Link to="/contact" onClick={() => setMenuOpen(false)}>Contact</Link></li>
          <li>
            <Link
              className="cart-link"
              to="/cart"
              onClick={() => setMenuOpen(false)}
              aria-label={`Cart, ${itemCount} ${itemCount === 1 ? "item" : "items"}`}
            >
              <i className="ri-shopping-bag-3-line" aria-hidden="true"></i>
              <span>Cart</span>
              <span className="cart-count" aria-hidden="true">{itemCount}</span>
            </Link>
          </li>
          {authLoading ? (
            <li className="auth-nav-loading" role="status">Checking account...</li>
          ) : user ? (
            <>
              <li>
                <Link
                  className="profile-nav-link"
                  to="/profile"
                  onClick={() => setMenuOpen(false)}
                >
                  {user.name}
                </Link>
              </li>
              <li>
                <button className="login-btn" onClick={handleLogout}>Log out</button>
              </li>
            </>
          ) : (
            <>
              <li>
                <Link className="login-link" to="/login" onClick={() => setMenuOpen(false)}>
                  Log in
                </Link>
              </li>
              <li>
                <Link className="signup-nav-link" to="/signup" onClick={() => setMenuOpen(false)}>
                  Sign up
                </Link>
              </li>
            </>
          )}
        </ul>
        {logoutError && <p className="auth-nav-error" role="alert">{logoutError}</p>}
      </nav>
    </header>
  );
};

export const FakeHeader = () => {
  return <div className="fakeheader"></div>;
};