import { CDN_URL } from "../utils/constants";

const RestaurantCard = ({ resData }) => {
  const {
    cloudinaryImageId,
    name,
    avgRating,
    cuisines = [],
    costForTwo,
    sla,
  } = resData;
  const cuisineList = Array.isArray(cuisines) ? cuisines : [];

  return (
    <article className="res-card">
      <div className="card-image-wrap">
        {cloudinaryImageId && (
          <img
            className="res-logo"
            alt={`${name} restaurant`}
            loading="lazy"
            src={CDN_URL + cloudinaryImageId}
          />
        )}
      </div>
      <div className="res-content">
        <h3 title={name}>{name}</h3>
        <div className="restaurant-meta">
          {avgRating && (
            <span className="rating">
              <i className="ri-star-fill" aria-hidden="true"></i>
              {avgRating}
            </span>
          )}
          {sla?.deliveryTime && (
            <span>
              <i className="ri-time-line" aria-hidden="true"></i> {sla.deliveryTime} min
            </span>
          )}
        </div>
        {costForTwo && <p className="restaurant-cost">{costForTwo}</p>}
        <p className="cuisine">{cuisineList.join(", ")}</p>
      </div>
    </article>
  );
};

export default RestaurantCard;