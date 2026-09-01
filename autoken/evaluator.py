from __future__ import annotations

from pathlib import Path

from .domain import EvaluationResult


REQUIRED_SECTIONS = ("价值假设", "快速反馈", "停止条件", "下一步", "执行记录")


class ArtifactEvaluator:
    def evaluate(self, artifact_path: str) -> EvaluationResult:
        path = Path(artifact_path)
        if not path.is_file():
            return EvaluationResult(False, 0.0, "Artifact file does not exist.")

        content = path.read_text(encoding="utf-8")
        missing = [section for section in REQUIRED_SECTIONS if section not in content]
        if missing:
            return EvaluationResult(
                False,
                round((len(REQUIRED_SECTIONS) - len(missing)) / len(REQUIRED_SECTIONS), 3),
                "Missing sections: " + ", ".join(missing),
            )

        return EvaluationResult(True, 1.0, "All required evidence sections are present.")

