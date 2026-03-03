import json
import os

import boto3


ddb = boto3.client("dynamodb")
s3 = boto3.client("s3")

JOBS_TABLE = os.environ["JOBS_TABLE"]
PRESIGN_EXPIRY = int(os.environ.get("PRESIGN_EXPIRY", "3600"))


def _resp(code, body, extra_headers=None):
    headers = {
        "Content-Type": "application/json",
        "Access-Control-Allow-Origin": os.environ.get("FRONTEND_ORIGIN", "*"),
    }
    if extra_headers:
        headers.update(extra_headers)
    return {"statusCode": code, "headers": headers, "body": json.dumps(body)}


def handler(event, context):
    job_id = event["pathParameters"]["jobId"]
    item = ddb.get_item(TableName=JOBS_TABLE, Key={"jobId": {"S": job_id}}).get("Item")
    if not item:
        return _resp(404, {"error": "NOT_FOUND", "message": "job not found"})

    status = item.get("status", {}).get("S", "")
    if status != "SUCCEEDED":
        retry = 2 if status in ("SUBMITTED", "STARTED", "SPLITTING", "TEXTRACT_RUNNING") else 5
        return _resp(202, {"jobId": job_id, "status": status, "retryAfterSeconds": retry})

    bucket = item.get("outputBucket", {}).get("S")
    key = item.get("outputKey", {}).get("S")
    if not bucket or not key:
        return _resp(500, {"error": "INTERNAL", "message": "missing output pointer"})

    url = s3.generate_presigned_url(
        ClientMethod="get_object",
        Params={"Bucket": bucket, "Key": key},
        ExpiresIn=PRESIGN_EXPIRY,
    )
    return _resp(
        200,
        {
            "jobId": job_id,
            "status": "SUCCEEDED",
            "downloadUrl": url,
            "expiresInSeconds": PRESIGN_EXPIRY,
        },
    )
