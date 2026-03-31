from __future__ import annotations

import time
from datetime import datetime
from typing import Optional

from ai_api_framework.core.assertion.assertion_engine import AssertionEngineError
from ai_api_framework.core.evidence.evidence_writer import EvidenceWriter
from ai_api_framework.stage3.api_runner import ApiRunner
from ai_api_framework.stage3.condition_evaluator import ConditionEvaluator
from ai_api_framework.stage3.models import ApiCase, StepExecutionResult
from ai_api_framework.stage3.retry_policy import RetryPolicy


class StepExecutor:
    """
    Day13 + Day14：Flow step 执行器。

    负责：
    1. 处理 when 条件。
    2. 处理 retry 策略。
    3. 把 step 转成 ApiCase 交给 ApiRunner 执行。
    4. 把 step 结果写入 flow 级 evidence。
    """

    def __init__(
        self,
        api_runner: ApiRunner,
        evidence_writer: EvidenceWriter,
        condition_evaluator: Optional[ConditionEvaluator] = None,
    ):
        self.api_runner = api_runner
        self.evidence_writer = evidence_writer
        self.condition_evaluator = condition_evaluator or ConditionEvaluator()

    def execute_step(self, flow_name: str, step) -> StepExecutionResult:
        started = time.perf_counter()
        started_at = datetime.now().isoformat()

        if not self.condition_evaluator.should_run(step.when, self.api_runner.executor.context):
            result = StepExecutionResult(
                flow_name=flow_name,
                step_name=step.name,
                api_name=step.api,
                status="skipped",
                attempts=0,
                optional=step.optional,
                continue_on_fail=step.continue_on_fail,
                started_at=started_at,
                ended_at=datetime.now().isoformat(),
                skipped_reason="when condition is false",
                meta={"when": step.when},
            )
            result.duration_ms = (time.perf_counter() - started) * 1000
            self.evidence_writer.write_flow_step(flow_name, step.name, result.to_dict())
            return result

        retry_policy = RetryPolicy.from_dict(step.retry)
        attempts = 0
        last_exception: Optional[BaseException] = None

        while attempts < retry_policy.max_attempts:
            attempts += 1
            try:
                case = ApiCase(
                    api_name=step.api,
                    name=step.name,
                    request_overrides=step.request_overrides,
                    extract=step.extract,
                    assertions=step.assertions,
                    auth=step.auth or None,
                    tags=step.tags,
                    fail_on_assertion=True,
                )
                if step.actor and case.auth is None:
                    case.auth = {"actor": step.actor}  # type: ignore[assignment]
                    case = ApiCase.model_validate(case.model_dump())
                case_result = self.api_runner.run_case(case, step_name=step.name)
                result = StepExecutionResult(
                    flow_name=flow_name,
                    step_name=step.name,
                    api_name=step.api,
                    status="passed",
                    attempts=attempts,
                    optional=step.optional,
                    continue_on_fail=step.continue_on_fail,
                    started_at=started_at,
                    ended_at=datetime.now().isoformat(),
                    duration_ms=(time.perf_counter() - started) * 1000,
                    request=case_result.request_data.model_dump(mode="json"),
                    response=case_result.response_data.model_dump(mode="json"),
                    extracted=case_result.extracted,
                    meta={"when": step.when, "retry": step.retry or {}},
                )
                self.evidence_writer.write_flow_step(flow_name, step.name, result.to_dict())
                return result
            except AssertionEngineError as exc:
                last_exception = exc
                if attempts >= retry_policy.max_attempts or not retry_policy.retry_on_assertion:
                    break
                retry_policy.wait()
            except Exception as exc:  # noqa: BLE001
                last_exception = exc
                if attempts >= retry_policy.max_attempts or not retry_policy.retry_on_exception:
                    break
                retry_policy.wait()

        result = StepExecutionResult(
            flow_name=flow_name,
            step_name=step.name,
            api_name=step.api,
            status="failed",
            attempts=attempts,
            optional=step.optional,
            continue_on_fail=step.continue_on_fail,
            started_at=started_at,
            ended_at=datetime.now().isoformat(),
            duration_ms=(time.perf_counter() - started) * 1000,
            assertion_error=str(last_exception) if isinstance(last_exception, AssertionEngineError) else None,
            error_type=type(last_exception).__name__ if last_exception else None,
            error_message=str(last_exception) if last_exception else None,
            meta={"when": step.when, "retry": step.retry or {}},
        )
        self.evidence_writer.write_flow_step(flow_name, step.name, result.to_dict())
        return result
