import getpass
from datetime import datetime, timezone
from werkzeug.security import generate_password_hash
from app.config import dynamodb

table = dynamodb.Table("nursery_users")
name = input("Staff full name: ").strip()
email = input("Staff email: ").strip().lower()
pw = getpass.getpass("Staff password (8+ chars, hidden): ")

if not name or not email or len(pw) < 8:
    raise SystemExit("Valid name, email, and 8+ char password are required.")

table.put_item(Item={
    "email": email,
    "name": name,
    "role": "staff",
    "password_hash": generate_password_hash(pw),
    "created_at": datetime.now(timezone.utc).isoformat(),
})
print("STAFF ACCOUNT CREATED:", email)
