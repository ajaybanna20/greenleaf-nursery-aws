from app.routes.auth_routes import staff_required
from botocore.exceptions import ClientError
from flask import Blueprint, request, jsonify
from app.services.inventory import (
    add_plant,
    get_all_plants,
    get_plant,
    adjust_stock
)

inventory_bp = Blueprint("inventory", __name__)


@inventory_bp.route("/plants", methods=["POST"])
@staff_required
def create_plant():
    data = request.get_json(silent=True) or {}

    try:
        plant = add_plant(
            name=data.get("name"),
            category=data.get("category"),
            quantity=int(data.get("quantity", 0)),
            price=float(data.get("price", 0))
        )

        return jsonify({
            "message": "Plant added successfully",
            "plant": plant
        }), 201

    except (ValueError, TypeError) as error:
        return jsonify({"error": str(error)}), 400

    except Exception as error:
        return jsonify({"error": str(error)}), 500


@inventory_bp.route("/plants", methods=["GET"])
def list_plants():
    plants = get_all_plants()
    return jsonify(plants), 200


@inventory_bp.route("/plants/<plant_id>", methods=["GET"])
def plant_details(plant_id):
    plant = get_plant(plant_id)

    if not plant:
        return jsonify({"error": "Plant not found"}), 404

    return jsonify(plant), 200


@inventory_bp.route("/plants/<plant_id>/adjust-stock", methods=["POST"])
@staff_required
def adjust_plant_stock(plant_id):
    data = request.get_json(silent=True) or {}

    try:
        change = data.get("change")

        if not isinstance(change, int) or isinstance(change, bool):
            raise ValueError("Change must be an integer")

        plant = adjust_stock(
            plant_id=plant_id,
            change=change,
            reason=data.get("reason")
        )

        return jsonify({
            "message": "Stock adjusted successfully",
            "plant": plant
        }), 200

    except ValueError as error:
        message = str(error)
        status_code = 404 if message == "Plant not found" else 400
        return jsonify({"error": message}), status_code

    except ClientError as error:
        print("AWS stock adjustment error:", error)
        return jsonify({
            "error": "Stock adjustment failed. Check available stock."
        }), 409

    except Exception as error:
        print("Unexpected stock adjustment error:", error)
        return jsonify({"error": "Internal server error."}), 500


@inventory_bp.route("/history", methods=["GET"])
@staff_required
def list_history():
    from app.config import history_table
    try:
        items = history_table.scan().get("Items", [])
        items.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
        return jsonify(items[:25]), 200
    except Exception as error:
        print("Error retrieving history:", error)
        return jsonify({"error": "Unable to retrieve stock history."}), 500


@inventory_bp.route("/plants/<plant_id>", methods=["DELETE"])
@staff_required
def delete_plant(plant_id):
    from app.config import inventory_table
    try:
        plant = get_plant(plant_id)
        if not plant:
            return jsonify({"error": "Plant not found"}), 404
        if int(plant.get("reserved_stock", 0)) > 0:
            return jsonify({"error": "Cannot delete a plant with active reserved stock"}), 409
        inventory_table.delete_item(Key={"plant_id": plant_id})
        return jsonify({"message": "Plant deleted successfully"}), 200
    except Exception as error:
        print("Error deleting plant:", error)
        return jsonify({"error": "Unable to delete plant."}), 500
