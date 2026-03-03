import json
import os
import time
from datetime import datetime, timezone

import boto3


ddb = boto3.client("dynamodb")
s3 = boto3.client("s3")
sfn = boto3.client("stepfunctions")

JOBS_TABLE = os.environ["JOBS_TABLE"]
SM_ARN = os.environ["STATE_MACHINE_ARN"]


def _resp(code, body):
    return {
        "statusCode": code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": os.environ.get("FRONTEND_ORIGIN", "*"),
        },
        "body": json.dumps(body),
    }


def _utc_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def handler(event, context):
    try:
        job_id = event["pathParameters"]["jobId"]
        now = int(time.time())

        item = ddb.get_item(TableName=JOBS_TABLE, Key={"jobId": {"S": job_id}}).get("Item")
        if not item:
            return _resp(404, {"error": "NOT_FOUND", "message": "job not found"})

        status = item.get("status", {}).get("S", "")
        if status in ("STARTED", "SPLITTING", "TEXTRACT_RUNNING", "POSTPROCESSING", "SUCCEEDED"):
            return _resp(
                202,
                {
                    "jobId": job_id,
                    "status": status,
                    "message": "already started",
                    "links": {"status": f"/jobs/{job_id}", "result": f"/jobs/{job_id}/result"},
                },
            )
        if status == "FAILED":
            return _resp(409, {"error": "CONFLICT", "message": "job already failed; create a new job"})

        bucket = item["inputBucket"]["S"]
        key = item["inputKey"]["S"]

        head = s3.head_object(Bucket=bucket, Key=key)
        bytes_ = int(head["ContentLength"])

        tenant_id = item["tenantId"]["S"]

        ddb.update_item(
            TableName=JOBS_TABLE,
            Key={"jobId": {"S": job_id}},
            UpdateExpression="SET #s=:s, updatedAt=:u, inputBytes=:b",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":s": {"S": "SUBMITTED"},
                ":u": {"S": _utc_iso()},
                ":b": {"N": str(bytes_)},
            },
        )

        execution_input = {
            "jobId": job_id,
            "tenantId": tenant_id,
            "input": {"bucket": bucket, "key": key, "bytes": bytes_},
            "options": {"storeTextractRaw": True},
        }

        sfn.start_execution(
            stateMachineArn=SM_ARN,
            name=f"{job_id}-{now}",
            input=json.dumps(execution_input),
        )

        return _resp(
            202,
            {
                "jobId": job_id,
                "status": "SUBMITTED",
                "links": {"status": f"/jobs/{job_id}", "result": f"/jobs/{job_id}/result"},
            },
        )
    except Exception as exc:
        return _resp(500, {"error": "INTERNAL", "message": str(exc)})
