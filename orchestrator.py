"""
Master orchestrator — coordinates the four pipeline agents in sequence,
passing the output folder of each stage as the input to the next.
"""

import asyncio
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from agents.agent_ocr import OCRAgent
from agents.agent_translate import TranslateAgent
from agents.agent_loinc import LOINCAgent
from agents.agent_omop import OMOPAgent

_PROJECT_ROOT = Path(__file__).resolve().parent
_DATA_DIR     = _PROJECT_ROOT / "data" / "pipeline"

# ── Default folders (mirror your existing config) ────────────────────────────
STAGE_DEFAULTS = {
    1: {
        "input":  str(_DATA_DIR / "pdf-extraction" / "input"),
        "output": str(_DATA_DIR / "pdf-extraction" / "output"),
    },
    2: {
        "input":  str(_DATA_DIR / "translate" / "input"),
        "output": str(_DATA_DIR / "translate" / "output"),
    },
    3: {
        "input":  str(_DATA_DIR / "loinc-mapping" / "input"),
        "output": str(_DATA_DIR / "loinc-mapping" / "output"),
    },
    4: {
        "input":  str(_DATA_DIR / "loinc-mapping" / "output"),
        "output": str(_DATA_DIR / "loinc-to-omop" / "output"),
    },
}

STAGE_NAMES = {
    1: "OCR (PDF → CSV)",
    2: "Translate (MK → EN)",
    3: "LOINC mapping",
    4: "OMOP write",
}


@dataclass
class StageResult:
    stage: int
    name: str
    status: str = "pending"       # pending | running | done | error
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    details: dict = field(default_factory=dict)
    error: Optional[str] = None

    @property
    def elapsed(self) -> Optional[float]:
        if self.started_at and self.finished_at:
            return round(self.finished_at - self.started_at, 2)
        return None

    def to_dict(self) -> dict:
        return {
            "stage": self.stage,
            "name": self.name,
            "status": self.status,
            "elapsed_s": self.elapsed,
            "details": self.details,
            "error": self.error,
        }


class Orchestrator:
    def __init__(self):
        self._results: dict[int, StageResult] = {
            i: StageResult(stage=i, name=STAGE_NAMES[i]) for i in range(1, 5)
        }
        # Agents are lazy-loaded to avoid loading heavy ML models at startup
        self._agents: dict[int, object] = {}

    # ── Agent factory ─────────────────────────────────────────────────────────

    def _get_agent(self, stage: int):
        if stage not in self._agents:
            if stage == 1:
                self._agents[1] = OCRAgent()
            elif stage == 2:
                self._agents[2] = TranslateAgent()
            elif stage == 3:
                self._agents[3] = LOINCAgent()
            elif stage == 4:
                self._agents[4] = OMOPAgent()
        return self._agents[stage]

    # ── Single stage ──────────────────────────────────────────────────────────

    async def run_stage(
        self,
        stage: int,
        input_folder: Optional[str] = None,
        output_folder: Optional[str] = None,
    ) -> dict:
        defaults = STAGE_DEFAULTS[stage]
        inp = input_folder or defaults["input"]
        out = output_folder or defaults["output"]

        r = self._results[stage]
        r.status = "running"
        r.started_at = time.time()
        r.error = None
        r.details = {}

        try:
            agent = self._get_agent(stage)
            # Agents expose a synchronous `run(input_folder, output_folder)` that
            # returns a details dict; we run it in a thread so the event loop
            # stays free for the MCP server.
            details = await asyncio.to_thread(agent.run, inp, out)
            r.details = details or {}
            r.status = "done"
        except Exception as e:
            r.status = "error"
            r.error = str(e)
        finally:
            r.finished_at = time.time()

        return r.to_dict()

    # ── Full pipeline ─────────────────────────────────────────────────────────

    async def run_pipeline(
        self,
        input_folder: str,
        skip_to_stage: int = 1,
    ) -> dict:
        """
        Run stages sequentially. The output folder of stage N feeds into
        stage N+1 automatically (using defaults for intermediate stages).
        """
        summary = {}

        # Override stage 1 input with the caller-supplied folder
        overrides: dict[int, dict] = {
            1: {"input": input_folder, "output": STAGE_DEFAULTS[1]["output"]},
        }

        for stage in range(skip_to_stage, 5):
            o = overrides.get(stage, {})
            result = await self.run_stage(
                stage,
                input_folder=o.get("input"),
                output_folder=o.get("output"),
            )
            summary[f"stage_{stage}"] = result

            if result["status"] == "error":
                summary["pipeline_status"] = "failed"
                summary["failed_at_stage"] = stage
                return summary

        summary["pipeline_status"] = "completed"
        return summary

    # ── Status snapshot ───────────────────────────────────────────────────────

    def get_status(self) -> dict:
        return {f"stage_{i}": r.to_dict() for i, r in self._results.items()}
