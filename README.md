# 🍔 Food App React

A responsive Food Ordering App built using React, JavaScript, HTML, and CSS.

## Features

- Responsive design
- Simple and clean UI
- React components
- Easy to use

## Technologies Used

- React
- JavaScript
- HTML
- CSS

## How to Run

1. Clone the repository.
2. Install dependencies:
   ```bash
   npm install
   ```
3. Start the project:
   ```bash
   npm start
   ```

## Run the FastAPI backend

The restaurant menu and authentication APIs are served by FastAPI. Start it in a second terminal:

```powershell
cd backend
.\venv\Scripts\Activate.ps1
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8001
```

The backend uses PostgreSQL for authentication, restaurants, and signed-in carts. Set `DATABASE_URL` in `backend/.env` to the PostgreSQL connection URL from Render (use the internal URL for a Render-hosted backend and an external URL for local development). The application creates its tables at startup. Also set these authentication settings:

```env
DATABASE_URL=postgresql+asyncpg://<database-user>:<url-encoded-password>@<host>:5432/<database>
JWT_SECRET=<generated-secret>
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=60
AUTH_COOKIE_SECURE=false
```

Generate the secret with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Set `AUTH_COOKIE_SECURE=true` when serving the frontend and API over HTTPS. The access token is stored in an HttpOnly cookie; it is not stored in browser localStorage.

If the virtual environment has not been set up yet, create it and install the backend requirements first:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

The React app uses the FastAPI restaurant-list and menu endpoints. Guest cart contents persist in the browser; when a guest signs in, their cart is merged into that user's PostgreSQL cart. Signed-in carts are loaded from and saved to FastAPI. For deployment, configure `DATABASE_URL`, `JWT_SECRET`, `JWT_ACCESS_TOKEN_EXPIRE_MINUTES`, and `AUTH_COOKIE_SECURE=true` in the Render backend environment, then deploy the backend and frontend as usual. Keep database credentials out of frontend environment variables.
Open the frontend consistently using either `localhost` or `127.0.0.1`; the API uses the same hostname during local development. Cross-site production authentication uses the `SameSite=None` HttpOnly cookie with `Secure` enabled.

### Authenticated cart API

The backend also exposes cart endpoints for the signed-in user. They use the existing `smartbite_access_token` HttpOnly cookie; the client must send credentials. No `user_id` is accepted from the request:

- `GET /cart` returns `{ "items": [] }` when the user has no cart.
- `PUT /cart` replaces the complete cart using `{ "items": [...] }`.
- `DELETE /cart` clears the user's items.
- `DELETE /cart/items/{restaurant_id}/{item_id}` removes an item scoped to both IDs.

Example `PUT /cart` body:

```json
{
  "items": [
    {
      "id": "item_1",
      "restaurantId": "restaurant_1",
      "restaurantName": "Restaurant",
      "name": "Paneer Pizza",
      "price": 250,
      "imageId": "image_id",
      "quantity": 2
    }
  ]
}
```

For a quick API check, log in through the app to establish its cookie, then call `GET`, `PUT`, or `DELETE` from a client that retains and sends cookies. Cart endpoints return `401` without a valid login.

## Author

**Ritika Singh**
