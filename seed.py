"""CloudFormation custom resource: loads resume.json into DynamoDB.

Runs on stack Create/Update. Delete is a no-op because the table is removed
together with the stack.
"""
import json
import logging
import os
import urllib.request
from decimal import Decimal
from pathlib import Path

import boto3

logger = logging.getLogger()
logger.setLevel(logging.INFO)

TABLE = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
RESUME_FILE = Path(__file__).parent / "resume.json"


def load_resume():
    """Write every resume item to DynamoDB and return the item count."""
    # DynamoDB does not accept Python floats, so parse numbers as Decimal.
    data = json.loads(RESUME_FILE.read_text(encoding="utf-8"), parse_float=Decimal)

    items = [{"section": "PROFILE", "itemId": "000", **data["profile"]}]
    for section in ("experience", "education", "skills"):
        for index, entry in enumerate(data[section], start=1):
            items.append({"section": section.upper(), "itemId": f"{index:03d}", **entry})

    with TABLE.batch_writer() as batch:
        for item in items:
            batch.put_item(Item=item)
    return len(items)


def _send(event, context, status, data=None, reason=None):
    """Send the result back to CloudFormation via the pre-signed URL."""
    body = json.dumps(
        {
            "Status": status,
            "Reason": reason or f"See CloudWatch log stream: {context.log_stream_name}",
            "PhysicalResourceId": event.get("PhysicalResourceId") or context.log_stream_name,
            "StackId": event["StackId"],
            "RequestId": event["RequestId"],
            "LogicalResourceId": event["LogicalResourceId"],
            "Data": data or {},
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        event["ResponseURL"], data=body, method="PUT", headers={"Content-Type": ""}
    )
    urllib.request.urlopen(request, timeout=10)


def handler(event, context):
    logger.info("Request type: %s", event["RequestType"])
    try:
        count = 0
        if event["RequestType"] in ("Create", "Update"):
            count = load_resume()
            logger.info("Seeded %d items", count)
        _send(event, context, "SUCCESS", {"ItemCount": count})
    except Exception as exc:  # report every failure, otherwise the stack hangs
        logger.exception("Seeding failed")
        _send(event, context, "FAILED", reason=str(exc))
