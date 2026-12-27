# Tomato Live – Order Dispatch and Live Tracking Backend

## Project Overview
Tomato Live is a FastAPI-based backend for food order management, payment verification, automatic rider dispatch, and live order tracking.

## Technologies Used
- Python
- FastAPI
- SQLAlchemy
- SQLite
- JWT Authentication
- Server-Sent Events (SSE)

## Features and Status

| Feature | Status |
|---|---|
| User registration and login | Implemented |
| JWT role-based authentication | Implemented |
| Order creation with idempotency | Implemented |
| Order status management | Implemented |
| Payment webhook HMAC verification | Implemented |
| Rider location updates | Implemented |
| Automatic rider dispatch and timed offers | Implemented |
| Rider offer acceptance | Implemented |
| Live tracking using SSE | Implemented |
| Customer support API | Basic rule-based implementation |
| Large-scale load and race testing | Not completed |

## Run Locally

1. Clone the repository:
   `git clone https://github.com/ayachithamsahithi-prog/Tomato-Live.git`

2. Open the project directory:
   `cd Tomato-Live`

3. Install dependencies:
   `pip install -r requirements.txt`

4. Configure the environment variables using `.env.example`.

5. Start the server:
   `uvicorn main:app --reload`

6. Open Swagger:
   `http://127.0.0.1:8000/docs`

## Environment Variables

Create a `.env` file using `.env.example`.

Required configuration:
- `SECRET_KEY`
- `WEBHOOK_SECRET`
- `ENABLE_EVAL_ACTORS`

Do not commit real secrets or tokens to the repository.

## Test Logins

Use the registration endpoint (`/api/register`) to create users with supported roles, then log in using `/api/login`.

For evaluation actors, enable `ENABLE_EVAL_ACTORS=true` and use `POST /api/eval/actors` to generate test customers, restaurants, riders, and access tokens.

Do not use production credentials. Keep generated tokens private.

## API Documentation

FastAPI Swagger documentation is available at `/docs`.

Important API workflows include:
- `POST /api/orders`
- `POST /api/payments/webhook`
- `POST /api/orders/{id}/status`
- `POST /api/riders/{id}/location`
- `POST /api/riders/{id}/offers/{offer_id}/accept`
- `GET /api/orders/{id}`
- `GET /api/orders/{id}/track`

## Database

The project currently uses SQLite with SQLAlchemy ORM.

## AI Usage Log

AI assistance was used for learning, debugging, understanding API behavior, and reviewing implementation ideas. The project code was tested and reviewed by the developer, who is responsible for understanding the submitted implementation.
