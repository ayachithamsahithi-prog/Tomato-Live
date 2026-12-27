# Tomato Live – Order Dispatch and Live Tracking Backend

## Project Overview
Tomato Live is a FastAPI-based backend for food order management, rider assignment, payment verification, and live order tracking.

## Technologies Used
- Python
- FastAPI
- SQLAlchemy
- SQLite
- JWT Authentication
- Server-Sent Events (SSE)

## Features
- User registration and login
- Role-based authentication
- Order creation and status management
- Payment webhook signature verification
- Rider location updates
- Automatic rider dispatch and offer acceptance
- Live order tracking
- Customer support API

## Run Locally

Install dependencies:

```bash
pip install -r requirements.txt
```

Start the server:

```bash
uvicorn main:app --reload
```

Open API documentation:

```text
http://127.0.0.1:8000/docs
```

## Database
The project currently uses SQLite with SQLAlchemy.

## API Documentation
FastAPI Swagger documentation is available at `/docs`.