from database import SessionLocal
from models import User
from auth import hash_password

db = SessionLocal()

try:
    users = db.query(User).filter(User.role == "rider").all()

    if not users:
        print("No rider accounts found.")
    else:
        for user in users:
            user.password = hash_password("Tomato@123")
            print("Password reset for:", user.username)

        db.commit()
        print("Rider password reset successful!")

finally:
    db.close()