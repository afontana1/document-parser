import json
import os
import time
from datetime import datetime, timezone

import boto3

s3 = boto3.client("s3")
ddb = boto3.client("dynamodb")
textract = boto3.client("textract")

RAW_BUCKET = os.environ["RAW_BUCKET"]
PARSED_BUCKET = os.environ["PARSED_BUCKET"]
PARSED_FINAL_BUCKET = os.environ["PARSED_FINAL_BUCKET"]
JOBS_TABLE = os.environ["JOBS_TABLE"]
MAX_TEXTRACT_PAGES_PER_PART = int(os.environ.get("MAX_TEXTRACT_PAGES_PER_PART", "2000"))


def utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def ddb_update_status(job_id: str, status: str, **extras):
    expr_names = {"#s": "status"}
    expr_vals = {
        ":s": {"S": status},
        ":u": {"S": utc_iso()},
    }
    update_expr = "SET #s=:s, updatedAt=:u"

    for k, v in extras.items():
        placeholder = f":{k}"
        update_expr += f", {k}={placeholder}"
        if isinstance(v, (int, float)):
            expr_vals[placeholder] = {"N": str(v)}
        else:
            # store JSON/text as string
            expr_vals[placeholder] = {"S": str(v)}

    ddb.update_item(
        TableName=JOBS_TABLE,
        Key={"jobId": {"S": job_id}},
        UpdateExpression=update_expr,
        ExpressionAttributeNames=expr_names,
        ExpressionAttributeValues=expr_vals,
    )

def get_all_blocks(textract_job_id: str):
    blocks = []
    next_token = None
    seen_tokens = set()
    pages = 0
    while True:
        pages += 1
        if pages > MAX_TEXTRACT_PAGES_PER_PART:
            raise RuntimeError(
                f"Exceeded MAX_TEXTRACT_PAGES_PER_PART={MAX_TEXTRACT_PAGES_PER_PART} "
                f"for textract job {textract_job_id}"
            )
        args = {"JobId": textract_job_id}
        if next_token:
            if next_token in seen_tokens:
                raise RuntimeError(
                    f"Detected repeated NextToken while reading textract job {textract_job_id}"
                )
            seen_tokens.add(next_token)
            args["NextToken"] = next_token
        resp = textract.get_document_analysis(**args)
        blocks.extend(resp.get("Blocks", []))
        next_token = resp.get("NextToken")
        if not next_token:
            break
    return blocks


def load_blocks_from_raw_s3(raw_bucket: str, raw_key: str):
    raw_obj = s3.get_object(Bucket=raw_bucket, Key=raw_key)
    payload = json.loads(raw_obj["Body"].read())
    pages = payload.get("pages", [])
    blocks = []
    for page in pages:
        blocks.extend(page.get("Blocks", []))
    return blocks

def build_canonical_document(job_id: str, tenant_id: str, all_parts_blocks):
    # Build a minimal canonical document from Textract LINE blocks.
    pages = []
    page_offset = 0

    for part in sorted(all_parts_blocks, key=lambda p: int(p.get("partIndex", 0))):
        blocks = part.get("blocks", [])
        lines_by_page = {}
        max_page_in_part = 1

        for block in blocks:
            page_no = int(block.get("Page", 1))
            if page_no > max_page_in_part:
                max_page_in_part = page_no

            if block.get("BlockType") != "LINE":
                continue
            text = (block.get("Text") or "").strip()
            if not text:
                continue
            lines_by_page.setdefault(page_no, []).append(text)

        for local_page in sorted(lines_by_page.keys()):
            global_page = page_offset + local_page
            line_texts = lines_by_page[local_page]
            pages.append(
                {
                    "pageNumber": global_page,
                    "partIndex": int(part.get("partIndex", 0)),
                    "partPageNumber": local_page,
                    "lineCount": len(line_texts),
                    "text": "\n".join(line_texts),
                }
            )

        page_offset += max_page_in_part

    return {
        "documentId": f"{tenant_id}:{job_id}",
        "jobId": job_id,
        "tenantId": tenant_id,
        "outputVersion": "1.0",
        "processedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "provenance": [
            {
                "extractor": "TEXTRACT",
                "parts": [
                    {
                        "partIndex": p["partIndex"],
                        "textractJobId": p["textractJobId"],
                        "textractRawBucket": p.get("textractRawBucket"),
                        "textractRawKey": p.get("textractRawKey"),
                    }
                    for p in all_parts_blocks
                ]
            }
        ],
        "pages": pages
    }

def process(job_id: str, tenant_id: str, parts: list, textract_jobs: list):
    try:
        ddb_update_status(job_id, "POSTPROCESSING")

        if not textract_jobs:
            raise RuntimeError("Missing TEXTRACT_JOBS_JSON; cannot postprocess")

        # Ensure stable order by partIndex
        textract_jobs_sorted = sorted(textract_jobs, key=lambda x: int(x.get("partIndex", 0)))

        all_parts_blocks = []
        for r in textract_jobs_sorted:
            tjid = r["textractJobId"]
            part_index = r.get("partIndex")
            raw_bucket = r.get("textractRawBucket")
            raw_key = r.get("textractRawKey")

            if raw_bucket and raw_key:
                print(
                    f"[postprocess] Loading raw textract JSON from s3://{raw_bucket}/{raw_key} "
                    f"for part={part_index}",
                    flush=True,
                )
                blocks = load_blocks_from_raw_s3(raw_bucket, raw_key)
            else:
                print(
                    f"[postprocess] Raw textract JSON missing; fetching from API for part={part_index} job={tjid}",
                    flush=True,
                )
                blocks = get_all_blocks(tjid)

            all_parts_blocks.append(
                {
                    "partIndex": part_index,
                    "textractJobId": tjid,
                    "textractRawBucket": raw_bucket,
                    "textractRawKey": raw_key,
                    "blocks": blocks,
                }
            )
            # Heartbeat so clients can see progress during long postprocessing.
            ddb_update_status(job_id, "POSTPROCESSING")

        doc = build_canonical_document(job_id, tenant_id, all_parts_blocks)

        out_key = f"{tenant_id}/{job_id}/output/document.json"
        print(f"[postprocess] Writing parsed-final document to s3://{PARSED_FINAL_BUCKET}/{out_key}", flush=True)
        s3.put_object(
            Bucket=PARSED_FINAL_BUCKET,
            Key=out_key,
            Body=json.dumps(doc).encode("utf-8"),
            ContentType="application/json"
        )

        # Write output pointer + success (even if SFN also sets it; ensures job record is correct)
        ddb_update_status(job_id, "SUCCEEDED", outputBucket=PARSED_FINAL_BUCKET, outputKey=out_key)
        return {"outputBucket": PARSED_FINAL_BUCKET, "outputKey": out_key, "partsProcessed": len(parts)}

    except Exception as e:
        # Keep error message compact but helpful
        print(f"[postprocess] ERROR: {type(e).__name__}: {e}", flush=True)
        msg = f"{type(e).__name__}: {e}"
        ddb_update_status(job_id, "FAILED", errorMessage=msg)
        raise

def handler(event, context):
    job_id = event["jobId"]
    tenant_id = event["tenantId"]
    parts = event.get("parts", [])
    textract_jobs = event.get("textractJobs", [])
    return process(job_id, tenant_id, parts, textract_jobs)

if __name__ == "__main__":
    # Backward-compatible local/CLI mode.
    env_job_id = os.environ["JOB_ID"]
    env_tenant_id = os.environ["TENANT_ID"]
    env_parts = json.loads(os.environ.get("PARTS_JSON", "[]"))
    env_textract_jobs = json.loads(os.environ.get("TEXTRACT_JOBS_JSON", "[]"))
    process(env_job_id, env_tenant_id, env_parts, env_textract_jobs)
