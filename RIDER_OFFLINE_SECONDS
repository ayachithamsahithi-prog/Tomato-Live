import os
import uuid
import json
import math
import hmac
import hashlib
import time
import threading
import secrets
import re

from datetime import datetime, timedelta
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Depends, Header, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError, OperationalError

from database import engine, Base, SessionLocal
from models import (
    Order, User, RiderLocation, RiderAssignment,
    RiderOffer, PaymentEvent, TrackingEvent, DispatchJob
)
from auth import (
    verify_access_token, hash_password,
    verify_password, create_access_token
)


# =========================================================
# CONFIGURATION
# =========================================================

WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET")
ENABLE_EVAL_ACTORS = os.getenv("ENABLE_EVAL_ACTORS", "false").lower() == "true"

RIDER_OFFLINE_SECONDS = 300
OFFER_TIMEOUT_SECONDS = 30
DEFAULT_RIDER_CAPACITY = 2
DISPATCH_RADIUS_KM = 5

RESTAURANT_LAT = 17.3850
RESTAURANT_LNG = 78.4867

ACTIVE_ASSIGNMENT_STATUSES = ["ASSIGNED", "ACCEPTED", "PICKED_UP"]

worker_stop = threading.Event()
worker_thread = None

Base.metadata.create_all(bind=engine)


# =========================================================
# DATABASE
# =========================================================

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# =========================================================
# AUTHENTICATION
# =========================================================

security = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
):
    if credentials is None:
        raise HTTPException(status_code=401, detail="Authentication token required")

    payload = verify_access_token(credentials.credentials)

    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    username = payload.get("sub")
    role = payload.get("role")

    if not username or not role:
        raise HTTPException(status_code=401, detail="Invalid token payload")

    return {"username": username, "role": role}


def require_role(*allowed_roles):
    def checker(user=Depends(get_current_user)):
        if user["role"] not in allowed_roles:
            raise HTTPException(status_code=403, detail="Permission denied")
        return user
    return checker


def get_user_by_username(db: Session, username: str):
    return db.query(User).filter(User.username == username).first()


# =========================================================
# DISTANCE AND ETA
# =========================================================

def calculate_distance(lat1, lon1, lat2, lon2):
    radius = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(dlon / 2) ** 2
    )

    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return radius * c


def calculate_eta(distance_km):
    return max(1, math.ceil((distance_km / 25) * 60))


# =========================================================
# TRACKING EVENT
# =========================================================

def save_tracking_event(
    db, order_id, status,
    rider_username=None, latitude=None,
    longitude=None, eta_minutes=None
):
    db.add(TrackingEvent(
        order_id=order_id,
        rider_username=rider_username,
        latitude=latitude,
        longitude=longitude,
        status=status,
        eta_minutes=eta_minutes,
        created_at=datetime.utcnow()
    ))


# =========================================================
# BACKGROUND DISPATCH WORKER
# =========================================================

def dispatch_worker():
    while not worker_stop.is_set():
        db = SessionLocal()

        try:
            now = datetime.utcnow()

            # 1. Recover READY orders which do not have a dispatch job.
            ready_orders = db.query(Order).filter(
                Order.status == "READY"
            ).all()

            for order in ready_orders:
                existing_job = db.query(DispatchJob).filter(
                    DispatchJob.order_id == order.id
                ).first()

                if not existing_job:
                    db.add(DispatchJob(
                        order_id=order.id,
                        status="PENDING",
                        attempts=0,
                        created_at=now,
                        updated_at=now
                    ))

            db.commit()

            # 2. Expire offers whose timeout has passed.
            expired_offers = db.query(RiderOffer).filter(
                RiderOffer.status == "PENDING",
                RiderOffer.expires_at <= now
            ).all()

            for offer in expired_offers:
                offer.status = "EXPIRED"

                job = db.query(DispatchJob).filter(
                    DispatchJob.order_id == offer.order_id
                ).first()

                if job:
                    job.status = "PENDING"
                    job.updated_at = now

            db.commit()

            # 3. Include OFFERED jobs too, so stale jobs can recover.
            jobs = db.query(DispatchJob).filter(
                DispatchJob.status.in_(
                    ["PENDING", "WAITING", "OFFERED"]
                )
            ).order_by(
                DispatchJob.created_at.asc()
            ).limit(20).all()

            for job in jobs:
                order = db.query(Order).filter(
                    Order.id == job.order_id
                ).first()

                if not order:
                    job.status = "CANCELLED"
                    db.commit()
                    continue

                if order.status != "READY":
                    job.status = "CANCELLED"
                    db.commit()
                    continue

                # Do not dispatch an already assigned order.
                assignment = db.query(RiderAssignment).filter(
                    RiderAssignment.order_id == order.id
                ).first()

                if assignment:
                    job.status = "COMPLETED"
                    db.commit()
                    continue

                # Do not create another offer while one is active.
                active_offer = db.query(RiderOffer).filter(
                    RiderOffer.order_id == order.id,
                    RiderOffer.status == "PENDING",
                    RiderOffer.expires_at > now
                ).first()

                if active_offer:
                    job.status = "OFFERED"
                    db.commit()
                    continue

                previous_offers = db.query(RiderOffer).filter(
                    RiderOffer.order_id == order.id
                ).all()

                previously_offered = {
                    offer.rider_username for offer in previous_offers
                }

                # Find recently active riders.
                cutoff = now - timedelta(seconds=RIDER_OFFLINE_SECONDS)

                riders = db.query(RiderLocation).filter(
                    RiderLocation.updated_at >= cutoff,
                    RiderLocation.is_available.in_(["AVAILABLE", "BUSY"])
                ).all()

                candidates = []

                for rider in riders:
                    capacity = rider.capacity or DEFAULT_RIDER_CAPACITY

                    active_count = db.query(RiderAssignment).filter(
                        RiderAssignment.rider_username == rider.rider_username,
                        RiderAssignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES)
                    ).count()

                    pending_count = db.query(RiderOffer).filter(
                        RiderOffer.rider_username == rider.rider_username,
                        RiderOffer.status == "PENDING",
                        RiderOffer.expires_at > now
                    ).count()

                    if active_count + pending_count >= capacity:
                        continue

                    distance = calculate_distance(
                        RESTAURANT_LAT,
                        RESTAURANT_LNG,
                        rider.latitude,
                        rider.longitude
                    )

                    if distance > DISPATCH_RADIUS_KM:
                        continue

                    candidates.append({
                        "rider": rider,
                        "distance": distance
                    })

                # Prefer riders who have not received this order's offer.
                fresh_candidates = [
                    candidate for candidate in candidates
                    if candidate["rider"].rider_username
                    not in previously_offered
                ]

                selected_candidates = fresh_candidates

                # Retry previously offered riders if no fresh rider exists.
                if not selected_candidates and candidates:
                    latest_expired = max(
                        (offer.expires_at for offer in previous_offers),
                        default=None
                    )

                    if (
                        latest_expired is not None
                        and now >= latest_expired + timedelta(seconds=5)
                    ):
                        selected_candidates = candidates

                if not selected_candidates:
                    job.status = "WAITING"
                    job.updated_at = now
                    db.commit()
                    continue

                selected_candidates.sort(
                    key=lambda candidate: candidate["distance"]
                )

                selected = selected_candidates[0]
                rider = selected["rider"]

                offer = RiderOffer(
                    id=str(uuid.uuid4()),
                    order_id=order.id,
                    rider_username=rider.rider_username,
                    status="PENDING",
                    created_at=now,
                    expires_at=now + timedelta(
                        seconds=OFFER_TIMEOUT_SECONDS
                    )
                )

                db.add(offer)

                job.status = "OFFERED"
                job.attempts = (job.attempts or 0) + 1
                job.updated_at = now

                db.commit()

        except OperationalError:
            db.rollback()

        except Exception as error:
            db.rollback()
            print("DISPATCH WORKER ERROR:", str(error))

        finally:
            db.close()

        worker_stop.wait(1)


# =========================================================
# APPLICATION LIFESPAN
# =========================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    global worker_thread

    worker_stop.clear()

    worker_thread = threading.Thread(
        target=dispatch_worker,
        daemon=True
    )
    worker_thread.start()

    yield

    worker_stop.set()

    if worker_thread:
        worker_thread.join(timeout=3)


app = FastAPI(
    title="Tomato Live API",
    version="3.1.0",
    lifespan=lifespan
)


# =========================================================
# ERROR HANDLER
# =========================================================

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Invalid request data",
                "details": exc.errors()
            }
        }
    )


# =========================================================
# REQUEST MODELS
# =========================================================

class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=6)
    role: str


class UserLogin(BaseModel):
    username: str
    password: str


class OrderCreate(BaseModel):
    item: str = Field(min_length=1)
    quantity: int = Field(gt=0)
    total: float = Field(gt=0)


class OrderStatusUpdate(BaseModel):
    status: str


class RiderLocationUpdate(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class SupportQuestion(BaseModel):
    question: str = Field(min_length=3)


class PaymentWebhookData(BaseModel):
    order_id: str
    amount: float = Field(gt=0)


class PaymentWebhookPayload(BaseModel):
    id: str
    type: str
    data: PaymentWebhookData


class EvalActorsRequest(BaseModel):
    riders: int = Field(ge=0, le=200)
    restaurants: int = Field(ge=0, le=100)
    customers: int = Field(ge=0, le=500)
    near: dict
    rider_capacity: int = Field(default=2, ge=1, le=20)


# =========================================================
# BASIC ROUTES
# =========================================================

@app.get("/")
def home():
    return {
        "message": "Welcome to Tomato Live API",
        "docs": "/docs"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "Tomato Live API"
    }


# =========================================================
# REGISTER
# =========================================================

@app.post("/api/register")
def register(data: UserCreate, db: Session = Depends(get_db)):
    if data.role not in ["customer", "restaurant", "rider"]:
        raise HTTPException(status_code=400, detail="Invalid role")

    existing = get_user_by_username(db, data.username)

    if existing:
        raise HTTPException(status_code=409, detail="Username already exists")

    user = User(
        username=data.username,
        password=hash_password(data.password),
        role=data.role
    )

    db.add(user)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Username already exists")

    return {
        "message": "User registered successfully",
        "username": user.username,
        "role": user.role
    }


# =========================================================
# LOGIN
# =========================================================

@app.post("/api/login")
def login(data: UserLogin, db: Session = Depends(get_db)):
    user = get_user_by_username(db, data.username)

    if not user or not verify_password(data.password, user.password):
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password"
        )

    token = create_access_token({
        "sub": user.username,
        "role": user.role
    })

    return {
        "access_token": token,
        "token_type": "bearer",
        "username": user.username,
        "role": user.role
    }


# =========================================================
# CURRENT USER
# =========================================================

@app.get("/api/me")
def get_me(user=Depends(get_current_user)):
    return user


# =========================================================
# CREATE ORDER
# =========================================================

@app.post("/api/orders")
def create_order(
    data: OrderCreate,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    user=Depends(require_role("customer")),
    db: Session = Depends(get_db)
):
    if not idempotency_key.strip():
        raise HTTPException(
            status_code=400,
            detail="Idempotency-Key cannot be empty"
        )

    existing = db.query(Order).filter(
        Order.idempotency_key == idempotency_key
    ).first()

    if existing:
        if existing.customer_name != user["username"]:
            raise HTTPException(
                status_code=409,
                detail="Idempotency key already used"
            )

        return {
            "id": existing.id,
            "order_id": existing.id,
            "status": existing.status,
            "total": existing.total,
            "payment_status": existing.payment_status
        }

    order_id = str(uuid.uuid4())

    order = Order(
        id=order_id,
        customer_name=user["username"],
        item=data.item,
        quantity=data.quantity,
        total=data.total,
        status="PLACED",
        payment_status="PENDING",
        idempotency_key=idempotency_key,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )

    db.add(order)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()

        existing = db.query(Order).filter(
            Order.idempotency_key == idempotency_key
        ).first()

        if existing and existing.customer_name == user["username"]:
            return {
                "id": existing.id,
                "order_id": existing.id,
                "status": existing.status,
                "total": existing.total,
                "payment_status": existing.payment_status
            }

        raise HTTPException(status_code=409, detail="Duplicate idempotency key")

    save_tracking_event(db, order_id, "PLACED")
    db.commit()

    return {
        "id": order_id,
        "order_id": order_id,
        "status": "PLACED",
        "total": data.total,
        "payment_status": "PENDING"
    }


# =========================================================
# GET ORDER
# =========================================================

@app.get("/api/orders/{order_id}")
def get_order(
    order_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    order = db.query(Order).filter(Order.id == order_id).first()

    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if (
        user["role"] == "customer"
        and order.customer_name != user["username"]
    ):
        raise HTTPException(status_code=403, detail="You cannot access this order")

    return {
        "id": order.id,
        "customer": order.customer_name,
        "item": order.item,
        "quantity": order.quantity,
        "total": order.total,
        "status": order.status,
        "payment_status": order.payment_status,
        "created_at": order.created_at,
        "updated_at": order.updated_at
    }


# =========================================================
# UPDATE ORDER STATUS
# =========================================================

@app.post("/api/orders/{order_id}/status")
def update_order_status(
    order_id: str,
    data: OrderStatusUpdate,
    user=Depends(require_role("restaurant", "admin")),
    db: Session = Depends(get_db)
):
    new_status = data.status.upper()

    allowed_transitions = {
        "PLACED": ["ACCEPTED", "CANCELLED"],
        "ACCEPTED": ["READY", "CANCELLED"],
        "READY": ["PICKED_UP", "CANCELLED"],
        "PICKED_UP": ["DELIVERED"],
        "DELIVERED": [],
        "CANCELLED": []
    }

    if new_status not in [
        "ACCEPTED", "READY", "PICKED_UP",
        "DELIVERED", "CANCELLED"
    ]:
        raise HTTPException(status_code=400, detail="Invalid order status")

    order = db.query(Order).filter(Order.id == order_id).first()

    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if new_status not in allowed_transitions.get(order.status, []):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot change status from {order.status} to {new_status}"
        )

    if new_status == "ACCEPTED" and order.payment_status != "PAID":
        raise HTTPException(
            status_code=400,
            detail="Payment must be completed before accepting order"
        )

    assignment = db.query(RiderAssignment).filter(
        RiderAssignment.order_id == order_id
    ).first()

    if new_status == "PICKED_UP":
        if not assignment or assignment.status != "ACCEPTED":
            raise HTTPException(
                status_code=400,
                detail="Order has not been accepted by a rider"
            )
        assignment.status = "PICKED_UP"

    if new_status == "DELIVERED":
        if not assignment or assignment.status != "PICKED_UP":
            raise HTTPException(
                status_code=400,
                detail="Order must be picked up before delivery"
            )

        assignment.status = "COMPLETED"
        assignment.completed_at = datetime.utcnow()

        rider_location = db.query(RiderLocation).filter(
            RiderLocation.rider_username == assignment.rider_username
        ).first()

        if rider_location:
            active_count = db.query(RiderAssignment).filter(
                RiderAssignment.rider_username == assignment.rider_username,
                RiderAssignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES)
            ).count()

            rider_location.is_available = (
                "AVAILABLE"
                if active_count < (rider_location.capacity or DEFAULT_RIDER_CAPACITY)
                else "BUSY"
            )

    if new_status == "READY":
        job = db.query(DispatchJob).filter(
            DispatchJob.order_id == order_id
        ).first()

        if not job:
            db.add(DispatchJob(
                order_id=order_id,
                status="PENDING",
                attempts=0,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ))
        else:
            job.status = "PENDING"
            job.updated_at = datetime.utcnow()

    if new_status == "CANCELLED":
        offers = db.query(RiderOffer).filter(
            RiderOffer.order_id == order_id,
            RiderOffer.status == "PENDING"
        ).all()

        for offer in offers:
            offer.status = "CANCELLED"

        job = db.query(DispatchJob).filter(
            DispatchJob.order_id == order_id
        ).first()

        if job:
            job.status = "CANCELLED"
            job.updated_at = datetime.utcnow()

        if assignment:
            assignment.status = "CANCELLED"

            rider_location = db.query(RiderLocation).filter(
                RiderLocation.rider_username == assignment.rider_username
            ).first()

            if rider_location:
                rider_location.is_available = "AVAILABLE"

    order.status = new_status
    order.updated_at = datetime.utcnow()

    if new_status == "CANCELLED":
        order.cancelled_at = datetime.utcnow()

    save_tracking_event(
        db,
        order_id,
        new_status,
        rider_username=assignment.rider_username if assignment else None
    )

    db.commit()

    return {
        "message": "Order status updated successfully",
        "order_id": order_id,
        "status": new_status
    }


# =========================================================
# PAYMENT WEBHOOK
# =========================================================

@app.post("/api/payments/webhook")
async def payment_webhook(
    request: Request,
    payload: PaymentWebhookPayload,
    x_signature: str = Header(..., alias="X-Signature"),
    db: Session = Depends(get_db)
):
    # Get the exact original request body.
    raw_body = await request.body()

    # Parse the signature header.
    try:
        parts = {}

        for item in x_signature.split(","):
            key, value = item.strip().split("=", 1)
            parts[key.strip()] = value.strip()

        timestamp = parts.get("t")
        received_signature = parts.get("v1")

        if not timestamp or not received_signature:
            raise ValueError("Missing signature values")

    except (ValueError, AttributeError):
        raise HTTPException(
            status_code=400,
            detail="Invalid webhook signature format"
        )

    # Validate timestamp.
    try:
        timestamp_int = int(timestamp)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid webhook timestamp"
        )

    if abs(time.time() - timestamp_int) > 300:
        raise HTTPException(
            status_code=400,
            detail="Webhook timestamp expired"
        )

    # Generate expected HMAC signature using the exact raw body.
    signed_payload = timestamp.encode("utf-8") + b"." + raw_body

    expected_signature = hmac.new(
        WEBHOOK_SECRET.encode("utf-8"),
        signed_payload,
        hashlib.sha256
    ).hexdigest()

    # Verify signature.
    if not hmac.compare_digest(
        expected_signature,
        received_signature
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid webhook signature"
        )

    # Use the already validated Pydantic request body.
    event_id = payload.id
    event_type = payload.type
    order_id = payload.data.order_id
    amount = payload.data.amount

    if event_type != "payment.succeeded":
        raise HTTPException(
            status_code=400,
            detail="Invalid payment event"
        )

    # Check duplicate event.
    existing_event = db.query(PaymentEvent).filter(
        PaymentEvent.id == event_id
    ).first()

    if existing_event:
        return {
            "message": "Payment event already processed",
            "order_id": existing_event.order_id,
            "payment_status": "PAID"
        }

    # Find order.
    order = db.query(Order).filter(
        Order.id == order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    # Verify payment amount.
    if not math.isclose(
        float(amount),
        float(order.total),
        rel_tol=0,
        abs_tol=0.01
    ):
        raise HTTPException(
            status_code=400,
            detail="Payment amount does not match order total"
        )

    # Prevent duplicate payment using another event.
    if order.payment_status == "PAID":
        raise HTTPException(
            status_code=409,
            detail="Order is already paid with another event"
        )

    # Save payment event.
    db.add(PaymentEvent(
        id=event_id,
        order_id=order_id,
        event_type=event_type,
        amount=amount,
        processed=True,
        created_at=datetime.utcnow()
    ))

    # Update order payment status.
    order.payment_status = "PAID"
    order.updated_at = datetime.utcnow()

    try:
        db.commit()

    except IntegrityError:
        db.rollback()

        existing_event = db.query(PaymentEvent).filter(
            PaymentEvent.id == event_id
        ).first()

        if existing_event:
            return {
                "message": "Payment event already processed",
                "order_id": existing_event.order_id,
                "payment_status": "PAID"
            }

        raise HTTPException(
            status_code=409,
            detail="Payment event could not be processed"
        )

    return {
        "message": "Payment verified successfully",
        "order_id": order_id,
        "payment_status": "PAID"
    }


# =========================================================
# UPDATE RIDER LOCATION HELPER
# =========================================================

def update_location_for_rider(db, rider_username, latitude, longitude):
    now = datetime.utcnow()

    location = db.query(RiderLocation).filter(
        RiderLocation.rider_username == rider_username
    ).first()

    if not location:
        location = RiderLocation(
            rider_username=rider_username,
            latitude=latitude,
            longitude=longitude,
            updated_at=now,
            is_available="AVAILABLE",
            capacity=DEFAULT_RIDER_CAPACITY
        )
        db.add(location)
    else:
        location.latitude = latitude
        location.longitude = longitude
        location.updated_at = now

    active_count = db.query(RiderAssignment).filter(
        RiderAssignment.rider_username == rider_username,
        RiderAssignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES)
    ).count()

    capacity = location.capacity or DEFAULT_RIDER_CAPACITY

    location.is_available = (
        "BUSY" if active_count >= capacity else "AVAILABLE"
    )

    active_assignments = db.query(RiderAssignment).filter(
        RiderAssignment.rider_username == rider_username,
        RiderAssignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES)
    ).all()

    for assignment in active_assignments:
        order = db.query(Order).filter(
            Order.id == assignment.order_id
        ).first()

        if order:
            distance = calculate_distance(
                latitude, longitude,
                RESTAURANT_LAT, RESTAURANT_LNG
            )

            save_tracking_event(
                db,
                order.id,
                order.status,
                rider_username,
                latitude,
                longitude,
                calculate_eta(distance)
            )

    db.commit()
    return location


# =========================================================
# RIDER LOCATION - SELF
# =========================================================

@app.post("/api/riders/location")
def update_my_location(
    data: RiderLocationUpdate,
    user=Depends(require_role("rider")),
    db: Session = Depends(get_db)
):
    update_location_for_rider(
        db,
        user["username"],
        data.latitude,
        data.longitude
    )

    return {
        "message": "Rider location updated",
        "rider_id": user["username"],
        "latitude": data.latitude,
        "longitude": data.longitude
    }


# =========================================================
# RIDER LOCATION - BY ID
# =========================================================

@app.post("/api/riders/{rider_id}/location")
def update_rider_location(
    rider_id: str,
    data: RiderLocationUpdate,
    user=Depends(require_role("rider", "admin")),
    db: Session = Depends(get_db)
):
    if user["role"] == "rider" and user["username"] != rider_id:
        raise HTTPException(
            status_code=403,
            detail="You can update only your own location"
        )

    rider = get_user_by_username(db, rider_id)

    if not rider or rider.role != "rider":
        raise HTTPException(status_code=404, detail="Rider not found")

    update_location_for_rider(
        db, rider_id, data.latitude, data.longitude
    )

    return {
        "message": "Rider location updated",
        "rider_id": rider_id,
        "latitude": data.latitude,
        "longitude": data.longitude
    }


# =========================================================
# GET RIDER LOCATIONS
# =========================================================

@app.get("/api/riders/location")
def get_rider_locations(
    user=Depends(require_role("admin", "restaurant", "rider")),
    db: Session = Depends(get_db)
):
    query = db.query(RiderLocation)

    # Riders can see only their own location.
    if user["role"] == "rider":
        query = query.filter(
            RiderLocation.rider_username == user["username"]
        )

    locations = query.all()
    result = []
    now = datetime.utcnow()

    for location in locations:
        is_offline = (
            now - location.updated_at
        ).total_seconds() > RIDER_OFFLINE_SECONDS

        result.append({
            "rider_id": location.rider_username,
            "latitude": location.latitude,
            "longitude": location.longitude,
            "updated_at": location.updated_at,
            "status": "OFFLINE" if is_offline else location.is_available,
            "capacity": location.capacity
        })

    return {"riders": result}


# =========================================================
# GET RIDER OFFERS
# =========================================================

@app.get("/api/riders/{rider_id}/offers")
def get_rider_offers(
    rider_id: str,
    user=Depends(require_role("rider", "admin")),
    db: Session = Depends(get_db)
):
    if user["role"] == "rider" and user["username"] != rider_id:
        raise HTTPException(
            status_code=403,
            detail="You can view only your own offers"
        )

    now = datetime.utcnow()

    offers = db.query(RiderOffer).filter(
        RiderOffer.rider_username == rider_id,
        RiderOffer.status == "PENDING",
        RiderOffer.expires_at > now
    ).all()

    return {
        "offers": [
            {
                "offer_id": offer.id,
                "order_id": offer.order_id,
                "expires_at": offer.expires_at
            }
            for offer in offers
        ]
    }


# =========================================================
# ACCEPT RIDER OFFER
# =========================================================

@app.post("/api/riders/{rider_id}/offers/{offer_id}/accept")
def accept_offer(
    rider_id: str,
    offer_id: str,
    user=Depends(require_role("rider", "admin")),
    db: Session = Depends(get_db)
):
    if user["role"] == "rider" and user["username"] != rider_id:
        raise HTTPException(
            status_code=403,
            detail="You can accept only your own offers"
        )

    now = datetime.utcnow()

    offer = db.query(RiderOffer).filter(
        RiderOffer.id == offer_id,
        RiderOffer.rider_username == rider_id
    ).first()

    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")

    if offer.status != "PENDING":
        raise HTTPException(
            status_code=409,
            detail="Offer is no longer available"
        )

    if offer.expires_at <= now:
        offer.status = "EXPIRED"
        db.commit()
        raise HTTPException(status_code=410, detail="Offer has expired")

    order = db.query(Order).filter(Order.id == offer.order_id).first()

    if not order or order.status != "READY":
        raise HTTPException(
            status_code=400,
            detail="Order is not ready for pickup"
        )

    existing_assignment = db.query(RiderAssignment).filter(
        RiderAssignment.order_id == order.id
    ).first()

    if existing_assignment:
        raise HTTPException(
            status_code=409,
            detail="Order is already assigned"
        )

    location = db.query(RiderLocation).filter(
        RiderLocation.rider_username == rider_id
    ).first()

    if not location:
        raise HTTPException(
            status_code=400,
            detail="Rider location not available"
        )

    if (now - location.updated_at).total_seconds() > RIDER_OFFLINE_SECONDS:
        raise HTTPException(
            status_code=400,
            detail="Rider location is offline"
        )

    capacity = location.capacity or DEFAULT_RIDER_CAPACITY

    active_count = db.query(RiderAssignment).filter(
        RiderAssignment.rider_username == rider_id,
        RiderAssignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES)
    ).count()

    other_pending_count = db.query(RiderOffer).filter(
        RiderOffer.rider_username == rider_id,
        RiderOffer.status == "PENDING",
        RiderOffer.expires_at > now,
        RiderOffer.id != offer_id
    ).count()

    if active_count + other_pending_count >= capacity:
        raise HTTPException(
            status_code=409,
            detail="Rider capacity exceeded"
        )

    assignment = RiderAssignment(
        order_id=order.id,
        rider_username=rider_id,
        status="ACCEPTED",
        assigned_at=now,
        accepted_at=now
    )

    db.add(assignment)

    offer.status = "ACCEPTED"
    offer.accepted_at = now

    other_offers = db.query(RiderOffer).filter(
        RiderOffer.order_id == order.id,
        RiderOffer.id != offer_id,
        RiderOffer.status == "PENDING"
    ).all()

    for other_offer in other_offers:
        other_offer.status = "CANCELLED"

    location.is_available = (
        "BUSY" if active_count + 1 >= capacity else "AVAILABLE"
    )

    job = db.query(DispatchJob).filter(
        DispatchJob.order_id == order.id
    ).first()

    if job:
        job.status = "COMPLETED"
        job.updated_at = now

    save_tracking_event(
        db,
        order.id,
        "RIDER_ASSIGNED",
        rider_id,
        location.latitude,
        location.longitude
    )

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Order was assigned to another rider"
        )

    return {
        "message": "Offer accepted successfully",
        "order_id": order.id,
        "rider_id": rider_id,
        "assignment_status": "ACCEPTED"
    }


# =========================================================
# GET ORDER ASSIGNMENT
# =========================================================

@app.get("/api/orders/{order_id}/assignment")
def get_order_assignment(
    order_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    order = db.query(Order).filter(Order.id == order_id).first()

    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if (
        user["role"] == "customer"
        and order.customer_name != user["username"]
    ):
        raise HTTPException(status_code=403, detail="Access denied")

    assignment = db.query(RiderAssignment).filter(
        RiderAssignment.order_id == order_id
    ).first()

    if not assignment:
        raise HTTPException(
            status_code=404,
            detail="No rider assignment found"
        )

    return {
        "order_id": assignment.order_id,
        "rider_id": assignment.rider_username,
        "status": assignment.status,
        "assigned_at": assignment.assigned_at,
        "accepted_at": assignment.accepted_at,
        "completed_at": assignment.completed_at
    }


# =========================================================
# LIVE ORDER TRACKING - SSE
# =========================================================

@app.get("/api/orders/{order_id}/track")
def track_order(
    order_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    order = db.query(Order).filter(Order.id == order_id).first()

    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if (
        user["role"] == "customer"
        and order.customer_name != user["username"]
    ):
        raise HTTPException(status_code=403, detail="Access denied")

    db.close()

    def event_stream():
        last_event_id = 0

        for _ in range(120):
            stream_db = SessionLocal()

            try:
                events = stream_db.query(TrackingEvent).filter(
                    TrackingEvent.order_id == order_id,
                    TrackingEvent.id > last_event_id
                ).order_by(TrackingEvent.id.asc()).all()

                for event in events:
                    last_event_id = event.id

                    payload = {
                        "order_id": event.order_id,
                        "status": event.status,
                        "rider_id": event.rider_username,
                        "latitude": event.latitude,
                        "longitude": event.longitude,
                        "eta_minutes": event.eta_minutes,
                        "created_at": event.created_at.isoformat()
                    }

                    yield (
                        "id: " + str(event.id) + "\n"
                        "event: tracking\n"
                        "data: " + json.dumps(payload) + "\n\n"
                    )

                    if event.status in ["DELIVERED", "CANCELLED"]:
                        return
            finally:
                stream_db.close()

            time.sleep(2)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no"
        }
    )


# =========================================================
# AI SUPPORT - DATABASE GROUNDED
# =========================================================

# =========================================================
# AI SUPPORT - DATABASE GROUNDED
# =========================================================

@app.post("/api/support/ask")
def support_ask(
    data: SupportQuestion,
    user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    question = data.question.lower()

    # Extract Order ID from question
    order_id_match = re.search(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
        data.question,
        re.IGNORECASE
    )

    requested_order_id = (
        order_id_match.group(0) if order_id_match else None
    )

    # CUSTOMER ACCESS
    if user["role"] == "customer":

        query = db.query(Order).filter(
            Order.customer_name == user["username"]
        )

        if requested_order_id:
            order = query.filter(
                Order.id == requested_order_id
            ).first()
        else:
            order = query.order_by(
                Order.created_at.desc()
            ).first()

    # RESTAURANT AND ADMIN ACCESS
    elif user["role"] in ["restaurant", "admin"]:

        if requested_order_id:
            order = db.query(Order).filter(
                Order.id == requested_order_id
            ).first()
        else:
            order = db.query(Order).order_by(
                Order.created_at.desc()
            ).first()

    else:
        raise HTTPException(
            status_code=403,
            detail="Support access not available for this role"
        )

    # ORDER NOT FOUND
    if not order:
        return {
            "answer": "No matching order information is available.",
            "order_id": None,
            "order_status": None,
            "payment_status": None
        }

    # PAYMENT STATUS
    if "payment" in question:
        answer = (
            "Your payment status is "
            + order.payment_status
            + "."
        )

    # DELIVERY STATUS
    elif order.status == "DELIVERED":
        answer = "Your order has been delivered."

    elif order.status == "CANCELLED":
        answer = "Your order has been cancelled."

    elif order.status == "PLACED":
        answer = (
            "Your order has been placed and is awaiting "
            "restaurant confirmation."
        )

    elif order.status == "ACCEPTED":
        answer = (
            "The restaurant has accepted your order. "
            "It is being prepared."
        )

    elif order.status == "READY":
        answer = (
            "Your order is ready. A delivery rider is being assigned."
        )

    elif order.status == "PICKED_UP":

        assignment = db.query(RiderAssignment).filter(
            RiderAssignment.order_id == order.id
        ).first()

        if assignment:
            answer = (
                "Your order has been picked up by rider "
                + assignment.rider_username
                + " and is on the way."
            )
        else:
            answer = (
                "Your order has been picked up and is on the way."
            )

    else:
        answer = "Your order status is " + order.status + "."

    return {
        "answer": answer,
        "order_id": order.id,
        "order_status": order.status,
        "payment_status": order.payment_status
    }

# =========================================================
# EVALUATION ACTORS
# =========================================================

@app.post("/api/eval/actors")
def create_eval_actors(
    data: EvalActorsRequest,
    db: Session = Depends(get_db)
):
    if not ENABLE_EVAL_ACTORS:
        raise HTTPException(
            status_code=403,
            detail="Evaluation actor endpoint is disabled"
        )

    try:
        near_lat = float(data.near["lat"])
        near_lng = float(data.near["lng"])
    except (KeyError, ValueError, TypeError):
        raise HTTPException(
            status_code=400,
            detail="near must contain valid lat and lng"
        )

    if not (-90 <= near_lat <= 90 and -180 <= near_lng <= 180):
        raise HTTPException(status_code=400, detail="Invalid coordinates")

    result = {
        "riders": [],
        "restaurants": [],
        "customers": []
    }

    def create_actor(role):
        username = "eval_" + role + "_" + str(uuid.uuid4())[:8]
        password = secrets.token_urlsafe(16)

        actor = User(
            username=username,
            password=hash_password(password),
            role=role
        )

        db.add(actor)
        db.flush()

        token = create_access_token({
            "sub": username,
            "role": role
        })

        return {"id": username, "token": token}

    try:
        for _ in range(data.riders):
            actor = create_actor("rider")

            db.add(RiderLocation(
                rider_username=actor["id"],
                latitude=near_lat,
                longitude=near_lng,
                updated_at=datetime.utcnow(),
                is_available="AVAILABLE",
                capacity=data.rider_capacity
            ))

            result["riders"].append({
                "id": actor["id"],
                "token": actor["token"],
                "capacity": data.rider_capacity
            })

        for _ in range(data.restaurants):
            result["restaurants"].append(create_actor("restaurant"))

        for _ in range(data.customers):
            result["customers"].append(create_actor("customer"))

        db.commit()

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Could not create evaluation actors"
        )

    return result
