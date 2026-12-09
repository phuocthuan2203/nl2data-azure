"""MAF agents backed by the shared run-scoped model adapter."""

import json
from pathlib import Path

from agent_framework import Agent, BaseChatClient, ChatResponse, Message

from app.contracts.models import ModelRequest
from app.integrations.llm.prompt import PromptTemplate

from .models import Decision, IntentAssessment, Plan, Validation


class FoundationChatClient(BaseChatClient):
    def __init__(self, model, run_id, prompt):
        super().__init__()
        self.shared_model, self.run_id, self.prompt = model, run_id, prompt
        self.last_usage = None

    def _inner_get_response(self, *, messages, stream, options, **kwargs):
        if stream:
            raise NotImplementedError("Streaming is not supported")

        async def invoke():
            output_type = options["response_format"]
            content = "\n".join([options.get("instructions", ""), *(message.text for message in messages)])
            request = ModelRequest(run_id=self.run_id, prompt_id=self.prompt.prompt_id,
                                   prompt_version=self.prompt.version, content=content)
            output, self.last_usage = await self.shared_model.invoke_typed(request, output_type)
            return ChatResponse(messages=Message("assistant", [output.model_dump_json()]),
                                value=output, response_format=output_type)

        return invoke()


class StructuredAgent:
    def __init__(self, model, run_id, name, output_type, prompt_dir):
        prompt = PromptTemplate.load(name, Path(prompt_dir) / f"{name}.txt")
        self.output_type = output_type
        self.client = FoundationChatClient(model, run_id, prompt)
        self.agent = Agent(client=self.client,
                           name=name, instructions=prompt.text)

    @property
    def last_usage(self):
        return self.client.last_usage

    async def run(self, context):
        self.client.last_usage = None
        response = await self.agent.run(json.dumps(context, ensure_ascii=False),
                                        options={"response_format": self.output_type})
        result = self.output_type.model_validate_json(response.text)
        if isinstance(result, Plan) and result.decision == Decision.PROCEED and not result.requirements:
            raise ValueError("Proceeding plan requires a requirement inventory")
        return result


def make_agents(model, run_id, prompt_dir="prompts/proposed"):
    return (StructuredAgent(model, run_id, "interpreter", IntentAssessment, prompt_dir),
            StructuredAgent(model, run_id, "planner", Plan, prompt_dir))


def make_validator(model, run_id, prompt_dir="prompts/proposed"):
    return StructuredAgent(model, run_id, "validator", Validation, prompt_dir)
