import argparse
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.contracts import load_contract
from lib.io import canonical, read_jsonl, write_json, write_text
from lib.llm import draft
from lib.paths import CONTRACTS, DATA, RESULTS
from stretch.draft_review import review


# Chỉ gửi trường nghiệp vụ cần cho schema; bỏ customer_id và delivery_note (có thể chứa PII).
SAMPLE_FIELDS = ("order_id", "status", "amount_vnd", "currency", "event_at")
MAX_SAMPLES = 50
FENCE = re.compile(r"\A\s*```(?:ya?ml)?\s*\n(.*?)\n\s*```\s*\Z", re.DOTALL | re.IGNORECASE)


def _samples():
    rows = []
    for raw in read_jsonl(DATA / "integration/order_events.jsonl")[:MAX_SAMPLES]:
        after = raw.get("after") if isinstance(raw, dict) else None
        if isinstance(after, dict):
            rows.append({key: after.get(key) for key in SAMPLE_FIELDS})
    return rows


def _messages(rows):
    instructions = (
        "You draft Open Data Contract Standard (ODCS) v3.2.0 contracts. Reply with YAML only. "
        "Use apiVersion v3.2.0, kind DataContract, id, version, and schema: a list with one object "
        "named orders whose properties list has name, logicalType (string|integer), required, "
        "primaryKey/primaryKeyPosition where relevant, enum as [{value: ...}] for categorical "
        "columns, and classification (public|internal|restricted) for personal data."
    )
    return [{"role": "system", "content": instructions},
            {"role": "user", "content": "Draft the orders contract from these sample rows:\n"
                                        + canonical(rows)}]


def _parse(reply):
    text = reply.strip()
    match = FENCE.match(text)
    if match:
        text = match.group(1)
    try:
        document = yaml.safe_load(text)
        props = document["schema"][0]["properties"]
        if not isinstance(props, list) or not all(isinstance(p, dict) and "name" in p for p in props):
            return None
        return document
    except (yaml.YAMLError, KeyError, IndexError, TypeError):
        return None


def run(out):
    """Nhận thư mục results cần ghi bản nháp, đối chiếu và usage.
    Trả danh sách vấn đề từ bản nháp so với hợp đồng chuẩn.
    Xử lý YAML sai hoặc YAML bọc trong code fence. Mặc định mock.
    Mẫu tối đa 50 lần nhận cho bản nháp mock có 4 sai lệch.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và B-M1 s97.
    """
    out = Path(out)
    reply = draft(_messages(_samples()), out)
    write_text(out / "stretch/draft.odcs.yaml", reply if reply.endswith("\n") else reply + "\n")
    document = _parse(reply)
    if document is None:
        issues = ["INVALID_DRAFT"]
    else:
        try:
            issues = review(document, load_contract(CONTRACTS / "orders.odcs.yaml"),
                            load_contract(CONTRACTS / "customers.odcs.yaml"))
        except (KeyError, IndexError, TypeError, AttributeError):
            issues = ["INVALID_DRAFT"]
    write_json(out / "stretch/draft_review.json", {"issues": issues})
    return issues


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="So bản nháp ODCS với hợp đồng chuẩn")
    parser.add_argument("--out", type=Path, default=RESULTS)
    print("\n".join(run(parser.parse_args().out)))
