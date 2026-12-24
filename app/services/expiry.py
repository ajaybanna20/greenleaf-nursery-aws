
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from app.config import dynamodb, inventory_table, reservations_table, history_table


def expire_reservations():
    current_time = int(time.time())

    expired_reservations = []
    scan_kwargs = {
        "FilterExpression": "expires_at_epoch <= :now AND #status = :reserved",
        "ExpressionAttributeNames": {
            "#status": "status"
        },
        "ExpressionAttributeValues": {
            ":now": current_time,
            ":reserved": "RESERVED"
        }
    }

    while True:
        response = reservations_table.scan(**scan_kwargs)
        expired_reservations.extend(response.get("Items", []))

        if "LastEvaluatedKey" not in response:
            break

        scan_kwargs["ExclusiveStartKey"] = response["LastEvaluatedKey"]

    expired_count = 0

    for reservation in expired_reservations:
        reservation_id = reservation["reservation_id"]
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
                        "action": "RESERVATION_EXPIRED",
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
                    "SET #status = :expired, expired_at = :now"
                ),
                "ConditionExpression": (
                    "#status = :reserved AND expires_at_epoch <= :current_time"
                ),
                "ExpressionAttributeNames": {
                    "#status": "status"
                },
                "ExpressionAttributeValues": {
                    ":expired": "EXPIRED",
                    ":reserved": "RESERVED",
                    ":now": now,
                    ":current_time": current_time
                }
            }
        })

        try:
            dynamodb.meta.client.transact_write_items(
                TransactItems=transaction_items
            )
            expired_count += 1

        except Exception as error:
            print(
                f"Could not expire reservation {reservation_id}: {error}"
            )

    return expired_count

