import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional
import urllib.parse

import requests


def _guess_content_type(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        return "application/pdf"
    return "application/octet-stream"


def _safe_get(d: Dict[str, Any], keys: str) -> Any:
    cur: Any = d
    for k in keys.split("."):
        if not isinstance(cur, dict) or k not in cur:
            return None
        cur = cur[k]
    return cur


def _decode_json_response(resp: requests.Response) -> Dict[str, Any]:
    """
    Decode normal JSON responses and tolerate Lambda/API Gateway style wrappers.
    If the response body is wrapped as {statusCode, body}, parse body when possible.
    """
    data = resp.json()
    if isinstance(data, dict) and "body" in data and isinstance(data["body"], str):
        body = data["body"].strip()
        if body:
            try:
                parsed = json.loads(body)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                pass
    if not isinstance(data, dict):
        raise RuntimeError(f"Expected JSON object, got: {type(data).__name__}")
    return data


def _request_json(method: str, url: str, timeout_s: int, **kwargs: Any) -> Dict[str, Any]:
    try:
        r = requests.request(method, url, timeout=timeout_s, **kwargs)
        r.raise_for_status()
        return _decode_json_response(r)
    except requests.HTTPError as e:
        body = ""
        if e.response is not None:
            try:
                body = e.response.text[:1000]
            except Exception:
                body = ""
        raise RuntimeError(f"{method} {url} failed: {e}. Response: {body}") from e


def resolve_api_base_from_stack(stack_name: str, region: str) -> str:
    cmd = [
        "aws",
        "cloudformation",
        "describe-stacks",
        "--region",
        region,
        "--stack-name",
        stack_name,
        "--query",
        "Stacks[0].Outputs[?OutputKey=='ApiBaseUrl'].OutputValue | [0]",
        "--output",
        "text",
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    except subprocess.CalledProcessError as e:
        stderr = (e.stderr or "").strip()
        stdout = (e.stdout or "").strip()
        raise RuntimeError(
            "Could not resolve ApiBaseUrl from CloudFormation stack. "
            f"aws exited with code {e.returncode}. stdout={stdout!r} stderr={stderr!r}"
        ) from e

    api_base = (result.stdout or "").strip()
    if not api_base or api_base == "None":
        raise RuntimeError(
            f"Stack {stack_name!r} does not have an ApiBaseUrl output. "
            "Check that the deploy succeeded and the template includes Outputs.ApiBaseUrl."
        )
    return api_base.rstrip("/")


def create_job(api_base: str, tenant_id: str, filename: str, content_type: str, timeout_s: int) -> Dict[str, Any]:
    url = f"{api_base.rstrip('/')}/jobs"
    payload = {"tenantId": tenant_id, "filename": filename, "contentType": content_type}
    return _request_json("POST", url, timeout_s, json=payload)


def upload_to_presigned_put(presigned_url: str, file_path: Path, content_type: str, timeout_s: int) -> None:
    with file_path.open("rb") as f:
        r = requests.put(
            presigned_url,
            data=f,
            headers={"Content-Type": content_type},
            timeout=timeout_s,
        )
    if r.status_code not in (200, 201, 204):
        raise RuntimeError(f"Upload failed: HTTP {r.status_code} - {r.text[:500]}")


def start_job(api_base: str, job_id: str, timeout_s: int) -> Dict[str, Any]:
    url = f"{api_base.rstrip('/')}/jobs/{urllib.parse.quote(job_id)}/start"
    r = requests.post(url, timeout=timeout_s)
    r.raise_for_status()
    if not r.content:
        return {"status": "started"}
    try:
        return _decode_json_response(r)
    except Exception:
        return {"status": "started"}


def get_job(api_base: str, job_id: str, timeout_s: int) -> Dict[str, Any]:
    url = f"{api_base.rstrip('/')}/jobs/{urllib.parse.quote(job_id)}"
    return _request_json("GET", url, timeout_s)


def get_result(api_base: str, job_id: str, timeout_s: int) -> Dict[str, Any]:
    url = f"{api_base.rstrip('/')}/jobs/{urllib.parse.quote(job_id)}/result"
    return _request_json("GET", url, timeout_s)


def download_file(url: str, out_path: Path, timeout_s: int) -> None:
    with requests.get(url, stream=True, timeout=timeout_s) as r:
        r.raise_for_status()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)


def poll_until_done(
    api_base: str,
    job_id: str,
    timeout_total_s: int,
    timeout_s: int,
    stalled_timeout_s: int = 300,
    initial_sleep_s: float = 1.0,
    max_sleep_s: float = 20.0,
) -> Dict[str, Any]:
    start = time.time()
    last_change = start
    last_status: Optional[str] = None
    last_updated_at: Optional[str] = None
    sleep_s = initial_sleep_s

    while True:
        job = get_job(api_base, job_id, timeout_s=timeout_s)

        status = (job.get("status") or "").upper()
        progress = job.get("progress") or {}
        parts_done = progress.get("partsDone")
        parts_total = progress.get("partsTotal")
        error_message = job.get("errorMessage")
        updated_at = job.get("updatedAt")

        if status != last_status or updated_at != last_updated_at:
            last_change = time.time()
            last_status = status
            last_updated_at = updated_at

        if parts_done is not None and parts_total is not None:
            print(f"status={status} progress={parts_done}/{parts_total}")
        else:
            print(f"status={status}")

        if status in ("SUCCEEDED", "FAILED"):
            return job
        if error_message:
            # Some workflow failures may not transition status cleanly; surface the error immediately.
            job["status"] = "FAILED"
            return job
        if status == "STARTED" and parts_done == 0 and parts_total == 0 and (time.time() - start) > 120:
            raise RuntimeError(
                f"Job {job_id} appears stuck at STARTED with no progress for over 120s. "
                "Check Step Functions execution history for the failing state."
            )
        if time.time() - last_change > stalled_timeout_s:
            raise RuntimeError(
                f"Job {job_id} appears stalled: status={status}, updatedAt={updated_at}, "
                f"no status/timestamp change for {stalled_timeout_s}s."
            )

        if time.time() - start > timeout_total_s:
            raise TimeoutError(f"Timed out waiting for job {job_id} after {timeout_total_s}s")

        time.sleep(sleep_s)
        sleep_s = min(max_sleep_s, sleep_s * 1.6)


def main() -> None:
    p = argparse.ArgumentParser(description="Submit a PDF to the document parsing service and poll for results.")
    p.add_argument("--api-base", help="API base URL, e.g. https://...execute-api.../prod")
    p.add_argument("--stack-name", default="document-parser-prod", help="CloudFormation stack name to auto-resolve ApiBaseUrl")
    p.add_argument("--region", default="us-west-2", help="AWS region for stack lookup (default: us-west-2)")
    p.add_argument("--pdf", required=True, help="Path to local PDF")
    p.add_argument("--tenant-id", default="t1", help="Tenant ID (default: t1)")
    p.add_argument("--out", default="document.json", help="Where to save output JSON (default: document.json)")
    p.add_argument("--timeout", type=int, default=30, help="HTTP timeout seconds (default: 30)")
    p.add_argument("--poll-timeout", type=int, default=3600, help="Max seconds to poll (default: 3600)")
    p.add_argument(
        "--stalled-timeout",
        type=int,
        default=300,
        help="Fail if status/updatedAt does not change for this many seconds (default: 300)",
    )
    args = p.parse_args()

    pdf_path = Path(args.pdf)
    if not pdf_path.exists():
        print(f"PDF not found: {pdf_path}", file=sys.stderr)
        sys.exit(2)

    content_type = _guess_content_type(pdf_path)

    try:
        api_base = args.api_base.rstrip("/") if args.api_base else resolve_api_base_from_stack(args.stack_name, args.region)
        print(f"Using api_base={api_base}")

        print(f"Creating job for {pdf_path.name} ...")
        job_resp = create_job(api_base, args.tenant_id, pdf_path.name, content_type, timeout_s=args.timeout)

        job_id = job_resp.get("jobId") or _safe_get(job_resp, "job.jobId") or job_resp.get("id")
        upload_url = _safe_get(job_resp, "upload.url") or job_resp.get("uploadUrl") or job_resp.get("url")

        if not job_id or not upload_url:
            raise RuntimeError(f"Unexpected /jobs response: {json.dumps(job_resp, indent=2)}")

        print(f"jobId={job_id}")
        print("Uploading PDF to presigned URL ...")
        upload_to_presigned_put(upload_url, pdf_path, content_type, timeout_s=args.timeout)
        print("Upload OK.")

        print("Starting job ...")
        start_job(api_base, job_id, timeout_s=args.timeout)

        print("Polling for completion ...")
        final_job = poll_until_done(
            api_base,
            job_id,
            timeout_total_s=args.poll_timeout,
            timeout_s=args.timeout,
            stalled_timeout_s=args.stalled_timeout,
            initial_sleep_s=1.5,
            max_sleep_s=20.0,
        )

        status = (final_job.get("status") or "").upper()
        if status == "FAILED":
            print("Job FAILED.")
            print(json.dumps(final_job, indent=2))
            sys.exit(3)

        print("Job SUCCEEDED. Fetching result ...")
        result = get_result(api_base, job_id, timeout_s=args.timeout)

        download_url = result.get("downloadUrl") or _safe_get(result, "result.downloadUrl") or result.get("url")
        out_path = Path(args.out)

        if download_url:
            print(f"Downloading output to {out_path} ...")
            download_file(download_url, out_path, timeout_s=args.timeout)
            print("Done.")
            return

        # Some implementations may return the parsed document inline.
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(f"No downloadUrl found; wrote inline result JSON to {out_path}.")
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
