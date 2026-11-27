import copy
import json
import os
from pathlib import Path


def visible_content(text):
    # Some older Ollama templates place a thinking block in content. Do not store it.
    if '</think>' in text:
        return text.rsplit('</think>', 1)[1].strip()
    if '<think>' in text:
        return text.split('<think>', 1)[0].strip()
    return text


class LLMError(Exception):
    """Ошибка обращения к модели (сеть, ключ, неверный ответ)."""


class OpenAIChatClient:
    def __init__(self, base_url=None, api_key=None, model=None, timeout: float = 180.0):
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise LLMError("пакет openai не установлен: pip install -r requirements.txt") from exc
        self.base_url = base_url or os.environ.get("OPENAI_BASE_URL", "")
        self.model = model or os.environ.get("OPENAI_MODEL")
        if not self.model:
            raise LLMError("не задана переменная окружения OPENAI_MODEL (см. .env.example)")
        self.client = OpenAI(
            base_url=base_url or os.environ.get("OPENAI_BASE_URL") or None,
            api_key=api_key or os.environ.get("OPENAI_API_KEY") or "not-set",
            timeout=timeout, max_retries=0,
        )

    def chat(self, messages: list[dict], tools: list[dict]) -> dict:
        kwargs = {"model": self.model, "messages": messages, "temperature": 0}
        if '11434' in self.base_url:
            kwargs['extra_body'] = {'think': False}
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        try:
            response = self.client.chat.completions.create(**kwargs)
            message = response.choices[0].message
        except Exception as exc:
            raise LLMError(f"{type(exc).__name__}: {exc}") from exc
        tool_calls = [
            {
                "id": tc.id or "",
                "type": "function",
                "function": {"name": tc.function.name, "arguments": tc.function.arguments or "{}"},
            }
            for tc in (message.tool_calls or [])
        ]
        usage = response.usage.model_dump() if response.usage else None
        return {"content": visible_content(message.content or ""), "tool_calls": tool_calls, "usage": usage}


class ScriptedLLM:
    def __init__(self, responses: list[dict]):
        self.responses = responses
        self.requests: list[dict] = []

    @classmethod
    def from_file(cls, path) -> "ScriptedLLM":
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def chat(self, messages: list[dict], tools: list[dict]) -> dict:
        index = sum(1 for m in messages if m["role"] == "assistant")
        self.requests.append({
            "index": index,
            "tools": [t["function"]["name"] for t in tools],
            "messages": copy.deepcopy(messages),
        })
        if index >= len(self.responses):
            return {"content": "(сценарий закончился)", "tool_calls": []}
        return copy.deepcopy(self.responses[index])

class OllamaChatClient:
    """Native Ollama tool calling, preserving schemas, tool results and API usage."""
    def __init__(self, base_url='http://localhost:11434', model=None, timeout=120):
        self.base_url = base_url.removesuffix('/v1').rstrip('/')
        self.model = model or os.environ.get('OPENAI_MODEL', 'qwen2.5:7b')
        self.timeout = timeout
        self.protocol = 'native'

    def chat(self, messages, tools):
        import httpx
        import uuid
        converted = copy.deepcopy(messages)
        systems = [m.get('content','') for m in converted if m['role']=='system']
        converted = [{'role':'system','content':'\n\n'.join(systems)+'\n/no_think'}] + [m for m in converted if m['role']!='system']
        for message in converted:
            for tc in message.get('tool_calls', []):
                tc['function']['arguments'] = json.loads(tc['function']['arguments'])
            if message['role']=='tool':
                message['tool_name'] = next((tc['function']['name'] for m in reversed(converted)
                    for tc in m.get('tool_calls',[]) if tc.get('id')==message.get('tool_call_id')), '')
        payload = {'model':self.model,'messages':converted,'stream':False,'think':False,
                   'options':{'temperature':0,'num_ctx':8192,'num_predict':1400,'seed':42}}
        if tools: payload['tools'] = tools
        try:
            response = httpx.post(self.base_url+'/api/chat',json=payload,timeout=self.timeout)
            response.raise_for_status();result=response.json();message=result['message']
        except Exception as exc:
            raise LLMError(f'Ollama {type(exc).__name__}') from exc
        calls = [{'id':'call_'+uuid.uuid4().hex[:12], 'type':'function',
                  'function':{'name':tc['function']['name'],
                              'arguments':json.dumps(tc['function']['arguments'],ensure_ascii=False)}}
                 for tc in message.get('tool_calls',[])]
        usage = {'prompt_tokens':result.get('prompt_eval_count'),'completion_tokens':result.get('eval_count')}
        return {'content':visible_content(message.get('content','')),'tool_calls':calls,'usage':usage}


def configured_client(model=None, base_url=None):
    base_url = base_url or os.environ.get('OPENAI_BASE_URL', 'http://localhost:11434/v1')
    if 'localhost:11434' in base_url or '127.0.0.1:11434' in base_url:
        return OllamaChatClient(base_url, model=model)
    return OpenAIChatClient(base_url=base_url, model=model)
