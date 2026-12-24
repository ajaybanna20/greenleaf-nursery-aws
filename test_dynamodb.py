
import boto3

# Connect to DynamoDB in Mumbai
dynamodb = boto3.client(
    "dynamodb",
    region_name="ap-south-1"
)

# Our three project tables
tables = [
    "nursery-inventory",
    "nursery-reservations",
    "nursery-stock-history"
]

print("Testing DynamoDB connection...\n")

for table in tables:
    try:
        response = dynamodb.describe_table(
            TableName=table
        )

        status = response["Table"]["TableStatus"]

        print(f"Table: {table}")
        print(f"Status: {status}")
        print("------------------------")

    except Exception as error:
        print(f"Error connecting to {table}: {error}")

print("\nDynamoDB connection test completed.")
