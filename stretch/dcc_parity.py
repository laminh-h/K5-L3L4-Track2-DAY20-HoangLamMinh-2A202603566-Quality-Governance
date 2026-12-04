import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import duckdb
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.harness import ci_matrix
from lib.io import read_jsonl, read_yaml, write_json
from lib.paths import CONTRACTS, FIXTURES, RESULTS, ROOT, SCHEMAS


def run(out):
    """Nhận thư mục đích cho JUnit và JSON parity.
    Trả danh sách kết quả DCC và core theo ca, đồng thời ghi out/dcc_parity.json dạng
    {"cases": [{"case", "core", "breaking_exit", "ci_exit", ...}], "explanation": "..."}.
    Báo lỗi rõ nếu thiếu CLI. Ghi kết quả CLI kể cả khi phát hiện breaking.
    Ghi 3 ca đối chiếu cho 1 minor và 2 major.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch4 s38–s44.
    """
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    command = _dcc_command()
    base = CONTRACTS / "orders.odcs.yaml"
    rows = FIXTURES / "cp3/orders_v2.jsonl"
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        core = ci_matrix(work / "core")
        database = _lab_database(work / "lab.duckdb", rows)
        cases = []
        for case, candidate in CASES:
            proposed = FIXTURES / f"cp3/{candidate}.odcs.yaml"
            # breaking so hai tệp gốc; ci dùng bản sao trỏ server lab tới DuckDB tạm.
            breaking = _run(command + ["breaking", str(base), str(proposed)])
            (out / f"dcc_{case}.breaking.txt").write_text(breaking.stdout + breaking.stderr,
                                                          encoding="utf-8")
            server_copy = _with_database(proposed, database, work / f"{case}.odcs.yaml")
            junit = out / f"dcc_{case}.xml"
            ci = _run(command + ["ci", str(server_copy), "--server", "lab",
                                 "--output", str(junit), "--output-format", "junit"])
            result = core[case]
            cases.append({
                "case": case, "candidate": candidate,
                "core": result.decision, "core_reason": result.reason,
                "breaking_exit": breaking.returncode, "ci_exit": ci.returncode,
                "junit": junit.name, "agrees_with_core": (ci.returncode == 0) == (result.decision == "PASS"),
            })
    write_json(out / "dcc_parity.json", {"cases": cases, "explanation": EXPLANATION})
    return cases


CASES = (("minor_rename", "minor_rename"), ("major_unapproved", "major"), ("major_approved", "major"))

EXPLANATION = (
    "datacontract-cli so cấu trúc hai hợp đồng (breaking) và kiểm dữ liệu trên server theo schema (ci). "
    "Nó không biết registry phê duyệt, ownership hay migration của lab. Vì vậy major_unapproved và "
    "major_approved dùng cùng tệp candidate nên DCC cho cùng kết quả, còn cổng core tách hai ca bằng "
    "phê duyệt gắn SHA-256 của candidate. minor_rename cũng qua ci vì dữ liệu khớp schema mới; core chặn "
    "vì đổi tên là breaking mà version chỉ tăng minor. Mã thoát của breaking phản ánh mức thay đổi theo "
    "quy tắc riêng của DCC, không phải quyết định phát hành. DCC là bằng chứng bổ sung, không thay cổng core."
)


def _dcc_command():
    found = shutil.which("datacontract")
    if found:
        return [found]
    uv = shutil.which("uv") or shutil.which("uv", path=str(Path(sys.executable).parent))
    if not uv:
        raise RuntimeError("Thiếu datacontract-cli: cài uv rồi chạy lại, xem docs/STRETCH.md mục S2")
    return [uv, "tool", "run", "--python", "3.12", "--from", "datacontract-cli[duckdb]==1.2.12",
            "datacontract"]


def _run(command):
    env = os.environ | {"PYTHONUTF8": "1", "NO_COLOR": "1", "COLUMNS": "200"}
    return subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT, timeout=600)


def _lab_database(path, rows):
    con = duckdb.connect(str(path), config={"storage_compatibility_version": "v1.4.0"})
    try:
        con.execute("CREATE TABLE orders AS SELECT * FROM read_json_auto(?)", [str(rows)])
    finally:
        con.close()
    return path


def _with_database(contract, database, target):
    document = read_yaml(contract)
    for server in document.get("servers", []):
        if server.get("server") == "lab":
            server["database"] = Path(database).as_posix()
    target.write_text(yaml.safe_dump(document, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Chạy so chéo datacontract-cli")
    parser.add_argument("--out", type=Path, default=RESULTS / "stretch")
    run(parser.parse_args().out)
