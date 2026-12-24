from datetime import datetime, timezone
from functools import wraps
from botocore.exceptions import ClientError
from flask import Blueprint, request, jsonify, session
from werkzeug.security import generate_password_hash, check_password_hash
from app.config import dynamodb

auth_bp = Blueprint("auth", __name__)
users_table = dynamodb.Table("nursery_users")


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user" not in session:
            return jsonify({"error": "Authentication required"}), 401
        return fn(*args, **kwargs)
    return wrapper


def staff_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = session.get("user")
        if not user:
            return jsonify({"error": "Authentication required"}), 401
        if user.get("role") != "staff":
            return jsonify({"error": "Staff authorization required"}), 403
        return fn(*args, **kwargs)
    return wrapper


@auth_bp.route("/auth/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not name or not email or "@" not in email:
        return jsonify({"error": "Valid name and email are required"}), 400
    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400

    # Always force role="customer" on public signup to prevent privilege escalation
    item = {
        "email": email,
        "name": name,
        "role": "customer",
        "password_hash": generate_password_hash(password),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    try:
        users_table.put_item(
            Item=item,
            ConditionExpression="attribute_not_exists(email)",
        )
    except ClientError as err:
        if err.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            return jsonify({"error": "An account with this email already exists"}), 409
        print("User registration error:", err)
        return jsonify({"error": "Unable to create account"}), 500

    session["user"] = {"email": email, "name": name, "role": "customer"}
    return jsonify({"message": "Account created", "user": session["user"]}), 201


@auth_bp.route("/auth/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400

    try:
        res = users_table.get_item(Key={"email": email})
        user = res.get("Item")
    except ClientError as err:
        print("User lookup error:", err)
        return jsonify({"error": "Unable to verify credentials"}), 500

    if not user or not check_password_hash(user.get("password_hash", ""), password):
        return jsonify({"error": "Invalid email or password"}), 401

    session["user"] = {
        "email": user["email"],
        "name": user["name"],
        "role": user["role"],
    }
    return jsonify({"message": "Logged in", "user": session["user"]}), 200


@auth_bp.route("/auth/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"message": "Logged out"}), 200


@auth_bp.route("/auth/me", methods=["GET"])
def me():
    user = session.get("user")
    if not user:
        return jsonify({"error": "Not authenticated"}), 401
    try:
        db_user = users_table.get_item(Key={"email": user["email"]}).get("Item") or {}
        full = {
            **user,
            "name": db_user.get("name", user["name"]),
            "phone": db_user.get("phone", ""),
            "address": db_user.get("address", ""),
            "avatar": db_user.get("avatar", ""),
        }
        return jsonify({"user": full}), 200
    except Exception:
        return jsonify({"user": user}), 200


@auth_bp.route("/auth/profile", methods=["PUT"])
@login_required
def update_profile():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    phone = (data.get("phone") or "").strip()
    address = (data.get("address") or "").strip()
    if not name or len(name) < 2:
        return jsonify({"error": "Name must be at least 2 characters"}), 400

    email = session["user"]["email"]
    try:
        users_table.update_item(
            Key={"email": email},
            UpdateExpression="SET #n = :name, phone = :phone, address = :addr",
            ExpressionAttributeNames={"#n": "name"},
            ExpressionAttributeValues={":name": name, ":phone": phone, ":addr": address},
        )
        session["user"] = {**session["user"], "name": name, "phone": phone, "address": address}
        return jsonify({"message": "Profile updated", "user": session["user"]}), 200
    except ClientError as err:
        print("Profile update error:", err)
        return jsonify({"error": "Unable to update profile"}), 500


@auth_bp.route("/auth/change-password", methods=["POST"])
@login_required
def change_password():
    data = request.get_json(silent=True) or {}
    current_pw = data.get("current_password") or ""
    new_pw = data.get("new_password") or ""

    if len(new_pw) < 8:
        return jsonify({"error": "New password must be at least 8 characters"}), 400

    email = session["user"]["email"]
    try:
        res = users_table.get_item(Key={"email": email})
        user = res.get("Item")
        if not user or not check_password_hash(user.get("password_hash", ""), current_pw):
            return jsonify({"error": "Current password is incorrect"}), 401

        users_table.update_item(
            Key={"email": email},
            UpdateExpression="SET password_hash = :pw",
            ExpressionAttributeValues={":pw": generate_password_hash(new_pw)},
        )
        return jsonify({"message": "Password changed successfully"}), 200
    except ClientError as err:
        print("Password change error:", err)
        return jsonify({"error": "Unable to change password"}), 500


@auth_bp.route("/auth/avatar", methods=["PUT"])
@login_required
def update_avatar():
    data = request.get_json(silent=True) or {}
    avatar = (data.get("avatar") or "").strip()
    if avatar and (not avatar.startswith("data:image/") or len(avatar) > 250000):
        return jsonify({"error": "Invalid image or file too large"}), 400
    email = session["user"]["email"]
    try:
        users_table.update_item(
            Key={"email": email},
            UpdateExpression="SET avatar = :av",
            ExpressionAttributeValues={":av": avatar},
        )
        session["user"] = {**session["user"], "avatar": avatar}
        return jsonify({"message": "Profile photo updated", "user": session["user"]}), 200
    except ClientError as err:
        print("Avatar update error:", err)
        return jsonify({"error": "Unable to save profile photo"}), 500
