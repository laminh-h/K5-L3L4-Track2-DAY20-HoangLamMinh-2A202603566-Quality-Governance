from lib.types import BatchAction, RuleResult, RuleSpec

ACTION_ORDER: dict[str, int] = {"PASS": 0, "WARN": 1, "QUARANTINE": 2, "HOLD": 3}


def summarize_rule(rule: RuleSpec, eligible_count: int, bad_ids: list[str]) -> RuleResult:
    """Nhận đặc tả rule, số đơn vị đủ điều kiện và danh sách ID lỗi có thể lặp.
    Trả RuleResult có ID chuẩn hóa, tỷ lệ đạt, outcome, severity và action.
    Mẫu số 0 cho NO_DATA và tỷ lệ None. Báo lỗi nếu số ID lỗi phân biệt vượt mẫu số.
    Q01 có 2/3 đơn vị lỗi, tỷ lệ đạt là 1/3. Q06 có 1/20 đơn vị lỗi vẫn đạt 0,95.
    """
    unique_bad = sorted(set(bad_ids))
    if eligible_count < 0:
        raise ValueError("Mẫu số không được âm")
    if len(unique_bad) > eligible_count:
        raise ValueError(f"{rule.rule_id}: {len(unique_bad)} ID lỗi vượt mẫu số {eligible_count}")

    if eligible_count == 0:
        action: BatchAction = "WARN" if rule.severity == "WARN" else "HOLD"
        return RuleResult(rule.rule_id, 0, unique_bad, None, "NO_DATA", rule.severity, action)

    good = eligible_count - len(unique_bad)
    pass_rate = good / eligible_count
    passed = good * 100 >= rule.threshold * eligible_count
    outcome = "PASS" if passed else "FAIL"
    action = "PASS" if passed else rule.action
    return RuleResult(rule.rule_id, eligible_count, unique_bad, pass_rate, outcome,
                      rule.severity, action)


def decide_action(results: list[RuleResult]) -> BatchAction:
    """Nhận danh sách RuleResult của cùng lô.
    Trả BatchAction nghiêm trọng nhất theo thứ tự PASS < WARN < QUARANTINE < HOLD.
    Danh sách rỗng trả PASS.
    """
    worst: BatchAction = "PASS"
    for result in results:
        if ACTION_ORDER[result.action] > ACTION_ORDER[worst]:
            worst = result.action
    return worst
