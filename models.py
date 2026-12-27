
from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    DateTime,
    Text,
    Boolean,
    Index
)
from datetime import datetime
from database import Base


# ORDERS
class Order(Base):
    __tablename__ = "orders"

    id = Column(String, primary_key=True, index=True)
    customer_name = Column(String, nullable=False)
    item = Column(String, nullable=False)
    quantity = Column(Integer, nullable=False)
    total = Column(Float, nullable=False)

    status = Column(String, default="PLACED", nullable=False)
    payment_status = Column(String, default="PENDING", nullable=False)

    idempotency_key = Column(
        String,
        unique=True,
        index=True,
        nullable=True
    )

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)
    cancelled_at = Column(DateTime, nullable=True)


# USERS
class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    password = Column(String, nullable=False)
    role = Column(String, nullable=False)


# RIDER LOCATIONS
class RiderLocation(Base):
    __tablename__ = "rider_locations"

    id = Column(Integer, primary_key=True, index=True)

    rider_username = Column(
        String,
        unique=True,
        index=True,
        nullable=False
    )

    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)

    updated_at = Column(DateTime, default=datetime.utcnow)
    is_available = Column(String, default="AVAILABLE")

    capacity = Column(Integer, default=2)


# RIDER ASSIGNMENTS
class RiderAssignment(Base):
    __tablename__ = "rider_assignments"

    id = Column(Integer, primary_key=True, index=True)

    order_id = Column(
        String,
        unique=True,
        index=True,
        nullable=False
    )

    rider_username = Column(String, index=True, nullable=False)

    status = Column(String, default="ASSIGNED")

    assigned_at = Column(DateTime, default=datetime.utcnow)
    accepted_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)


# RIDER OFFERS
class RiderOffer(Base):
    __tablename__ = "rider_offers"

    id = Column(String, primary_key=True, index=True)

    order_id = Column(String, index=True, nullable=False)
    rider_username = Column(String, index=True, nullable=False)

    status = Column(String, default="PENDING")

    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)
    accepted_at = Column(DateTime, nullable=True)


# PAYMENT WEBHOOK EVENTS
class PaymentEvent(Base):
    __tablename__ = "payment_events"

    id = Column(String, primary_key=True, index=True)

    order_id = Column(String, index=True, nullable=False)
    event_type = Column(String, nullable=False)
    amount = Column(Float, nullable=False)

    processed = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


# LIVE TRACKING EVENTS
class TrackingEvent(Base):
    __tablename__ = "tracking_events"

    id = Column(Integer, primary_key=True, index=True)

    order_id = Column(String, index=True, nullable=False)
    rider_username = Column(String, nullable=True)

    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)

    status = Column(String, nullable=False)

    eta_minutes = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


# BACKGROUND DISPATCH JOBS
class DispatchJob(Base):
    __tablename__ = "dispatch_jobs"

    id = Column(Integer, primary_key=True, index=True)

    order_id = Column(
        String,
        unique=True,
        index=True,
        nullable=False
    )

    status = Column(String, default="PENDING")
    attempts = Column(Integer, default=0)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)


# DATABASE INDEXES

Index(
    "idx_rider_location_availability",
    RiderLocation.is_available,
    RiderLocation.updated_at
)

Index(
    "idx_rider_assignment_active",
    RiderAssignment.rider_username,
    RiderAssignment.status
)

Index(
    "idx_rider_offer_lookup",
    RiderOffer.rider_username,
    RiderOffer.status
)


# PREVENT DUPLICATE PENDING OFFERS FOR THE SAME ORDER
Index(
    "uq_one_pending_offer_per_order",
    RiderOffer.order_id,
    unique=True,
    sqlite_where=(RiderOffer.status == "PENDING")
)
