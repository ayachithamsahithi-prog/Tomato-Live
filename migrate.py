
import sqlite3
from database import engine, Base
import models

DATABASE = "tomato.db"


def add_column_if_missing(cursor, table, column, definition):
    cursor.execute(f"PRAGMA table_info({table})")
    existing_columns = [
        row[1] for row in cursor.fetchall()
    ]

    if column not in existing_columns:
        cursor.execute(
            f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
        )
        print(f"Added {table}.{column}")
    else:
        print(f"Already exists: {table}.{column}")


conn = sqlite3.connect(DATABASE)
cursor = conn.cursor()

# ORDERS
add_column_if_missing(
    cursor, "orders", "payment_status",
    "VARCHAR DEFAULT 'PENDING'"
)
add_column_if_missing(
    cursor, "orders", "idempotency_key", "VARCHAR"
)
add_column_if_missing(
    cursor, "orders", "created_at", "DATETIME"
)
add_column_if_missing(
    cursor, "orders", "updated_at", "DATETIME"
)
add_column_if_missing(
    cursor, "orders", "cancelled_at", "DATETIME"
)

# RIDER LOCATIONS
add_column_if_missing(
    cursor, "rider_locations", "is_available",
    "VARCHAR DEFAULT 'AVAILABLE'"
)
add_column_if_missing(
    cursor, "rider_locations", "capacity",
    "INTEGER DEFAULT 2"
)

# RIDER ASSIGNMENTS
add_column_if_missing(
    cursor, "rider_assignments", "accepted_at", "DATETIME"
)
add_column_if_missing(
    cursor, "rider_assignments", "completed_at", "DATETIME"
)

conn.commit()
conn.close()

# Create any newly added tables
Base.metadata.create_all(bind=engine)

print("Database migration completed successfully!")
