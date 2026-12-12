import RestaurantCard from "./RestaurantCard";
import { useEffect, useMemo, useState } from "react";
import Shimmer from "./Shimmer";
import { Link } from "react-router-dom";
import { CDN_URL, SWIGGY_API_URL } from "../utils/constants";
import useOnlineStatus from "../utils/useOnlineStatus";

const Body = () => {
  const [listOfRestaurants, setListOfRestaurants] = useState([]);
  const [searchText, setSearchText] = useState("");
  const [selectedCuisine, setSelectedCuisine] = useState("");
  const [topRatedOnly, setTopRatedOnly] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [retryCount, setRetryCount] = useState(0);
  const isOnline = useOnlineStatus();

  useEffect(() => {
    if (!isOnline) {
      setIsLoading(false);
      return undefined;
    }

    const controller = new AbortController();
    let active = true;
    setIsLoading(true);
    setLoadError("");

    const fetchRestaurants = async () => {
      try {
        const response = await fetch(SWIGGY_API_URL, {
          signal: controller.signal,
        });
        if (!response.ok) {
          throw new Error(`Restaurant request failed with status ${response.status}.`);
        }

        const json = await response.json();
        const restaurants = json?.data?.cards?.find(
          (card) => card?.card?.card?.gridElements?.infoWithStyle?.restaurants
        )?.card?.card?.gridElements?.infoWithStyle?.restaurants;

        if (!Array.isArray(restaurants)) {
          throw new Error("Restaurant response did not contain a restaurant list.");
        }
        if (active) setListOfRestaurants(restaurants);
      } catch (error) {
        if (error.name !== "AbortError" && active) {
          console.error("Restaurant list fetch error:", error);
          setLoadError("We couldn't load restaurants right now. Please try again.");
        }
      } finally {
        if (active) setIsLoading(false);
      }
    };

    fetchRestaurants();
    return () => {
      active = false;
      controller.abort();
    };
  }, [isOnline, retryCount]);

  const cuisines = useMemo(() => {
    const seen = new Set();
    return listOfRestaurants
      .flatMap((restaurant) => restaurant?.info?.cuisines || [])
      .filter((cuisine) => {
        const key = cuisine.trim().toLowerCase();
        if (!key || seen.has(key)) return false;
        seen.add(key);
        return true;
      })
      .slice(0, 8);
  }, [listOfRestaurants]);

  const filteredRestaurants = useMemo(() => {
    const query = searchText.trim().toLowerCase();
    return listOfRestaurants.filter((restaurant) => {
      const info = restaurant?.info || {};
      const matchesSearch =
        !query ||
        info.name?.toLowerCase().includes(query) ||
        info.cuisines?.some((cuisine) => cuisine.toLowerCase().includes(query));
      const matchesCuisine =
        !selectedCuisine ||
        info.cuisines?.some((cuisine) => cuisine.toLowerCase() === selectedCuisine.toLowerCase());
      const matchesRating = !topRatedOnly || Number(info.avgRating) > 4.5;

      return matchesSearch && matchesCuisine && matchesRating;
    });
  }, [listOfRestaurants, searchText, selectedCuisine, topRatedOnly]);

  const topRatedRestaurants = useMemo(
    () => filteredRestaurants.filter((restaurant) => Number(restaurant?.info?.avgRating) > 4.5),
    [filteredRestaurants]
  );

  if (!isOnline) {
    return (
      <div className="empty-state">
        <h2>You are offline</h2>
        <p>Please check your internet connection and try again.</p>
      </div>
    );
  }

  if (isLoading) {
    return <div role="status" aria-label="Loading restaurants"><Shimmer /></div>;
  }

  if (loadError && listOfRestaurants.length === 0) {
    return (
      <main className="home-page">
        <div className="empty-state" role="alert">
          <h3>Restaurants are temporarily unavailable</h3>
          <p>{loadError}</p>
          <button
            className="login-btn"
            type="button"
            onClick={() => setRetryCount((count) => count + 1)}
          >
            Try again
          </button>
        </div>
      </main>
    );
  }

  if (listOfRestaurants.length === 0) {
    return (
      <main className="home-page">
        <div className="empty-state">
          <h3>No restaurants available</h3>
          <p>Please check back in a little while.</p>
        </div>
      </main>
    );
  }

  return (
    <main className="home-page">
      <section className="hero">
        <div className="hero-copy">
          <p className="hero-eyebrow">Good food, good mood</p>
          <h1>Find your next <span>favorite bite.</span></h1>
          <p className="hero-description">
            Explore restaurants around you and discover something delicious today.
          </p>
          <form
            className="search-container"
            role="search"
            onSubmit={(event) => event.preventDefault()}
          >
            <div className="search-bar">
              <i className="ri-search-line" aria-hidden="true"></i>
              <input
                type="search"
                className="search-input"
                placeholder="Search restaurants or cuisines"
                aria-label="Search restaurants or cuisines"
                value={searchText}
                onChange={(event) => setSearchText(event.target.value)}
              />
              <button className="search-btn" type="submit">Search</button>
            </div>
          </form>
        </div>
        <div className="hero-art" aria-hidden="true">
          <i className="ri-restaurant-2-fill"></i>
        </div>
      </section>

      <section className="content-section" aria-labelledby="cuisine-heading">
        <div className="section-heading">
          <div>
            <h2 id="cuisine-heading">Explore by cuisine</h2>
            <p>Pick a flavor to find your next meal</p>
          </div>
        </div>
        <div className="category-list">
          <button
            className={"category-chip" + (selectedCuisine === "" ? " active" : "")}
            onClick={() => setSelectedCuisine("")}
            aria-pressed={selectedCuisine === ""}
          >
            All cuisines
          </button>
          {cuisines.map((cuisine) => (
            <button
              className={"category-chip" + (selectedCuisine === cuisine ? " active" : "")}
              key={cuisine}
              onClick={() => setSelectedCuisine(selectedCuisine === cuisine ? "" : cuisine)}
              aria-pressed={selectedCuisine === cuisine}
            >
              {cuisine}
            </button>
          ))}
        </div>
      </section>

      {topRatedRestaurants.length > 0 && (
        <section className="content-section" aria-labelledby="top-rated-heading">
          <div className="section-heading">
            <div>
              <h2 id="top-rated-heading">Top-rated restaurants</h2>
              <p>Local favorites with a 4.5+ rating</p>
            </div>
          </div>
          <div className="res-container">
            {topRatedRestaurants.slice(0, 4).map((restaurant) => (
              <Link key={restaurant.info.id} to={"/restaurant/" + restaurant.info.id}>
                <RestaurantCard resData={restaurant.info} />
              </Link>
            ))}
          </div>
        </section>
      )}

      <section className="content-section" aria-labelledby="popular-heading">
        <div className="section-heading">
          <div>
            <h2 id="popular-heading">Popular near you</h2>
            <p>{filteredRestaurants.length} restaurants to explore</p>
          </div>
          <button
            className={"filter-btn" + (topRatedOnly ? " active" : "")}
            aria-pressed={topRatedOnly}
            onClick={() => setTopRatedOnly((active) => !active)}
          >
            <i className="ri-equalizer-2-line" aria-hidden="true"></i>
            {topRatedOnly ? "Top rated" : "Top rated only"}
          </button>
        </div>
        {filteredRestaurants.length > 0 ? (
          <div className="res-container">
            {filteredRestaurants.map((restaurant) => (
              <Link key={restaurant.info.id} to={"/restaurant/" + restaurant.info.id}>
                <RestaurantCard resData={restaurant.info} />
              </Link>
            ))}
          </div>
        ) : (
          <div className="empty-state">
            <i className="ri-search-line" aria-hidden="true"></i>
            <h3>No restaurants found</h3>
            <p>Try another search or clear your filters.</p>
          </div>
        )}
      </section>
    </main>
  );
};

export default Body;