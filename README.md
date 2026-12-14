# Serverless Resume API on AWS

A serverless REST API that serves resume data (profile, experience, education, skills),
built with **API Gateway**, **Lambda (Python 3.12)** and **DynamoDB**, and deployed with **AWS SAM**.
Access requires an **API key**, and a **usage plan** enforces throttling and a daily quota.

## Architecture

```
Client --(x-api-key)--> API Gateway --> Lambda (app.py) --> DynamoDB
                         |  usage plan:                         ^
                         |  rate / burst / quota                |
                                                                |
CloudFormation custom resource --> Lambda (seed.py) -- reads resume.json
```

| Resource | Purpose |
| --- | --- |
| `AWS::DynamoDB::Table` | Stores the resume. Partition key `section`, sort key `itemId`. On-demand billing. |
| `AWS::Serverless::Api` | REST API with `ApiKeyRequired`, an API key and a usage plan. |
| `ApiFunction` | Reads one section per request. Least-privilege read-only policy. |
| `SeedFunction` + custom resource | Reads `src/seed/resume.json` and loads it into DynamoDB during deployment. Write-only policy. |

### Data model

| `section` (PK) | `itemId` (SK) | Example attributes |
| --- | --- | --- |
| `PROFILE` | `000` | name, title, email, summary, links |
| `EXPERIENCE` | `001`, `002`, ... | company, role, startDate, endDate, highlights |
| `EDUCATION` | `001`, ... | institution, degree, startYear, endYear |
| `SKILLS` | `001`, ... | category, items |

One `Query` on the partition key returns a whole section, in order, with no table scans.

## Endpoints

All requests need the header `x-api-key: <your key>`.

| Method | Path | Returns |
| --- | --- | --- |
| GET | `/profile` | Personal information (object) |
| GET | `/experience` | Work experience (list) |
| GET | `/education` | Education (list) |
| GET | `/skills` | Skills (list) |

Status codes: `200` OK, `403` missing/invalid API key, `404` unknown route or empty section,
`429` throttled or quota exceeded, `500` backend error.

## Prerequisites

- AWS account and [AWS CLI](https://aws.amazon.com/cli/) configured (`aws configure`)
- [AWS SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html)
- Python 3.12

## Deploy

1. Edit `src/seed/resume.json` with your own details.
2. Build and deploy:

```bash
sam build
sam deploy --guided      # first time; accept defaults, choose your region
```

3. Note the `ApiUrl` and `ApiKeyId` stack outputs, then fetch the key value:

```bash
aws apigateway get-api-key --api-key <ApiKeyId> --include-value --query value --output text
```

## Try it

```bash
export API_URL=<ApiUrl output>
export API_KEY=<key value>

curl -H "x-api-key: $API_KEY" $API_URL/profile
curl -H "x-api-key: $API_KEY" $API_URL/experience
curl -H "x-api-key: $API_KEY" $API_URL/education
curl -H "x-api-key: $API_KEY" $API_URL/skills

# No key -> 403 Forbidden
curl -i $API_URL/profile
```

### Verify throttling

Defaults are 5 requests/second, burst 10, 1000 requests/day (all are template parameters).
Fire a quick burst and watch for `429` responses:

```bash
for i in $(seq 1 40); do
  curl -s -o /dev/null -w "%{http_code}\n" -H "x-api-key: $API_KEY" $API_URL/profile &
done; wait
```

## Updating resume data

Edit `src/seed/resume.json`, then redeploy with a new `DataVersion` so the seeder runs again:

```bash
sam build && sam deploy --parameter-overrides DataVersion=2
```

Note: the seeder overwrites items by key. If you remove an entry from the JSON, delete the old item
from the table manually (or delete and redeploy the stack).

## Tests

```bash
pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

## Clean up

```bash
sam delete
```

## Security notes

- API keys identify clients and enable throttling; they are not a full authentication system.
  For per-user auth, add a Cognito or Lambda authorizer.
- IAM policies are scoped to the single table (read-only for the API, write-only for the seeder).
- CORS is open (`*`) for convenience; restrict it in `app.py` for production.
