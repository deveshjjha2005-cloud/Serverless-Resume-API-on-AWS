"""Lambda handler for the Resume API.

Each route maps to one DynamoDB partition (a resume section). The handler
queries that partition and returns the items as JSON.
"""
import json
import logging
import os
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

TABLE = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])

# API Gateway resource path -> DynamoDB partition key value
ROUTES = {
    "/profile": "PROFILE",
    "/experience": "EXPERIENCE",
    "/education": "EDUCATION",
    "/skills": "SKILLS",
}

HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
}


def _json_default(value):
    """Serialise DynamoDB Decimals as int/float."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    raise TypeError(f"Unserialisable type: {type(value)}")


def _response(status, body):
    return {
        "statusCode": status,
        "headers": HEADERS,
        "body": json.dumps(body, default=_json_default),
    }


def _query_section(section):
    """Return all items in a section, handling pagination, without key attributes."""
    items, kwargs = [], {"KeyConditionExpression": Key("section").eq(section)}
    while True:
        page = TABLE.query(**kwargs)
        items.extend(page["Items"])
        if "LastEvaluatedKey" not in page:
            break
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    return [
        {k: v for k, v in item.items() if k not in ("section", "itemId")}
        for item in items
    ]


def lambda_handler(event, context):
    section = ROUTES.get(event.get("resource"))
    if section is None:
        return _response(404, {"message": "Not found"})

    try:
        items = _query_section(section)
    except ClientError:
        logger.exception("DynamoDB query failed for section %s", section)
        return _response(500, {"message": "Internal server error"})

    if not items:
        return _response(404, {"message": f"No data found for {section.lower()}"})

    # Profile is a single object; the other sections are lists.
    return _response(200, items[0] if section == "PROFILE" else items)
