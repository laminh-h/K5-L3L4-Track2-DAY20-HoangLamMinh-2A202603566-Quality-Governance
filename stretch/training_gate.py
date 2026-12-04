from collections import defaultdict

from lib.clock import parse_utc


def check_training(rows):
    """Nhận các hàng kèm order_id, feature_id, split và hai mốc UTC.
    Trả {"decision": "HOLD" hoặc "PASS", "future_features": [feature_id, đã sắp xếp],
    "overlap_orders": [order_id, đã sắp xếp]}.
    Feature đúng mốc dự báo được chấp nhận. Một đơn có thể có nhiều hàng trong cùng split.
    Một đơn xuất hiện ở 2 split dẫn đến HOLD.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch8 s83–s92.
    """
    future, splits = set(), defaultdict(set)
    for row in rows:
        if parse_utc(row["available_at"]) > parse_utc(row["prediction_at"]):
            future.add(row["feature_id"])
        splits[row["order_id"]].add(row["split"])
    overlap = sorted(order for order, names in splits.items() if len(names) > 1)
    future_ids = sorted(future)
    decision = "HOLD" if future_ids or overlap else "PASS"
    return {"decision": decision, "future_features": future_ids, "overlap_orders": overlap}
