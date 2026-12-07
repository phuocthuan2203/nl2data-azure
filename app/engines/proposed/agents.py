"""MAF agents backed by the shared run-scoped model adapter."""

import json
from pathlib import Path

from agent_framework import Agent, BaseChatClient, ChatResponse, Message

from app.contracts.models import ModelRequest
from app.integrations.llm.prompt import PromptTemplate

from .models import IntentAssessment, Plan


class FoundationChatClient(BaseChatClient):
    def __init__(self, model, run_id, prompt):
        super().__init__()
        self.shared_model, self.run_id, self.prompt = model, run_id, prompt

    def _inner_get_response(self, *, messages, stream, options, **kwargs):
        if stream:
            raise NotImplementedError("Streaming is not supported")

        async def invoke():
            output_type = options["response_format"]
            content = "\n".join([options.get("instructions", ""), *(message.text for message in messages)])
            request = ModelRequest(run_id=self.run_id, prompt_id=self.prompt.prompt_id,
                                   prompt_version=self.prompt.version, content=content)
            output, _usage = await self.shared_model.invoke_typed(request, output_type)
            return ChatResponse(messages=Message("assistant", [output.model_dump_json()]),
                                value=output, response_format=output_type)

        return invoke()


class StructuredAgent:
    def __init__(self, model, run_id, name, output_type, prompt_dir):
        prompt = PromptTemplate.load(name, Path(prompt_dir) / f"{name}.txt")
        self.output_type = output_type
        self.agent = Agent(client=FoundationChatClient(model, run_id, prompt),
                           name=name, instructions=prompt.text)

    async def run(self, context):
        response = await self.agent.run(json.dumps(context, ensure_ascii=False),
                                        options={"response_format": self.output_type})
        return self.output_type.model_validate_json(response.text)


def make_agents(model, run_id, prompt_dir="prompts/proposed"):
    return (StructuredAgent(model, run_id, "interpreter", IntentAssessment, prompt_dir),
            StructuredAgent(model, run_id, "planner", Plan, prompt_dir))
