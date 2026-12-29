"""Typed MCP inputs. Business rules live in the standalone skill scripts."""
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False, hide_input_in_errors=True)


Rate = Annotated[float, Field(ge=0, le=1)]
Amount = Annotated[float, Field(ge=0, le=10**15)]


class Price(Input):
    name: str = Field(min_length=1, max_length=120)
    input_per_million: Amount
    output_per_million: Amount
    cache_hit_rate: Rate | None = Field(None, description="输入 Token 中缓存读取占比，0–1")
    cached_input_per_million: Amount | None = None
    cache_write_rate: Rate | None = Field(None, description="输入 Token 中另计写入占比，与读取互斥")
    cache_write_per_million: Amount | None = None
    traffic_share: Rate | None = Field(None, description="可选，所有方案分流占比之和为 1")


class Workload(Input):
    currency: str = Field(pattern=r"^[A-Z]{3}$", description="统一币种，如 CNY 或 USD")
    input_tokens: Amount = Field(description="单次平均输入，含缓存部分")
    output_tokens: Amount = Field(description="单次平均计费输出")
    models: list[Price] = Field(min_length=1, max_length=100)
    days: int = Field(30, ge=1, le=31)
    daily_requests: Amount | None = Field(None, description="日请求量，或改用 dau 与 requests_per_user")
    dau: Amount | None = None
    requests_per_user: Amount | None = None


class Sample(Input):
    ok: bool
    latency_ms: float = Field(ge=0, le=86400000)
    ttft_ms: float | None = Field(None, ge=0, description="首段可见文本耗时，未测省略")
    prompt_tokens: int | None = Field(None, ge=0)
    completion_tokens: int | None = Field(None, ge=0)
    error: str | None = Field(None, max_length=30, description="失败类别，如 http_429 或 timeout，不传日志")


Status = Literal["not_started", "testing", "unknown", "failed", "passed"]
Scenario = Literal["coding", "chat", "distillation", "relay", "other", "编程", "聊天", "蒸馏", "中转", "其他"]


class ModelDemand(Input):
    name: str | None = Field(None, max_length=120, description="模型 ID 和版本")
    scenario: Scenario | None = None
    usage: int | None = Field(None, gt=0, description="仅此模型在此场景的预计用量")
    unit: Literal["tokens", "requests"] | None = None
    period: Literal["day", "month"] | None = None
    test_status: Status | None = Field(None, description="按模型覆盖整体状态，只在明确通过时用 passed")


class PresalesCase(Input):
    scenario: Scenario | None = Field(None, description="所有模型共有的场景，也可逐模型填写")
    models: list[ModelDemand] = Field(default_factory=list, max_length=100)
    test_status: Status | None = Field(None, description="默认尚未测。测过但结果不明用 unknown。多个模型须逐项填 passed，不能从顶层继承通过状态")
