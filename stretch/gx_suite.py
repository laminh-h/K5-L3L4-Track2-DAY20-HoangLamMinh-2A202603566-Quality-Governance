from lib.db import STATUSES


def _frame(rows):
    import pandas as pd

    records = []
    for row in rows:
        amount = row.get("amount_vnd")
        integer = type(amount) is int  # giữ kiểu gốc như cờ amount_is_integer của scope
        records.append({
            "order_id": row.get("order_id"),
            "source_seq": row.get("source_seq"),
            "customer_id": row.get("customer_id"),
            "status": row.get("status"),
            "amount_is_integer": integer,
            "amount_vnd": amount if integer else None,
        })
    columns = ["order_id", "source_seq", "customer_id", "status", "amount_is_integer", "amount_vnd"]
    frame = pd.DataFrame.from_records(records, columns=columns)
    return frame.astype({"amount_vnd": "Int64"}) if len(frame) else frame


def check(rows):
    """Nhận các hàng mẫu trong phạm vi Q03–Q05.
    Trả success boolean của GX Checkpoint.
    Xét cả số tiền sai kiểu và khóa ghép.
    Hai hàng trùng một khóa tạo 1 nhóm lỗi.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch3 s20–s31.
    """
    import great_expectations as gx
    import great_expectations.expectations as gxe

    context = gx.get_context(mode="ephemeral")
    source = context.data_sources.add_pandas("orders_scope")
    asset = source.add_dataframe_asset("receipts")
    batch = asset.add_batch_definition_whole_dataframe("whole_batch")

    suite = context.suites.add(gx.ExpectationSuite(name="q03_q05"))
    # Q03 completeness: customer_id không NULL và không chỉ gồm ký tự trắng.
    suite.add_expectation(gxe.ExpectColumnValuesToNotBeNull(column="customer_id"))
    suite.add_expectation(gxe.ExpectColumnValuesToNotMatchRegex(column="customer_id", regex=r"^\s*$"))
    # Q04 validity: kiểu gốc là số nguyên, không âm, trạng thái trong miền.
    suite.add_expectation(gxe.ExpectColumnValuesToBeInSet(column="amount_is_integer", value_set=[True]))
    suite.add_expectation(gxe.ExpectColumnValuesToNotBeNull(column="amount_vnd"))
    suite.add_expectation(gxe.ExpectColumnValuesToBeBetween(column="amount_vnd", min_value=0))
    suite.add_expectation(gxe.ExpectColumnValuesToNotBeNull(column="status"))
    suite.add_expectation(gxe.ExpectColumnValuesToBeInSet(column="status", value_set=list(STATUSES)))
    # Q05 uniqueness: khóa ghép (order_id, source_seq).
    suite.add_expectation(gxe.ExpectCompoundColumnsToBeUnique(column_list=["order_id", "source_seq"]))

    validation = context.validation_definitions.add(
        gx.ValidationDefinition(name="q03_q05_receipts", data=batch, suite=suite))
    checkpoint = context.checkpoints.add(
        gx.Checkpoint(name="q03_q05_checkpoint", validation_definitions=[validation]))
    result = checkpoint.run(batch_parameters={"dataframe": _frame(rows)})
    return bool(result.success)
