"""Azure OpenAI SDK adapters with per-attempt research evidence."""

import asyncio
import json
import re
import time
from dataclasses import dataclass
from decimal import Decimal
from uuid import uuid4

from app.contracts.models import EmbeddingResponse, ErrorInfo, ModelResponse, Usage
from app.application.deadline import run_deadline
from app.observability.recorder import EvidencePersistenceError


def azure_client(endpoint, credential, timeout=30):
    """Create an async SDK client; caller owns and closes client and credential."""
    from azure.identity.aio import get_bearer_token_provider
    from openai import AsyncOpenAI

    token = get_bearer_token_provider(credential, "https://ai.azure.com/.default")
    return AsyncOpenAI(base_url=endpoint.rstrip("/") + "/openai/v1/", api_key=token,
                       max_retries=0, timeout=timeout)


class ModelCallError(RuntimeError):
    def __init__(self, code):
        self.code = code
        super().__init__(f"Model invocation failed: {code}")


def classify(exc):
    status = getattr(exc, "status_code", None)
    if status == 429:
        return "rate_limit", True
    if status in (408, 409) or (isinstance(status, int) and status >= 500):
        return "provider_unavailable", True
    if status in (401, 403):
        return "authentication", False
    if status is not None:
        return "provider_error", False
    name = type(exc).__name__.lower()
    if "authentication" in name or "credential" in name:
        return "authentication", False
    if "timeout" in name:
        return "timeout", True
    if "connection" in name:
        return "connection", True
    return "invalid_response", False


def _strict_schema(value):
    if isinstance(value, dict):
        if value.get("type") == "object":
            value["additionalProperties"] = False
            value["required"] = list(value.get("properties", {}))
        value.pop("default", None)
        for child in value.values():
            _strict_schema(child)
    elif isinstance(value, list):
        for child in value:
            _strict_schema(child)


def _redact(value):
    if isinstance(value, dict):
        return {k: "[REDACTED]" if re.search(
            r"authorization|api[_-]?key|access[_-]?token|secret|password", k, re.I
        ) else _redact(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v) for v in value]
    if isinstance(value, str):
        return re.sub(r"(?i)bearer\s+[^\s]+|sk-[A-Za-z0-9_-]{16,}", "[REDACTED]", value)
    return value


@dataclass(frozen=True)
class Pricing:
    version: str
    input_per_million: Decimal
    output_per_million: Decimal
    cached_input_per_million: Decimal | None = None

    def estimate(self, input_tokens, output_tokens, cached_tokens):
        if input_tokens is None or output_tokens is None:
            return None
        if self.cached_input_per_million is not None:
            if cached_tokens is None or cached_tokens > input_tokens:
                return None
            input_cost = ((input_tokens - cached_tokens) * self.input_per_million
                          + cached_tokens * self.cached_input_per_million)
        else:
            input_cost = input_tokens * self.input_per_million
        return (input_cost + output_tokens * self.output_per_million) / Decimal(1_000_000)


class AzureModels:
    def __init__(self, client, recorder, *, chat_deployment="gpt-4.1-mini",
                 chat_model="gpt-4.1-mini", embedding_deployment="text-embedding-3-small",
                 embedding_model="text-embedding-3-small", dimensions=1536,
                 max_attempts=3, timeout=30, implementation_version="unknown",
                 capture_content=False, parent_span_id=None, result_id=None, pricing=None,
                 record_response_model=False):
        if max_attempts < 1 or timeout <= 0 or dimensions < 1:
            raise ValueError("invalid retry, timeout or dimensions")
        self.client, self.recorder = client, recorder
        self.chat_deployment, self.chat_model = chat_deployment, chat_model
        self.embedding_deployment, self.embedding_model = embedding_deployment, embedding_model
        self.dimensions, self.max_attempts, self.timeout = dimensions, max_attempts, timeout
        self.implementation_version, self.capture_content = implementation_version, capture_content
        self.parent_span_id, self.result_id, self.pricing = parent_span_id, result_id, pricing or {}
        self.record_response_model = record_response_model

    async def invoke(self, request):
        return await self._invoke(request, None)

    async def _invoke(self, request, output_type):
        if request.run_id != self.recorder.run_id:
            raise ValueError("request belongs to another run")
        body = {"model": self.chat_deployment, "messages": [{"role": "user", "content": request.content}]}
        if request.output_schema is not None:
            body["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "response", "strict": True, "schema": request.output_schema}}
        attrs = {"prompt_id": request.prompt_id, "prompt_version": request.prompt_version,
                 "implementation_version": self.implementation_version, "kind": "chat"}
        response, usage = await self._call(body, attrs, self.chat_model, self.chat_deployment,
                                           self.client.chat.completions.create, output_type)
        return ModelResponse(content=response, usage=usage)

    async def invoke_typed(self, request, output_type):
        schema = output_type.model_json_schema()
        _strict_schema(schema)
        request = request.model_copy(update={"output_schema": schema})
        response = await self._invoke(request, output_type)
        return output_type.model_validate_json(response.content), response.usage

    async def embed(self, request):
        if request.run_id != self.recorder.run_id or not request.texts:
            raise ValueError("invalid run or empty embedding input")
        body = {"model": self.embedding_deployment, "input": list(request.texts),
                "dimensions": self.dimensions}
        attrs = {"kind": "embedding", "model_version": request.model_version,
                 "implementation_version": self.implementation_version}
        vectors, usage = await self._call(body, attrs, self.embedding_model,
                                           self.embedding_deployment, self.client.embeddings.create)
        return EmbeddingResponse(vectors=vectors, usage=usage)

    async def _call(self, body, attrs, model, deployment, call, output_type=None):
        if self.result_id is not None:
            attrs["result_id"] = str(self.result_id)
        async with self.recorder.span("model.invoke", parent_span_id=self.parent_span_id,
                                      attributes=attrs) as span:
            for attempt in range(1, self.max_attempts + 1):
                invocation_id, start = uuid4(), time.monotonic()
                error, result, raw, finish_reason = None, None, None, None
                if self.capture_content:
                    span.event("request", {"invocation_id": str(invocation_id), "body": _redact(body)})
                try:
                    deadline = run_deadline.get()
                    timeout = self.timeout
                    if deadline is not None:
                        remaining = deadline - asyncio.get_running_loop().time() - 0.5
                        if remaining <= 0:
                            raise TimeoutError("run deadline exhausted")
                        timeout = min(timeout, remaining / (self.max_attempts - attempt + 1))
                    raw = await asyncio.wait_for(call(**body), timeout=timeout)
                    if attrs["kind"] == "chat":
                        choice = raw.choices[0]
                        if choice.finish_reason in {"stop", "length", "content_filter", "tool_calls", "function_call"}:
                            finish_reason = choice.finish_reason
                        if choice.message.refusal or choice.finish_reason != "stop":
                            raise ValueError("refused or incomplete model response")
                        result = choice.message.content
                        if not isinstance(result, str):
                            raise ValueError("missing content")
                        if "response_format" in body:
                            json.loads(result)
                            if output_type is not None:
                                output_type.model_validate_json(result)
                    else:
                        data = sorted(raw.data, key=lambda item: item.index)
                        if [x.index for x in data] != list(range(len(body["input"]))):
                            raise ValueError("invalid embedding indices")
                        result = tuple(tuple(x.embedding) for x in data)
                        if any(len(v) != self.dimensions for v in result):
                            raise ValueError("invalid embedding dimensions")
                except asyncio.CancelledError:
                    usage = Usage(
                        invocation_id=invocation_id, run_id=self.recorder.run_id,
                        span_id=span.span_id, model="unknown" if self.record_response_model else model, deployment=deployment,
                        status="unknown",
                        embedding_input_items=len(body["input"]) if attrs["kind"] == "embedding" else None,
                        duration_ms=(time.monotonic() - start) * 1000,
                        error=ErrorInfo(code="cancelled", message="Model outcome unavailable",
                                        stage="model"),
                    )
                    await self.recorder.save_usage(usage)
                    span.event("attempt", {"invocation_id": str(invocation_id), "attempt": attempt,
                                           "status": "unknown", "error_code": "cancelled",
                                           "finish_reason": None})
                    raise
                except Exception as exc:
                    code, retry = classify(exc)
                    error = ErrorInfo(code=code, message="Model invocation failed", stage="model")
                elapsed = (time.monotonic() - start) * 1000
                stats = getattr(raw, "usage", None)
                details = getattr(stats, "prompt_tokens_details", None)
                input_tokens = getattr(stats, "prompt_tokens", None)
                output_tokens = getattr(stats, "completion_tokens", None)
                cached_tokens = getattr(details, "cached_tokens", None)
                pricing = self.pricing.get(deployment)
                cost_output = 0 if attrs["kind"] == "embedding" and input_tokens is not None else output_tokens
                cost = pricing.estimate(input_tokens, cost_output, cached_tokens) if pricing else None
                observed_model = getattr(raw, "model", None)
                if self.record_response_model:
                    observed_model = observed_model if isinstance(observed_model, str) and observed_model else "unknown"
                else:
                    observed_model = model
                usage = Usage(invocation_id=invocation_id, run_id=self.recorder.run_id,
                              span_id=span.span_id, model=observed_model, deployment=deployment,
                              status="error" if error else "success",
                              request_id=getattr(raw, "_request_id", None),
                              embedding_input_items=len(body["input"]) if attrs["kind"] == "embedding" else None,
                              input_tokens=input_tokens, output_tokens=output_tokens,
                              cached_tokens=cached_tokens, estimated_cost=cost,
                              pricing_version=pricing.version if cost is not None else None,
                              duration_ms=elapsed, error=error)
                await self.recorder.save_usage(usage)
                span.event("attempt", {"invocation_id": str(invocation_id), "attempt": attempt,
                                       "status": usage.status, "error_code": error.code if error else None,
                                       "finish_reason": finish_reason})
                if raw is not None and self.capture_content:
                    span.event("response", {"invocation_id": str(invocation_id),
                                            "body": _redact(raw.model_dump(mode="json"))})
                if not error:
                    return result, usage
                if not retry or attempt == self.max_attempts:
                    raise ModelCallError(error.code)
                await asyncio.sleep(min(0.25 * 2 ** (attempt - 1), 2))
        raise EvidencePersistenceError("model span did not complete")
