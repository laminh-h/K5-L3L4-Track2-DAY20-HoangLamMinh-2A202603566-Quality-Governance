"""S11: lineage cấp orchestrator. Mô phỏng sự kiện mà provider OpenLineage của Airflow 3 phát ra.

Một DAG run có job tên dag_id, jobType DAG. Mỗi task có job tên "{dag_id}.{task_id}", jobType TASK,
và facet parent trỏ về DAG run (root cũng là DAG run). Nhờ đó Marquez/DataHub nối task với DAG.
Hằng số và hàm kiểm nằm ở stretch/ol_facets.py; runId dùng lib.clock.run_id(batch, job).
"""
from datetime import timedelta

from lib.clock import parse_utc, run_id, utc
from lib.runevent import RUN_SCHEMA
from stretch.ol_facets import JOB_TYPE_SCHEMA, NAMESPACE, PARENT_SCHEMA, PRODUCER


def _job_type(kind: str) -> dict:
    return {"_producer": PRODUCER, "_schemaURL": f"{JOB_TYPE_SCHEMA}#/$defs/JobTypeJobFacet",
            "processingType": "BATCH", "integration": "AIRFLOW", "jobType": kind}


def _parent(dag_id: str, dag_run_id: str) -> dict:
    ref = {"run": {"runId": dag_run_id}, "job": {"namespace": NAMESPACE, "name": dag_id}}
    return {"_producer": PRODUCER, "_schemaURL": f"{PARENT_SCHEMA}#/$defs/ParentRunFacet",
            **ref, "root": ref}


def _datasets(names: list) -> list:
    return [{"namespace": NAMESPACE, "name": name, "facets": {}} for name in names]


def dag_run_events(dag_id: str, logical_date: str, tasks: list, failed_task: str | None = None) -> list:
    """Nhận dag_id, logical_date UTC dạng "...Z", danh sách task theo thứ tự chạy
    [{"task_id", "inputs": [tên dataset], "outputs": [tên dataset]}] và task lỗi (nếu có).
    Trả danh sách RunEvent 2-0-2 theo thứ tự thời gian:
    DAG START, rồi mỗi task START và COMPLETE (task lỗi phát FAIL, các task sau không chạy),
    cuối cùng DAG COMPLETE hoặc FAIL.

    Quy ước:
    - batch = "{dag_id}/{logical_date}"; runId = run_id(batch, tên job).
    - eventTime = logical_date + i giây, i là chỉ số sự kiện trong danh sách (0, 1, 2, ...).
    - job.facets.jobType: processingType "BATCH", integration "AIRFLOW", jobType "DAG" hoặc "TASK".
    - Sự kiện task có run.facets.parent: run.runId và job của DAG, root cũng trỏ về DAG run.
    - Dataset dùng namespace NAMESPACE, facets rỗng. Sự kiện DAG không có inputs/outputs.
    Mọi facet có _producer = PRODUCER và _schemaURL đúng phiên bản. validate_full phải qua.

    Khi bị kẹt, xem docs/STRETCH.md mục S11 và tài liệu Airflow OpenLineage "Job hierarchy".
    """
    start = parse_utc(logical_date)
    batch = f"{dag_id}/{logical_date}"
    dag_run_id = run_id(batch, dag_id)
    events: list = []

    def emit(event_type, job_name, identifier, kind, inputs=(), outputs=(), parent=False):
        run_facets = {"parent": _parent(dag_id, dag_run_id)} if parent else {}
        events.append({
            "eventType": event_type,
            "eventTime": utc(start + timedelta(seconds=len(events))),
            "producer": PRODUCER,
            "schemaURL": RUN_SCHEMA + "#/$defs/RunEvent",
            "run": {"runId": identifier, "facets": run_facets},
            "job": {"namespace": NAMESPACE, "name": job_name, "facets": {"jobType": _job_type(kind)}},
            "inputs": _datasets(inputs), "outputs": _datasets(outputs),
        })

    emit("START", dag_id, dag_run_id, "DAG")
    dag_state = "COMPLETE"
    for task in tasks:
        name = f"{dag_id}.{task['task_id']}"
        identifier = run_id(batch, name)
        io = dict(inputs=task.get("inputs", []), outputs=task.get("outputs", []), parent=True)
        emit("START", name, identifier, "TASK", **io)
        if task["task_id"] == failed_task:
            emit("FAIL", name, identifier, "TASK", **io)
            dag_state = "FAIL"
            break  # task phía sau không chạy
        emit("COMPLETE", name, identifier, "TASK", **io)
    emit(dag_state, dag_id, dag_run_id, "DAG")
    return events


def derive_task_graph(events: list) -> list:
    """Nhận danh sách sự kiện do dag_run_events tạo.
    Chỉ xét sự kiện COMPLETE của task (có facet parent). Một cạnh nối task A → task B khi một output
    của A là input của B và cả hai cùng DAG run. Trả [{"upstream", "downstream", "dataset"}]
    với upstream/downstream là tên job, sắp theo (upstream, downstream, dataset).
    """
    completed = [e for e in events
                 if e["eventType"] == "COMPLETE" and "parent" in e["run"].get("facets", {})]
    edges = set()
    for upstream in completed:
        for downstream in completed:
            if upstream is downstream:
                continue
            if (upstream["run"]["facets"]["parent"]["run"]["runId"]
                    != downstream["run"]["facets"]["parent"]["run"]["runId"]):
                continue
            produced = {o["name"] for o in upstream["outputs"]}
            for item in downstream["inputs"]:
                if item["name"] in produced:
                    edges.add((upstream["job"]["name"], downstream["job"]["name"], item["name"]))
    return [{"upstream": u, "downstream": d, "dataset": ds} for u, d, ds in sorted(edges)]
