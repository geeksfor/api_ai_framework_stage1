from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

import yaml

from ai_api_framework.core.context.context_manager import ContextManager
from ai_api_framework.core.evidence.evidence_writer import EvidenceWriter
from ai_api_framework.stage3.models import FlowCase, FlowExecutionResult
from ai_api_framework.stage3.step_executor import StepExecutor


class FlowEngine:
    """
    Day12 - Day15：复杂业务流执行引擎。

    主要职责：
    1. 加载 Flow YAML。
    2. 维护全局上下文。
    3. 循环执行 steps。
    4. 按 continue_on_fail / optional / on_fail 决定是否继续。
    5. 输出 flow 级结果和 step evidence。
    """

    def __init__(self, step_executor: StepExecutor, context: ContextManager, evidence_writer: EvidenceWriter):
        self.step_executor = step_executor
        self.context = context
        self.evidence_writer = evidence_writer

    def load_flow(self, flow_file: str | Path) -> FlowCase:
        payload = yaml.safe_load(Path(flow_file).read_text(encoding="utf-8")) or {}
        return FlowCase.model_validate(payload)

    def run_flow_file(self, flow_file: str | Path) -> FlowExecutionResult:
        flow = self.load_flow(flow_file)
        return self.run_flow(flow)

    def run_flow(self, flow: FlowCase) -> FlowExecutionResult:
        started = time.perf_counter()
        started_at = datetime.now().isoformat()

        if flow.context:
            self.context.bulk_set(flow.context)
        if flow.actors:
            self.context.set("actors", flow.actors)

        results = []
        flow_status = "passed"
        stopped_on_step = None

        for step in flow.steps:
            result = self.step_executor.execute_step(flow.flow_name, step)
            results.append(result)

            if result.status == "passed" or result.status == "skipped":
                continue

            should_continue = bool(step.optional or step.continue_on_fail or step.on_fail == "continue")
            if not should_continue:
                flow_status = "failed"
                stopped_on_step = step.name
                break

        ended_at = datetime.now().isoformat()
        flow_result = FlowExecutionResult(
            flow_name=flow.flow_name,
            status=flow_status,
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=(time.perf_counter() - started) * 1000,
            description=flow.description,
            tags=flow.tags,
            steps=results,
            final_context=self.context.snapshot(),
            stopped_on_step=stopped_on_step,
        )
        self.evidence_writer.finalize(summary_extra={"flow_result": flow_result.to_dict()})
        return flow_result
