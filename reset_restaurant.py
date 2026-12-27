from database import SessionLocal
from models import User
from auth import hash_password

db = SessionLocal()

try:
    users = db.query(User).filter(User.role == "restaurant").all()

    if not users:
        print("No restaurant accounts found.")
    else:
        for user in users:
            user.password = hash_password("Tomato@123")
            print("Password reset for:", user.username)

        db.commit()
        print("Restaurant password reset successful!")

finally:
    db.close()