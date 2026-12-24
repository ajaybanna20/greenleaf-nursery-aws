
import boto3

AWS_REGION = "ap-south-1"

dynamodb = boto3.resource(
    "dynamodb",
    region_name=AWS_REGION
)

inventory_table = dynamodb.Table(
    "nursery-inventory"
)

reservations_table = dynamodb.Table(
    "nursery-reservations"
)

history_table = dynamodb.Table(
    "nursery-stock-history"
)
