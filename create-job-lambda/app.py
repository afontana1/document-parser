import json
import os
import time
import uuid
from datetime import datetime, timezone

import boto3


ddb = boto3.client("dynamodb")
s3 = boto3.client("s3")

RAW_BUCKET = os.environ["RAW_BUCKET"]
JOBS_TABLE = os.environ["JOBS_TABLE"]
PRESIGN_EXPIRY = int(os.environ.get("PRESIGN_EXPIRY", "3600"))
TTL_DAYS = int(os.environ.get("TTL_DAYS", "30"))


def _resp(code, body, headers=None):
    out_headers = {
        "Content-Type": "application/json",
        "Access-Control-Allow-Origin": os.environ.get("FRONTEND_ORIGIN", "*"),
    }
    if headers:
        out_headers.update(headers)
    return {"statusCode": code, "headers": out_headers, "body": json.dumps(body)}


def _utc_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def handler(event, context):
    try:
        body = json.loads(event.get("body") or "{}")
        tenant_id = body["tenantId"]
        filename = body["filename"]
        content_type = body.get("contentType", "application/pdf")

        job_id = str(uuid.uuid4())
        key = f"{tenant_id}/{job_id}/input/{filename}"
        now = int(time.time())
        ttl = now + TTL_DAYS * 24 * 3600
        now_iso = _utc_iso()

        upload_url = s3.generate_presigned_url(
            ClientMethod="put_object",
            Params={"Bucket": RAW_BUCKET, "Key": key, "ContentType": content_type},
            ExpiresIn=PRESIGN_EXPIRY,
        )

        ddb.put_item(
            TableName=JOBS_TABLE,
            Item={
                "jobId": {"S": job_id},
                "tenantId": {"S": tenant_id},
                "status": {"S": "UPLOADING"},
                "inputBucket": {"S": RAW_BUCKET},
                "inputKey": {"S": key},
                "filename": {"S": filename},
                "contentType": {"S": content_type},
                "createdAt": {"S": now_iso},
                "updatedAt": {"S": now_iso},
                "ttlEpochSeconds": {"N": str(ttl)},
            },
        )

        return _resp(
            201,
            {
                "jobId": job_id,
                "status": "UPLOADING",
                "upload": {
                    "method": "PUT",
                    "url": upload_url,
                    "headers": {"Content-Type": content_type},
                    "expiresInSeconds": PRESIGN_EXPIRY,
                    "s3": {"bucket": RAW_BUCKET, "key": key},
                },
                "links": {
                    "start": f"/jobs/{job_id}/start",
                    "status": f"/jobs/{job_id}",
                    "result": f"/jobs/{job_id}/result",
                },
            },
        )
    except KeyError as exc:
        return _resp(400, {"error": "BAD_REQUEST", "message": f"Missing field: {exc}"})
    except Exception as exc:
        return _resp(500, {"error": "INTERNAL", "message": str(exc)})
