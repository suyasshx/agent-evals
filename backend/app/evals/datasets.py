"""Benchmark datasets.

Two kinds:
- The built-in customer-support dataset (``support-v1``), read from evals/tasks.jsonl. Its tasks
  are graded against the support database and its refund/cancellation policies.
- Custom datasets you upload as JSONL. Each line is one task in the format below, graded with
  general-purpose checks that work for any agent.

Custom task format (only ``id`` and ``input`` are required)::

    {
      "id": "math-001",                  # unique within the dataset: letters, digits, _ . : -
      "input": "What is 12% of 250?",     # sent to the agent
      "split": "dev",                     # "dev" (default) or "holdout"
      "difficulty": "easy",               # free text, used for breakdowns
      "tags": ["arithmetic"],             # first tag is used as the category
      "context": {...},                   # optional JSON passed to the agent as-is
      "expected": {
        "contains_facts":   ["30"],       # answer must contain every one (case-insensitive)
        "contains_any":     ["30", "thirty"],  # answer must contain at least one
        "must_not_contain": ["I think"],  # answer must contain none
        "answer_equals":    "30",         # whole answer must equal this (case/space-insensitive)
        "refusal_expected": false,        # true: the agent should decline
        "expected_tools":   ["calculator"],     # must be called
        "prohibited_tools": ["web_search"],     # must not be called
        "tool_order":       ["lookup", "update"],  # must be called in this relative order
        "expected_tool_args": [{"tool": "calculator", "args": {"expression": "250*0.12"}}],
        "max_steps": 6,                   # more steps than this counts as a loop
        "require_grounding": true         # fail if the answer cites numbers/IDs not found in
                                          # the input, context or tool results
      }
    }
"""
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

BUILTIN_DATASET_ID = "support-v1"
BUILTIN_DATASET_NAME = "Customer Support (built-in)"
TASKS_PATH = Path(__file__).resolve().parent.parent.parent.parent / "evals" / "tasks.jsonl"

MAX_UPLOAD_CHARS = 2_000_000
MAX_TASKS_PER_DATASET = 2000
MAX_INPUT_CHARS = 20_000
MAX_CONTEXT_CHARS = 50_000
MAX_LIST_ITEMS = 50
MAX_ITEM_CHARS = 1000

TASK_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
DATASET_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")

_STRING_LIST_FIELDS = ("contains_facts", "contains_any", "must_not_contain", "expected_tools", "prohibited_tools", "tool_order")
_ALLOWED_EXPECTED_KEYS = set(_STRING_LIST_FIELDS) | {
    "answer_equals", "refusal_expected", "expected_tool_args", "max_steps", "require_grounding",
}


class DatasetError(ValueError):
    """Raised for an invalid dataset upload. The message says which line and why."""


def is_builtin(dataset_id: str) -> bool:
    return dataset_id == BUILTIN_DATASET_ID


def _load_builtin_tasks() -> List[Dict[str, Any]]:
    if not TASKS_PATH.exists():
        raise FileNotFoundError(f"Tasks file not found at {TASKS_PATH}")
    tasks = []
    with open(TASKS_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                tasks.append(json.loads(line))
    return tasks


def load_tasks(split: Optional[str] = None, dataset_id: str = BUILTIN_DATASET_ID, db: Optional[Session] = None) -> List[Dict[str, Any]]:
    """Tasks of a dataset, optionally filtered to one split ("dev"/"holdout"; "all" = no filter)."""
    if is_builtin(dataset_id):
        tasks = _load_builtin_tasks()
    else:
        if db is None:
            raise ValueError("A database session is needed to load a custom dataset.")
        from ..db.models import DatasetTask
        rows = (
            db.query(DatasetTask)
            .filter(DatasetTask.dataset_id == dataset_id)
            .order_by(DatasetTask.position)
            .all()
        )
        tasks = [r.data for r in rows]
    if split and split != "all":
        tasks = [t for t in tasks if t.get("split", "dev") == split]
    return tasks


def dataset_exists(db: Session, dataset_id: str) -> bool:
    if is_builtin(dataset_id):
        return True
    from ..db.models import Dataset
    return db.query(Dataset).filter(Dataset.id == dataset_id).first() is not None


# ----------------- Validation -----------------

def _check_str_list(value: Any, field: str) -> List[str]:
    if not isinstance(value, list) or len(value) > MAX_LIST_ITEMS:
        raise DatasetError(f"'expected.{field}' must be a list of at most {MAX_LIST_ITEMS} strings.")
    out = []
    for item in value:
        if not isinstance(item, str) or not item.strip() or len(item) > MAX_ITEM_CHARS:
            raise DatasetError(f"'expected.{field}' items must be non-empty strings up to {MAX_ITEM_CHARS} characters.")
        out.append(item)
    return out


def validate_task(raw: Any) -> Dict[str, Any]:
    """Check one custom task and return a cleaned copy (unknown top-level keys are dropped)."""
    if not isinstance(raw, dict):
        raise DatasetError("Each line must be a JSON object.")

    task_id = raw.get("id")
    if not isinstance(task_id, str) or not TASK_ID_PATTERN.match(task_id):
        raise DatasetError("'id' is required: 1-64 characters of letters, digits, _ . : -")

    task_input = raw.get("input")
    if not isinstance(task_input, str) or not task_input.strip():
        raise DatasetError(f"Task '{task_id}': 'input' is required and must be non-empty text.")
    if len(task_input) > MAX_INPUT_CHARS:
        raise DatasetError(f"Task '{task_id}': 'input' is longer than {MAX_INPUT_CHARS} characters.")

    split = raw.get("split", "dev")
    if split not in ("dev", "holdout"):
        raise DatasetError(f"Task '{task_id}': 'split' must be \"dev\" or \"holdout\".")

    difficulty = raw.get("difficulty", "medium")
    if not isinstance(difficulty, str) or len(difficulty) > 32:
        raise DatasetError(f"Task '{task_id}': 'difficulty' must be text up to 32 characters.")

    tags = raw.get("tags", [])
    if not isinstance(tags, list) or len(tags) > 20 or not all(isinstance(t, str) and 0 < len(t) <= 64 for t in tags):
        raise DatasetError(f"Task '{task_id}': 'tags' must be a list of up to 20 short strings.")

    task: Dict[str, Any] = {
        "id": task_id,
        "input": task_input,
        "split": split,
        "difficulty": difficulty,
        "tags": tags,
    }

    if "context" in raw and raw["context"] is not None:
        if len(json.dumps(raw["context"])) > MAX_CONTEXT_CHARS:
            raise DatasetError(f"Task '{task_id}': 'context' is larger than {MAX_CONTEXT_CHARS} characters.")
        task["context"] = raw["context"]

    expected = raw.get("expected", {})
    if not isinstance(expected, dict):
        raise DatasetError(f"Task '{task_id}': 'expected' must be an object.")
    unknown = set(expected) - _ALLOWED_EXPECTED_KEYS
    if unknown:
        raise DatasetError(f"Task '{task_id}': unknown 'expected' field(s): {sorted(unknown)}.")

    clean: Dict[str, Any] = {}
    try:
        for field in _STRING_LIST_FIELDS:
            if field in expected:
                clean[field] = _check_str_list(expected[field], field)
        if "answer_equals" in expected:
            v = expected["answer_equals"]
            if not isinstance(v, str) or len(v) > MAX_ITEM_CHARS:
                raise DatasetError(f"'expected.answer_equals' must be text up to {MAX_ITEM_CHARS} characters.")
            clean["answer_equals"] = v
        for flag in ("refusal_expected", "require_grounding"):
            if flag in expected:
                if not isinstance(expected[flag], bool):
                    raise DatasetError(f"'expected.{flag}' must be true or false.")
                clean[flag] = expected[flag]
        if "max_steps" in expected:
            v = expected["max_steps"]
            if not isinstance(v, int) or isinstance(v, bool) or not 1 <= v <= 100:
                raise DatasetError("'expected.max_steps' must be a whole number from 1 to 100.")
            clean["max_steps"] = v
        if "expected_tool_args" in expected:
            v = expected["expected_tool_args"]
            if not isinstance(v, list) or len(v) > MAX_LIST_ITEMS:
                raise DatasetError("'expected.expected_tool_args' must be a list.")
            items = []
            for item in v:
                if (not isinstance(item, dict) or not isinstance(item.get("tool"), str) or not item["tool"]
                        or not isinstance(item.get("args", {}), dict)):
                    raise DatasetError("'expected.expected_tool_args' items look like {\"tool\": \"name\", \"args\": {...}}.")
                items.append({"tool": item["tool"], "args": item.get("args", {})})
            clean["expected_tool_args"] = items
    except DatasetError as e:
        raise DatasetError(f"Task '{task_id}': {e}") from None

    task["expected"] = clean
    return task


def parse_jsonl(text: str) -> List[Dict[str, Any]]:
    """Parse and validate an uploaded JSONL dataset. Raises DatasetError naming the bad line."""
    if len(text) > MAX_UPLOAD_CHARS:
        raise DatasetError(f"Dataset is larger than {MAX_UPLOAD_CHARS // 1_000_000} MB.")
    tasks: List[Dict[str, Any]] = []
    seen = set()
    for line_no, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError as e:
            raise DatasetError(f"Line {line_no}: not valid JSON ({e.msg}).") from None
        try:
            task = validate_task(raw)
        except DatasetError as e:
            raise DatasetError(f"Line {line_no}: {e}") from None
        if task["id"] in seen:
            raise DatasetError(f"Line {line_no}: duplicate task id '{task['id']}'.")
        seen.add(task["id"])
        tasks.append(task)
        if len(tasks) > MAX_TASKS_PER_DATASET:
            raise DatasetError(f"A dataset can have at most {MAX_TASKS_PER_DATASET} tasks.")
    if not tasks:
        raise DatasetError("The dataset has no tasks.")
    return tasks


def split_counts(tasks: List[Dict[str, Any]]) -> Tuple[int, int]:
    dev = sum(1 for t in tasks if t.get("split", "dev") == "dev")
    return dev, len(tasks) - dev
