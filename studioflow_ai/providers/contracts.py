"""Provider-neutral generation envelopes, separate from editorial contracts."""

from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StringConstraints,
    field_validator,
    model_validator,
)


Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
TokenCount = Annotated[int, Field(ge=0, strict=True)]


class ProviderModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        allow_inf_nan=False,
        hide_input_in_errors=True,
    )


class GenerationRequest(ProviderModel):
    task: Identifier
    system_instructions: str
    user_prompt: str
    model: Identifier | None = None
    temperature: Annotated[float, Field(ge=0, strict=True)] | None = None
    max_output_tokens: Annotated[int, Field(gt=0, strict=True)] | None = None
    output_schema: dict[str, JsonValue] | None = None

    @field_validator("system_instructions", "user_prompt")
    @classmethod
    def require_nonblank_prompt(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("instructions and prompts must not be blank")
        return value


class TokenUsage(ProviderModel):
    input_tokens: TokenCount | None = None
    output_tokens: TokenCount | None = None
    is_simulated: Annotated[bool, Field(strict=True)] = False

    @property
    def total_tokens(self) -> int | None:
        """Unknown components must not be treated as zero."""
        if self.input_tokens is None or self.output_tokens is None:
            return None
        return self.input_tokens + self.output_tokens


class GenerationResponse(ProviderModel):
    # Preserve raw content, including whitespace and deliberately malformed JSON.
    content: str
    provider: Identifier
    model: Identifier
    usage: TokenUsage | None = None
    request_id: Identifier | None = None
    status: Literal["completed", "length_limited", "refused"]
    is_simulated: Annotated[bool, Field(strict=True)] = False

    @model_validator(mode="after")
    def validate_usage_origin(self) -> Self:
        if self.usage is not None and self.usage.is_simulated != self.is_simulated:
            raise ValueError("response and usage simulation labels must agree")
        return self
