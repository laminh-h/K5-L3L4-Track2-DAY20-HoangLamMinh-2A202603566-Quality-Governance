import statistics


def _unit(prop: dict):
    for item in prop.get("customProperties") or []:
        if item.get("property") == "unit":
            return item.get("value")
    return None


def classify_unit_change(base_props: list, candidate_props: list) -> list:
    """Nhận danh sách property ODCS của bản base và candidate.
    Đơn vị nằm trong customProperties với property == "unit" (ODCS 3.x không có trường unit cho cột).
    Trả [{"column", "from", "to", "change": "major"}] cho mỗi cột có mặt ở cả hai bản mà đơn vị khác nhau,
    sắp theo tên cột. Kiểu dữ liệu giữ nguyên vẫn là major vì ý nghĩa giá trị đổi (km → m).

    Khi bị kẹt, xem Track 5 Ngày 4, tình huống km → m.
    """
    old = {prop["name"]: _unit(prop) for prop in base_props}
    new = {prop["name"]: _unit(prop) for prop in candidate_props}
    return [{"column": name, "from": old[name], "to": new[name], "change": "major"}
            for name in sorted(old.keys() & new.keys()) if old[name] != new[name]]


def unit_drift_check(baseline: list, observed: list, low: float = 0.5, high: float = 2.0) -> dict:
    """So trung vị quan sát với trung vị nền của cùng cột.
    Trả {"median_ratio": float làm tròn 3 chữ số hoặc None, "action": "PASS" | "BLOCK" | "NO_DATA"}.
    Danh sách rỗng hoặc trung vị nền bằng 0 cho NO_DATA. Tỷ lệ ngoài [low, high] cho BLOCK.
    """
    if not baseline or not observed:
        return {"median_ratio": None, "action": "NO_DATA"}
    base_median = statistics.median(baseline)
    if base_median == 0:
        return {"median_ratio": None, "action": "NO_DATA"}
    ratio = statistics.median(observed) / base_median
    action = "PASS" if low <= ratio <= high else "BLOCK"
    return {"median_ratio": round(ratio, 3), "action": action}
