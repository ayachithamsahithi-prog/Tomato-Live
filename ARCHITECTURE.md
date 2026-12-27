# Tomato Live – System Architecture

## 1. Overview

Tomato Live is a food delivery backend built using Python, FastAPI, SQLAlchemy, and SQLite. It manages customer orders, payment verification, restaurant order updates, rider dispatch, and live order tracking.

## 2. Technology Stack

- Backend: Python, FastAPI
- Database: SQLite
- ORM: SQLAlchemy
- Authentication: JWT-based authentication
- Payment Verification: HMAC-SHA256 webhook signature
- Live Tracking: Server-Sent Events (SSE)
- Deployment: Render
- API Testing: Swagger UI

## 3. System Architecture

```mermaid
flowchart TD
    C[Customer] --> API[FastAPI Backend]
    R[Restaurant] --> API
    D[Rider] --> API
    API --> AUTH[JWT Authentication]
    API --> DB[(SQLite Database)]
    API --> PAY[Payment Webhook]
    API --> WORKER[Background Dispatch Worker]
    WORKER --> DB
    WORKER --> OFFER[Rider Offers]
    D --> LOC[Rider Location Updates]
    LOC --> DB
    DB --> SSE[SSE Tracking Endpoint]
    SSE --> C
```

## 4. Main Workflow

1. Customer creates an order using an Idempotency-Key.
2. Payment webhook verifies the HMAC-SHA256 signature and updates payment status.
3. Restaurant accepts the paid order and marks it READY.
4. Background dispatch worker searches for eligible riders based on availability, location, and capacity.
5. A rider receives an offer that expires after 30 seconds.
6. The rider accepts the offer, and the system creates an assignment.
7. Rider location updates generate tracking events that customers can receive through SSE.

## 5. Data Model

Main database models:

- User: Stores user credentials and roles.
- Order: Stores order details, status, payment status, and idempotency key.
- RiderLocation: Stores rider coordinates, availability, and capacity.
- RiderOffer: Stores rider offers and expiry information.
- RiderAssignment: Stores the assigned rider for an order.
- PaymentEvent: Stores payment webhook events.
- TrackingEvent: Stores rider location and order tracking updates.
- DispatchJob: Tracks background dispatch processing.

## 6. Important Design Decisions

### Idempotency
Order creation uses an idempotency key to prevent duplicate orders for repeated requests.

### Payment Security
Payment webhooks use HMAC-SHA256 signature verification, timestamp validation, and duplicate event checks.

### Rider Dispatch
The background worker selects eligible riders within a configured radius, checks capacity, and manages offer expiry.

### Assignment Safety
The database uses a unique constraint on the assignment order ID to prevent multiple assignments for the same order.

### Live Tracking
Server-Sent Events provide tracking updates to customers.

## 7. Trade-offs and Limitations

- SQLite is used for this prototype; PostgreSQL would be more suitable for production concurrency and scale.
- Dispatch currently uses a polling background worker instead of a distributed message queue.
- Rider ETA is approximate and uses a simplified distance-based calculation.
- SSE provides basic event streaming; advanced reconnection and heartbeat handling can be added.
- The support endpoint currently uses rule-based responses rather than a full LLM integration.
- Distributed locking, production-grade load testing, and large-scale deployment require further improvements.

## 8. Future Improvements

- Migrate to PostgreSQL and PostGIS.
- Introduce Redis or a message queue for dispatch jobs.
- Add atomic transaction and locking strategies for distributed assignment.
- Improve ETA using actual route information.
- Add comprehensive concurrency and load testing.
