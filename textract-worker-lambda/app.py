import json
import os
import time

import boto3


textract = boto3.client("textract")
s3 = boto3.client("s3")

FEATURE_TYPES = [f.strip() for f in os.environ.get("FEATURE_TYPES", "TABLES,FORMS").split(",") if f.strip()]
INITIAL_WAIT_SECONDS = int(os.environ.get("INITIAL_WAIT_SECONDS", "10"))
WAIT_SECONDS_LOW = int(os.environ.get("WAIT_SECONDS_LOW", "30"))
WAIT_SECONDS_HIGH = int(os.environ.get("WAIT_SECONDS_HIGH", "60"))
LOW_BACKOFF_POLLS = int(os.environ.get("LOW_BACKOFF_POLLS", "6"))
MAX_POLLS = int(os.environ.get("MAX_POLLS", "40"))
PARSED_BUCKET = os.environ["PARSED_BUCKET"]


def _wait_seconds(poll_count: int) -> int:
    if poll_count <= LOW_BACKOFF_POLLS:
        return WAIT_SECONDS_LOW
    return WAIT_SECONDS_HIGH


def _collect_and_dump_raw(job_id: str, tenant_id: str, part_index: int, textract_job_id: str, first_page: dict) -> tuple[str, str]:
    pages = [first_page]
    next_token = first_page.get("NextToken")
    while next_token:
        resp = textract.get_document_analysis(JobId=textract_job_id, NextToken=next_token)
        pages.append(resp)
        next_token = resp.get("NextToken")

    raw_key = f"{tenant_id}/{job_id}/textract/part-{part_index:04d}.json"
    payload = {
        "jobId": job_id,
        "tenantId": tenant_id,
        "partIndex": part_index,
        "textractJobId": textract_job_id,
        "source": "textract:get_document_analysis",
        "pages": pages,
    }
    s3.put_object(
        Bucket=PARSED_BUCKET,
        Key=raw_key,
        Body=json.dumps(payload).encode("utf-8"),
        ContentType="application/json",
    )
    return PARSED_BUCKET, raw_key


def handler(event, context):
    workflow_job_id = event["jobId"]
    tenant_id = event["tenantId"]
    part = event["part"]
    bucket = part["bucket"]
    key = part["key"]
    part_index = int(part["partIndex"])

    start_resp = textract.start_document_analysis(
        DocumentLocation={"S3Object": {"Bucket": bucket, "Name": key}},
        FeatureTypes=FEATURE_TYPES,
    )
    textract_job_id = start_resp["JobId"]

    time.sleep(INITIAL_WAIT_SECONDS)

    poll_count = 0
    while poll_count < MAX_POLLS:
        poll_count += 1
        poll_resp = textract.get_document_analysis(JobId=textract_job_id)
        status = poll_resp["JobStatus"]
        if status == "SUCCEEDED":
            raw_bucket, raw_key = _collect_and_dump_raw(
                workflow_job_id, tenant_id, part_index, textract_job_id, poll_resp
            )
            return {
                "partIndex": part_index,
                "bucket": bucket,
                "key": key,
                "textractJobId": textract_job_id,
                "textractRawBucket": raw_bucket,
                "textractRawKey": raw_key,
            }
        if status == "FAILED":
            raise RuntimeError(f"Textract failed for part {part_index} ({bucket}/{key}), job {textract_job_id}")

        time.sleep(_wait_seconds(poll_count))

    raise TimeoutError(
        f"Textract polling timed out for part {part_index} ({bucket}/{key}), job {textract_job_id}"
    )
