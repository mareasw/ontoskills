# benchmark/tests/test_task_eval_protocol.py
"""Guard the frozen task-level skill evaluation task list."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TASK_LIST = ROOT / "benchmark" / "skills" / "task_eval_tasks.json"


def test_frozen_task_list_matches_hash_and_protocol():
    data = json.loads(TASK_LIST.read_text(encoding="utf-8"))
    task_ids = data["task_ids"]

    assert data["task_count"] == len(task_ids) == 30
    assert len(set(task_ids)) == len(task_ids)
    assert [task["task_id"] for task in data["tasks"]] == task_ids
    digest = hashlib.sha256("\n".join(sorted(task_ids)).encode()).hexdigest()
    assert digest == data["sha256_of_sorted_task_ids_newline_joined"]
    assert data["model"] == "cascade/default"
    assert data["cascade_upstream_model"] == "opencode-go/deepseek-v4.1-flash"
    assert data["cascade_base_url"] == "http://100.64.236.108:8090/v1"
    assert data["engine"] == "opencode"
    assert data["engine_cli_version"] == "2.5.1"
    assert len(data["ontomcp_binary_sha256"]) == 64
    assert all(c in "0123456789abcdef" for c in data["ontomcp_binary_sha256"])
    assert data["protocol"] == "benchmark/skills/TASK_EVAL.md"
    assert (ROOT / data["protocol"]).is_file()
