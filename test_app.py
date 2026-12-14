"""Unit tests for the API Lambda handler (DynamoDB is mocked)."""
import json
import os
import sys
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("TABLE_NAME", "test-table")
os.environ.setdefault("AWS_DEFAULT_REGION", "ap-south-1")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "api"))

import app  # noqa: E402


def _event(resource):
    return {"resource": resource, "httpMethod": "GET"}


class HandlerTests(unittest.TestCase):
    def test_profile_returns_single_object_without_keys(self):
        items = [{"section": "PROFILE", "itemId": "000", "name": "Jane"}]
        with patch.object(app.TABLE, "query", return_value={"Items": items}):
            response = app.lambda_handler(_event("/profile"), None)
        self.assertEqual(response["statusCode"], 200)
        self.assertEqual(json.loads(response["body"]), {"name": "Jane"})

    def test_experience_returns_list(self):
        items = [
            {"section": "EXPERIENCE", "itemId": "001", "company": "A"},
            {"section": "EXPERIENCE", "itemId": "002", "company": "B"},
        ]
        with patch.object(app.TABLE, "query", return_value={"Items": items}):
            response = app.lambda_handler(_event("/experience"), None)
        self.assertEqual([i["company"] for i in json.loads(response["body"])], ["A", "B"])

    def test_decimal_is_serialised_as_int(self):
        items = [{"section": "EDUCATION", "itemId": "001", "endYear": Decimal("2026")}]
        with patch.object(app.TABLE, "query", return_value={"Items": items}):
            response = app.lambda_handler(_event("/education"), None)
        self.assertEqual(json.loads(response["body"])[0]["endYear"], 2026)

    def test_pagination_is_followed(self):
        pages = [
            {"Items": [{"section": "SKILLS", "itemId": "001"}], "LastEvaluatedKey": {"k": 1}},
            {"Items": [{"section": "SKILLS", "itemId": "002"}]},
        ]
        with patch.object(app.TABLE, "query", side_effect=pages) as query:
            response = app.lambda_handler(_event("/skills"), None)
        self.assertEqual(query.call_count, 2)
        self.assertEqual(len(json.loads(response["body"])), 2)

    def test_empty_section_returns_404(self):
        with patch.object(app.TABLE, "query", return_value={"Items": []}):
            response = app.lambda_handler(_event("/skills"), None)
        self.assertEqual(response["statusCode"], 404)

    def test_unknown_route_returns_404(self):
        self.assertEqual(app.lambda_handler(_event("/nope"), None)["statusCode"], 404)

    def test_dynamodb_error_returns_500(self):
        from botocore.exceptions import ClientError

        error = ClientError({"Error": {"Code": "InternalServerError"}}, "Query")
        with patch.object(app.TABLE, "query", side_effect=error):
            response = app.lambda_handler(_event("/profile"), None)
        self.assertEqual(response["statusCode"], 500)


if __name__ == "__main__":
    unittest.main()
