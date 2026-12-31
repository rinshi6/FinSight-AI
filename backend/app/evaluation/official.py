"""Official FinQA scores, from the functions of the unchanged official script.

The script prints two totals. This adds the result of each question, which reports need. The
script is downloaded with a checksum. It uses SymPy, which can evaluate text, but it only gives
SymPy names that it made up itself, such as "a0 + a1", and never text from a prediction.
"""

import importlib.util
import json
from collections.abc import Mapping, Sequence
from contextlib import redirect_stdout
from dataclasses import dataclass
from io import StringIO
from pathlib import Path
from types import ModuleType

SCRIPT = "evaluate.py"


@dataclass(frozen=True)
class OfficialResult:
    execution: bool
    program: bool


@dataclass(frozen=True)
class OfficialScore:
    questions: dict[str, OfficialResult]

    @property
    def execution_accuracy(self) -> float:
        return sum(r.execution for r in self.questions.values()) / len(self.questions)

    @property
    def program_accuracy(self) -> float:
        return sum(r.program for r in self.questions.values()) / len(self.questions)


def score(folder: Path, split: str, predictions: Mapping[str, Sequence[str]]) -> OfficialScore:
    """Score programs by FinQA question ID. Each one is a list of tokens ending with "EOF".

    The scores divide by the number of predictions, so the caller must send one for every
    question, also for the failed ones.
    """
    script = _load(folder / SCRIPT)
    records = {
        record["id"]: record
        for record in json.loads((folder / f"{split}.json").read_text(encoding="utf-8"))
    }
    results = {}
    with redirect_stdout(StringIO()):  # it prints a line for every malformed program
        for key, predicted in predictions.items():
            record = records[key]
            gold = script.program_tokenization(record["qa"]["program"])
            expected = record["qa"]["exe_ans"]
            invalid, value = script.eval_program(list(predicted), record["table"])
            same_program = script.equal_program(gold, list(predicted))
            if same_program and value != expected:
                raise ValueError(f"{key}: equal programs with different results")
            results[key] = OfficialResult(not invalid and value == expected, same_program)
    return OfficialScore(results)


def _load(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("finqa_official_evaluator", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
