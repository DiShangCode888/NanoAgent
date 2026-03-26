from abc import ABC, abstractmethod
from anthropic import Anthropic
from openai import OpenAI
import os
from .config import MODEL


class BaseProvider(ABC):
    @abstractmethod
    def create_message(self, messages, tools=None, system=None, max_tokens=8000):
        pass


class AnthropicProvider(BaseProvider):
    def __init__(self, base_url=None):
        self.client = Anthropic(base_url=base_url or os.getenv("ANTHROPIC_BASE_URL"))

    def create_message(self, messages, tools=None, system=None, max_tokens=8000):
        params = {
            "model": MODEL,
            "messages": messages,
            "max_tokens": max_tokens,
        }
        if tools:
            params["tools"] = tools
        if system:
            params["system"] = system
        return self.client.messages.create(**params)


class VLLMProvider(BaseProvider):
    def __init__(self, base_url=None):
        self.client = OpenAI(
            base_url=base_url or os.getenv("VLLM_BASE_URL"),
            api_key=os.getenv("OPENAI_API_KEY", "caozirui")
        )

    def create_message(self, messages, tools=None, system=None, max_tokens=8000):
        openai_messages = []
        if system:
            openai_messages.append({"role": "system", "content": system})
        for msg in messages:
            openai_messages.append(msg)
        
        params = {
            "model": MODEL,
            "messages": openai_messages,
            "max_tokens": max_tokens,
        }
        if tools:
            params["tools"] = self._convert_tools(tools)
        
        response = self.client.chat.completions.create(**params)
        return self._wrap_response(response)

    def _convert_tools(self, tools):
        result = []
        for t in tools:
            result.append({
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t.get("description", ""),
                    "parameters": t.get("input_schema", {})
                }
            })
        return result

    def _wrap_response(self, response):
        import re
        import json
        import uuid
        
        class ContentBlock(dict):
            def __init__(self, block_type, text=None, tool_use_id=None, name=None, input_data=None):
                self.type = block_type
                self.text = text
                self.id = tool_use_id
                self.name = name
                self.input = input_data
                dict.__init__(self, type=block_type)
        
        content = []
        choice = response.choices[0]
        msg = choice.message
        text_content = msg.content or ""
        
        parsed_tools = self._parse_tool_calls(text_content)
        
        if parsed_tools:
            for tool in parsed_tools:
                content.append(ContentBlock(
                    "tool_use",
                    tool_use_id=f"toolu_{uuid.uuid4().hex[:8]}",
                    name=tool["name"],
                    input_data=tool["arguments"]
                ))
            stop_reason = "tool_use"
            assistant_content = text_content
        else:
            if text_content:
                content.append(ContentBlock("text", text=text_content))
            stop_reason = "end_turn"
            assistant_content = text_content
        
        if msg.tool_calls:
            for tc in msg.tool_calls:
                args = tc.function.arguments
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except:
                        args = {}
                content.append(ContentBlock(
                    "tool_use",
                    tool_use_id=tc.id,
                    name=tc.function.name,
                    input_data=args
                ))
            stop_reason = "tool_use"
        
        class Response:
            def __init__(self, content, stop_reason, assistant_content):
                self.content = content
                self.stop_reason = stop_reason
                self.assistant_content = assistant_content
        
        return Response(content, stop_reason, assistant_content)
    
    def _parse_tool_calls(self, text):
        import re
        tools = []
        pattern = r'<function=([^>]+)>(.*?)</function>'
        matches = re.findall(pattern, text, re.DOTALL)
        
        for func_name, params_text in matches:
            args = {}
            param_pattern = r'<parameter=([^>]+)>(.*?)</parameter>'
            params = re.findall(param_pattern, params_text, re.DOTALL)
            for param_name, param_value in params:
                param_value = param_value.strip()
                try:
                    args[param_name] = int(param_value)
                except ValueError:
                    try:
                        args[param_name] = float(param_value)
                    except ValueError:
                        args[param_name] = param_value
            
            tools.append({"name": func_name, "arguments": args})
        
        return tools


def get_provider(provider_type="anthropic", base_url=None):
    providers = {
        "anthropic": AnthropicProvider,
        "vllm": VLLMProvider,
    }
    provider_class = providers.get(provider_type)
    if not provider_class:
        raise ValueError(f"Unknown provider type: {provider_type}")
    return provider_class(base_url=base_url)


client = get_provider("vllm" if os.getenv("VLLM_BASE_URL") else "anthropic")