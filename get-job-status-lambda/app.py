import json
import os

import boto3


ddb = boto3.client("dynamodb")
JOBS_TABLE = os.environ["JOBS_TABLE"]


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

    def g_str(k):
        return item.get(k, {}).get("S")

    def g_num(k):
        v = item.get(k, {}).get("N")
        return int(v) if v else None

    out = {
        "jobId": g_str("jobId"),
        "tenantId": g_str("tenantId"),
        "status": g_str("status"),
        "createdAt": g_str("createdAt"),
        "updatedAt": g_str("updatedAt"),
        "input": {
            "bucket": g_str("inputBucket"),
            "key": g_str("inputKey"),
            "bytes": g_num("inputBytes"),
            "filename": g_str("filename"),
            "contentType": g_str("contentType"),
        },
        "progress": {
            "partsTotal": g_num("partsTotal"),
            "partsDone": g_num("partsDone"),
        },
        "output": {
            "bucket": g_str("outputBucket"),
            "key": g_str("outputKey"),
        },
        "errorMessage": g_str("errorMessage"),
        "links": {
            "result": f"/jobs/{job_id}/result",
        },
    }
    return _resp(200, out)
