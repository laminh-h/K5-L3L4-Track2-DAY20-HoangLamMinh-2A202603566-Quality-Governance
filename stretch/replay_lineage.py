import argparse
import os
import sys
from pathlib import Path
from urllib.parse import quote, urlsplit
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.io import canonical, read_jsonl, write_json
from lib.paths import RESULTS
from lib.runevent import NAMESPACE, validate


def replay(events, url, out):
    """Nhận đường dẫn JSONL, địa chỉ API và tệp JSON kết quả.
    Trả danh sách mã HTTP đã nhận (theo thứ tự event) và ghi kèm danh sách job vào tệp out.
    Xác thực schema mỗi event trước khi gửi. Phân biệt lỗi HTTP với mã 200 hoặc 201.
    Ca full gửi 8 event. Run A nhận 8 mã HTTP 201.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch7 s75–s82.
    """
    host = urlsplit(url).hostname
    if host not in {"127.0.0.1", "localhost", "::1", "api"}:
        raise ValueError("Chỉ phát lại vào Marquez cục bộ của lab")
    records = read_jsonl(events)
    for event in records:  # kiểm hết trước khi gửi để không ghi nửa chừng
        validate(event)
    codes, runs = [], []
    for event in records:
        request = Request(url, data=canonical(event).encode("utf-8"), method="POST",
                          headers={"Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=30) as response:
                status = response.status
        except HTTPError as error:
            raise RuntimeError(f"Marquez trả HTTP {error.code} cho run {event['run']['runId']}") from error
        if status not in (200, 201):
            raise RuntimeError(f"Mã HTTP ngoài dự kiến: {status}")
        codes.append(status)
        runs.append({"job": event["job"]["name"], "runId": event["run"]["runId"],
                     "eventType": event["eventType"], "http": status})

    base = url.split("/api/v1/", 1)[0]
    with urlopen(f"{base}/api/v1/namespaces/{quote(NAMESPACE, safe='')}/jobs", timeout=30) as response:
        jobs = json.load(response).get("jobs", [])
    write_json(out, {
        "events": runs,
        "jobs": sorted(({"name": job.get("name"),
                         "latestRunId": (job.get("latestRun") or {}).get("id")} for job in jobs),
                       key=lambda job: job["name"] or ""),
    })
    return codes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Phát lại RunEvent vào Marquez")
    parser.add_argument("--events", type=Path, default=RESULTS / "lineage/full/events.jsonl")
    port = int(os.environ.get("LAB_PORT_BASE", 29200)) + 1
    parser.add_argument("--url", default=f"http://127.0.0.1:{port}/api/v1/lineage")
    parser.add_argument("--out", type=Path, default=RESULTS / "stretch/marquez_jobs.json")
    args = parser.parse_args()
    replay(args.events, args.url, args.out)
