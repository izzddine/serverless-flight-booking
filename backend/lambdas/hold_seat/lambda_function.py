import json
import os
import time
import uuid
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

# DynamoDB client
dynamodb = boto3.client("dynamodb")

# Environment variables (configured later in AWS)
FLIGHTS_TABLE = os.environ.get("FLIGHTS_TABLE", "Flights")
RESERVATIONS_TABLE = os.environ.get("RESERVATIONS_TABLE", "Reservations")
HOLD_SECONDS = int(os.environ.get("HOLD_SECONDS", "900"))  # 15 minutes


def response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type,Authorization",
            "Access-Control-Allow-Methods": "OPTIONS,GET,POST,PATCH"
        },
        "body": json.dumps(body)
    }


def lambda_handler(event, context):
    try:
        body = json.loads(event.get("body", "{}"))

        flight_id = body.get("flightId")
        passenger_name = body.get("passengerName")
        passenger_email = body.get("passengerEmail")

        if not flight_id or not passenger_name:
            return response(400, {
                "message": "flightId and passengerName are required"
            })

        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()
        now_epoch = int(time.time())
        expires_epoch = now_epoch + HOLD_SECONDS

        reservation_id = str(uuid.uuid4())

        # Reservation item
        reservation_item = {
            "reservationId": {"S": reservation_id},
            "flightId": {"S": flight_id},
            "passengerName": {"S": passenger_name},
            "status": {"S": "HOLD"},
            "createdAt": {"S": now_iso},
            "holdExpiresAt": {"N": str(expires_epoch)},
            "ttl": {"N": str(expires_epoch)},
            "gsi1pk": {"S": f"FLIGHT#{flight_id}"},
            "gsi1sk": {"N": str(expires_epoch)}
        }

        if passenger_email:
            reservation_item["passengerEmail"] = {"S": passenger_email}

        # Atomic transaction:
        # 1. Decrease availableSeats (only if >= 1)
        # 2. Create reservation
        dynamodb.transact_write_items(
            TransactItems=[
                {
                    "Update": {
                        "TableName": FLIGHTS_TABLE,
                        "Key": {"flightId": {"S": flight_id}},
                        "UpdateExpression": (
                            "SET availableSeats = availableSeats - :one, "
                            "updatedAt = :now"
                        ),
                        "ConditionExpression": (
                            "attribute_exists(flightId) AND availableSeats >= :one"
                        ),
                        "ExpressionAttributeValues": {
                            ":one": {"N": "1"},
                            ":now": {"S": now_iso}
                        }
                    }
                },
                {
                    "Put": {
                        "TableName": RESERVATIONS_TABLE,
                        "Item": reservation_item,
                        "ConditionExpression": (
                            "attribute_not_exists(reservationId)"
                        )
                    }
                }
            ]
        )

        return response(201, {
            "message": "Seat held successfully",
            "reservationId": reservation_id,
            "flightId": flight_id,
            "status": "HOLD",
            "holdExpiresAt": expires_epoch
        })

    except dynamodb.exceptions.TransactionCanceledException:
        return response(409, {
            "message": "No seats available or flight not found"
        })

    except ClientError as e:
        print("AWS error:", e)
        return response(500, {
            "message": "AWS error",
            "detail": str(e)
        })

    except Exception as e:
        print("Unhandled error:", e)
        return response(500, {
            "message": "Internal server error",
            "detail": str(e)
        })
