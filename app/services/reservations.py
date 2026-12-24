from boto3.dynamodb.conditions import Attr
from decimal import Decimal
from datetime import datetime, timezone, timedelta
import uuid

from app.config import dynamodb, inventory_table, reservations_table, history_table


def create_reservation(items, customer_name, user_email=None):
    if not isinstance(items, list) or not items:
        raise ValueError("At least one plant is required")

    if not isinstance(customer_name, str) or not customer_name.strip():
        raise ValueError("Customer name is required")

    # Combine duplicate plant IDs
    combined_items = {}

    for entry in items:
        if not isinstance(entry, dict):
            raise ValueError("Each item must be an object")

        plant_id = entry.get("plant_id")
        quantity = entry.get("quantity")

        if not isinstance(plant_id, str) or not plant_id.strip():
            raise ValueError("Valid plant ID is required")

        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Quantity must be a positive integer")

        combined_items[plant_id] = (
            combined_items.get(plant_id, 0) + quantity
        )

    reservation_id = str(uuid.uuid4())
    current_time = datetime.now(timezone.utc)
    now = current_time.isoformat()

    expires_at = (
        current_time + timedelta(minutes=30)
    ).isoformat()

    transaction_items = []
    reserved_plants = []

    for plant_id, quantity in combined_items.items():

        plant = inventory_table.get_item(
            Key={"plant_id": plant_id},
            ConsistentRead=True
        ).get("Item")

        if not plant:
            raise ValueError(f"Plant not found: {plant_id}")

        transaction_items.append({
            "Update": {
                "TableName": inventory_table.name,
                "Key": {"plant_id": plant_id},
                "UpdateExpression": (
                    "SET reserved_stock = reserved_stock + :qty, "
                    "available_stock = available_stock - :qty, "
                    "updated_at = :now"
                ),
                "ConditionExpression": "available_stock >= :qty",
                "ExpressionAttributeValues": {
                    ":qty": Decimal(str(quantity)),
                    ":now": now
                }
            }
        })

        transaction_items.append({
            "Put": {
                "TableName": history_table.name,
                "Item": {
                    "event_id": str(uuid.uuid4()),
                    "plant_id": plant_id,
                    "action": "STOCK_RESERVED",
                    "quantity_change": -quantity,
                    "timestamp": now,
                    "reservation_id": reservation_id
                }
            }
        })

        reserved_plants.append({
            "plant_id": plant_id,
            "name": plant["name"],
            "quantity": quantity,
            "price": str(plant["price"])
        })

    reservation = {
    "reservation_id": reservation_id,
    "customer_name": customer_name.strip(),
    "user_email": (user_email or "").strip().lower(),
    "items": reserved_plants,
    "status": "RESERVED",
    "created_at": now,
    "expires_at": expires_at,
    "expires_at_epoch": int(
        current_time.timestamp() + 1800
    )
}

    transaction_items.append({
        "Put": {
            "TableName": reservations_table.name,
            "Item": reservation
        }
    })

    dynamodb.meta.client.transact_write_items(
        TransactItems=transaction_items
    )

    return reservation
 
def cancel_reservation(reservation_id):
    if not isinstance(reservation_id, str) or not reservation_id.strip():
        raise ValueError("Valid reservation ID is required")

    response = reservations_table.get_item(
        Key={"reservation_id": reservation_id},
        ConsistentRead=True
    )

    reservation = response.get("Item")

    if not reservation:
        raise ValueError("Reservation not found")

    if reservation.get("status") != "RESERVED":
        raise ValueError(
            f"Cannot cancel reservation with status: {reservation.get('status')}"
        )

    current_time = int(datetime.now(timezone.utc).timestamp())

    expiry = reservation.get("expires_at_epoch")

    if expiry is not None and int(expiry) <= current_time:
        raise ValueError("Reservation has expired and cannot be cancelled")

    now = datetime.now(timezone.utc).isoformat()
    transaction_items = []

    for item in reservation["items"]:
        plant_id = item["plant_id"]
        quantity = Decimal(str(item["quantity"]))

        transaction_items.append({
            "Update": {
                "TableName": inventory_table.name,
                "Key": {"plant_id": plant_id},
                "UpdateExpression": (
                    "SET available_stock = available_stock + :qty, "
                    "reserved_stock = reserved_stock - :qty, "
                    "updated_at = :now"
                ),
                "ConditionExpression": "reserved_stock >= :qty",
                "ExpressionAttributeValues": {
                    ":qty": quantity,
                    ":now": now
                }
            }
        })

        transaction_items.append({
            "Put": {
                "TableName": history_table.name,
                "Item": {
                    "event_id": str(uuid.uuid4()),
                    "plant_id": plant_id,
                    "action": "RESERVATION_CANCELLED",
                    "quantity_change": quantity,
                    "timestamp": now,
                    "reservation_id": reservation_id
                }
            }
        })

    transaction_items.append({
        "Update": {
            "TableName": reservations_table.name,
            "Key": {"reservation_id": reservation_id},
            "UpdateExpression": (
                "SET #status = :cancelled, cancelled_at = :now"
            ),
            "ConditionExpression": (
                "#status = :reserved AND "
                "(attribute_not_exists(expires_at_epoch) "
                "OR expires_at_epoch > :current_time)"
            ),
            "ExpressionAttributeNames": {
                "#status": "status"
            },
            "ExpressionAttributeValues": {
                ":cancelled": "CANCELLED",
                ":reserved": "RESERVED",
                ":now": now,
                ":current_time": current_time
            }
        }
    })

    dynamodb.meta.client.transact_write_items(
        TransactItems=transaction_items
    )

    reservation["status"] = "CANCELLED"
    reservation["cancelled_at"] = now

    return reservation

def complete_reservation(reservation_id, completion_status):
    if completion_status not in ["PICKED_UP", "DELIVERED"]:
        raise ValueError("Status must be PICKED_UP or DELIVERED")

    response = reservations_table.get_item(
        Key={"reservation_id": reservation_id},
        ConsistentRead=True
    )

    reservation = response.get("Item")

    if not reservation:
        raise ValueError("Reservation not found")

    if reservation.get("status") != "RESERVED":
        raise ValueError(
            f"Cannot complete reservation with status: {reservation.get('status')}"
        )

    current_time = int(datetime.now(timezone.utc).timestamp())

    expiry = reservation.get("expires_at_epoch")

    if expiry is not None and int(expiry) <= current_time:
        raise ValueError("Reservation has expired")

    now = datetime.now(timezone.utc).isoformat()
    transaction_items = []

    for item in reservation["items"]:
        plant_id = item["plant_id"]
        quantity = Decimal(str(item["quantity"]))

        transaction_items.append({
            "Update": {
                "TableName": inventory_table.name,
                "Key": {"plant_id": plant_id},
                "UpdateExpression": (
                    "SET total_stock = total_stock - :qty, "
                    "reserved_stock = reserved_stock - :qty, "
                    "updated_at = :now"
                ),
                "ConditionExpression": (
                    "reserved_stock >= :qty AND total_stock >= :qty"
                ),
                "ExpressionAttributeValues": {
                    ":qty": quantity,
                    ":now": now
                }
            }
        })

        transaction_items.append({
            "Put": {
                "TableName": history_table.name,
                "Item": {
                    "event_id": str(uuid.uuid4()),
                    "plant_id": plant_id,
                    "action": completion_status,
                    "quantity_change": -int(quantity),
                    "timestamp": now,
                    "reservation_id": reservation_id
                }
            }
        })

    transaction_items.append({
        "Update": {
            "TableName": reservations_table.name,
            "Key": {"reservation_id": reservation_id},
            "UpdateExpression": (
                "SET #status = :completed, completed_at = :now"
            ),
            "ConditionExpression": (
                "#status = :reserved AND "
                "(attribute_not_exists(expires_at_epoch) "
                "OR expires_at_epoch > :current_time)"
            ),
            "ExpressionAttributeNames": {
                "#status": "status"
            },
            "ExpressionAttributeValues": {
                ":completed": completion_status,
                ":reserved": "RESERVED",
                ":now": now,
                ":current_time": current_time
            }
        }
    })

    dynamodb.meta.client.transact_write_items(
        TransactItems=transaction_items
    )

    reservation["status"] = completion_status
    reservation["completed_at"] = now

    return reservation
def get_all_reservations(status=None, customer_name=None, limit=10, last_key=None):

    filter_expression = None

    if status:
        filter_expression = Attr("status").eq(status)

    if customer_name:
        customer_filter = Attr("customer_name").contains(customer_name)

        if filter_expression:
            filter_expression = filter_expression & customer_filter
        else:
            filter_expression = customer_filter

    scan_params = {
        "Limit": limit
    }

    if filter_expression:
        scan_params["FilterExpression"] = filter_expression

    if last_key:
        scan_params["ExclusiveStartKey"] = last_key

    response = reservations_table.scan(**scan_params)

    return {
        "reservations": response.get("Items", []),
        "last_key": response.get("LastEvaluatedKey")
    }
def get_reservation_by_id(reservation_id):
    if not isinstance(reservation_id, str) or not reservation_id.strip():
        raise ValueError("Valid reservation ID is required")

    response = reservations_table.get_item(
        Key={"reservation_id": reservation_id},
        ConsistentRead=True
    )

    reservation = response.get("Item")

    if not reservation:
        raise ValueError("Reservation not found")

    return reservation
