from app.routes.auth_routes import login_required, staff_required
from flask import Blueprint, request, jsonify, session
from botocore.exceptions import ClientError
import base64
import json

from app.services.reservations import (
    create_reservation,
    cancel_reservation,
    complete_reservation,
    get_all_reservations,
    get_reservation_by_id
)

reservation_bp = Blueprint("reservation", __name__)


@reservation_bp.route("/reservations", methods=["POST"])
@login_required
def reserve_plants():
    data = request.get_json(silent=True) or {}

    try:
        user = session["user"]
        cust_name = user["name"] if user["role"] != "staff" else (data.get("customer_name") or user["name"])
        reservation = create_reservation(
            items=data.get("items", []),
            customer_name=cust_name,
            user_email=user["email"]
        )

        return jsonify({
            "message": "Reservation successful",
            "reservation": reservation
        }), 201

    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    except ClientError as error:
        error_code = error.response.get("Error", {}).get("Code")

        if error_code == "TransactionCanceledException":
            reasons = error.response.get("CancellationReasons", [])
            if any(
                reason.get("Code") == "ConditionalCheckFailed"
                for reason in reasons
            ):
                return jsonify({
                    "error": "Insufficient stock for one or more plants."
                }), 409

        print("AWS error:", error)
        return jsonify({"error": "Unable to process reservation."}), 500

    except Exception as error:
        print("Unexpected error:", error)
        return jsonify({"error": "Internal server error."}), 500
@reservation_bp.route("/reservations/<reservation_id>/cancel", methods=["POST"])
@login_required
def cancel_reservation_route(reservation_id):
    try:
        user = session["user"]
        existing = get_reservation_by_id(reservation_id)
        if user["role"] != "staff" and existing.get("user_email") != user["email"]:
            return jsonify({"error": "You can only cancel your own reservations"}), 403
        reservation = cancel_reservation(reservation_id)

        return jsonify({
            "message": "Reservation cancelled successfully",
            "reservation": reservation
        }), 200

    except ValueError as error:
        message = str(error)

        if message == "Reservation not found":
            status_code = 404
        elif "status" in message or "expired" in message:
            status_code = 409
        else:
            status_code = 400

        return jsonify({"error": message}), status_code

    except ClientError as error:
        print("AWS cancellation error:", error)
        return jsonify({
            "error": "Unable to cancel reservation due to a transaction conflict."
        }), 409

    except Exception as error:
        print("Unexpected cancellation error:", error)
        return jsonify({"error": "Internal server error."}), 500
@reservation_bp.route(
    "/reservations/<reservation_id>/complete",
    methods=["POST"]
)
@staff_required
def complete_reservation_route(reservation_id):
    data = request.get_json(silent=True) or {}

    try:
        reservation = complete_reservation(
            reservation_id,
            data.get("status")
        )

        return jsonify({
            "message": "Reservation completed successfully",
            "reservation": reservation
        }), 200

    except ValueError as error:
        message = str(error)

        if message == "Reservation not found":
            status_code = 404
        elif "status" in message or "expired" in message:
            status_code = 409
        else:
            status_code = 400

        return jsonify({"error": message}), status_code

    except ClientError as error:
        print("AWS completion error:", error)
        return jsonify({
            "error": "Unable to complete reservation due to a transaction conflict."
        }), 409

    except Exception as error:
        print("Unexpected completion error:", error)
        return jsonify({"error": "Internal server error."}), 500
@reservation_bp.route("/reservations", methods=["GET"])
@login_required
def list_reservations():
    try:
        status = request.args.get("status")
        customer_name = request.args.get("customer_name")

        limit_value = request.args.get("limit")

        try:
            limit = int(limit_value) if limit_value is not None else 10
        except ValueError:
            return jsonify({
                "error": "Limit must be an integer"
            }), 400

        if limit < 1 or limit > 100:
            return jsonify({
                "error": "Limit must be between 1 and 100"
            }), 400

        last_key_token = request.args.get("last_key")
        last_key = None

        if last_key_token:
            try:
                decoded_key = base64.urlsafe_b64decode(
                    last_key_token.encode()
                ).decode()

                last_key = json.loads(decoded_key)

            except Exception:
                return jsonify({
                    "error": "Invalid pagination token"
                }), 400

        result = get_all_reservations(
            status=status,
            customer_name=customer_name,
            limit=limit,
            last_key=last_key
        )

        next_token = None

        if result["last_key"]:
            next_token = base64.urlsafe_b64encode(
                json.dumps(result["last_key"]).encode()
            ).decode()

        items = result["reservations"]
        user = session["user"]
        if user["role"] != "staff":
            items = [r for r in items if r.get("user_email") == user["email"]]

        return jsonify({
            "count": len(items),
            "reservations": items,
            "next_token": next_token
        }), 200

    except Exception as error:
        print("Error retrieving reservations:", error)
        return jsonify({
            "error": "Unable to retrieve reservations."
        }), 500
def get_reservation(reservation_id):
    try:
        reservation = get_reservation_by_id(reservation_id)

        return jsonify({
            "reservation": reservation
        }), 200

    except ValueError as error:
        message = str(error)

        if message == "Reservation not found":
            return jsonify({"error": message}), 404

        return jsonify({"error": message}), 400

    except Exception as error:
        print("Error retrieving reservation:", error)
        return jsonify({
            "error": "Unable to retrieve reservation."
        }), 500


@reservation_bp.route("/reservations/<reservation_id>/track", methods=["GET"])
@login_required
def track_reservation(reservation_id):
    try:
        res = get_reservation_by_id(reservation_id)
        user = session["user"]
        if user["role"] != "staff" and res.get("user_email") != user["email"]:
            return jsonify({"error": "You can only track your own orders"}), 403
        return jsonify({"reservation": res}), 200
    except ValueError as error:
        msg = str(error)
        return jsonify({"error": msg}), 404 if msg == "Reservation not found" else 400
    except Exception as error:
        print("Track error:", error)
        return jsonify({"error": "Unable to track order."}), 500
