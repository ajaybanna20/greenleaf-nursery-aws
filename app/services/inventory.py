
import uuid
from datetime import datetime, timezone

from app.config import dynamodb, inventory_table, history_table


def add_plant(name, category, quantity, price):
    if not name or not category:
        raise ValueError("Plant name and category are required")

    if quantity <= 0:
        raise ValueError("Quantity must be greater than zero")

    if price < 0:
        raise ValueError("Price cannot be negative")

    plant_id = str(uuid.uuid4())
    event_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()

    item = {
        "plant_id": plant_id,
        "name": name,
        "category": category,
        "total_stock": quantity,
        "reserved_stock": 0,
        "available_stock": quantity,
        "price": str(price),
        "created_at": now,
        "updated_at": now
    }

    history_item = {
        "event_id": event_id,
        "plant_id": plant_id,
        "action": "STOCK_ADDED",
        "quantity_change": quantity,
        "available_after": quantity,
        "timestamp": now
    }

    dynamodb.meta.client.transact_write_items(
        TransactItems=[
            {
                "Put": {
                    "TableName": inventory_table.name,
                    "Item": item,
                    "ConditionExpression": "attribute_not_exists(plant_id)"
                }
            },
            {
                "Put": {
                    "TableName": history_table.name,
                    "Item": history_item,
                    "ConditionExpression": "attribute_not_exists(event_id)"
                }
            }
        ]
    )

    return item


def get_all_plants():
    response = inventory_table.scan()
    return response.get("Items", [])


def get_plant(plant_id):
    response = inventory_table.get_item(
        Key={"plant_id": plant_id}
    )
    return response.get("Item")

def adjust_stock(plant_id, change, reason):
    from decimal import Decimal

    if not isinstance(change, int) or isinstance(change, bool) or change == 0:
        raise ValueError("Stock change must be a non-zero integer")

    if not reason or not reason.strip():
        raise ValueError("Reason is required")

    plant = get_plant(plant_id)

    if not plant:
        raise ValueError("Plant not found")

    now = datetime.now(timezone.utc).isoformat()
    event_id = str(uuid.uuid4())

    if change > 0:
        action = "STOCK_ADDED"
        update_expression = (
            "SET total_stock = total_stock + :qty, "
            "available_stock = available_stock + :qty, "
            "updated_at = :now"
        )
        condition = "attribute_exists(plant_id)"
    else:
        action = "STOCK_REMOVED"
        update_expression = (
            "SET total_stock = total_stock - :qty, "
            "available_stock = available_stock - :qty, "
            "updated_at = :now"
        )
        condition = "available_stock >= :qty"

    quantity = Decimal(str(abs(change)))

    dynamodb.meta.client.transact_write_items(
        TransactItems=[
            {
                "Update": {
                    "TableName": inventory_table.name,
                    "Key": {"plant_id": plant_id},
                    "UpdateExpression": update_expression,
                    "ConditionExpression": condition,
                    "ExpressionAttributeValues": {
                        ":qty": quantity,
                        ":now": now
                    }
                }
            },
            {
                "Put": {
                    "TableName": history_table.name,
                    "Item": {
                        "event_id": event_id,
                        "plant_id": plant_id,
                        "action": action,
                        "quantity_change": change,
                        "available_after": int(plant["available_stock"]) + change,
                        "reason": reason.strip(),
                        "timestamp": now
                    }
                }
            }
        ]
    )


    return get_plant(plant_id)
