"""Real MCP over stdio via the official SDK. Fresh, bounded connection per operation."""
import asyncio
import json
import os
import re
import sys
from datetime import timedelta
from pathlib import Path

from .tools.base import Tool, ToolKind, ToolResult


async def request(config, operation, name=None, arguments=None):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    command = sys.executable if config['command'] == '{python}' else config['command']
    # Only explicitly named variables are inherited. No API keys by default.
    env = {key: os.environ[key] for key in config.get('env_allow', []) if key in os.environ}
    env.update({'PATH': os.defpath, 'PYTHONUTF8': '1', 'PYTHONDONTWRITEBYTECODE': '1'})
    params = StdioServerParameters(command=command, args=config.get('args', []), env=env)
    timeout = float(config.get('timeout', 15))
    async def exchange():
        with open(os.devnull, 'w') as errlog:
            async with stdio_client(params, errlog=errlog) as (read, write):
                async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=timeout)) as session:
                    await session.initialize()
                    if operation == 'list':
                        result, tools = await session.list_tools(), []
                        tools.extend(result.tools)
                        while result.nextCursor:
                            result = await session.list_tools(cursor=result.nextCursor)
                            tools.extend(result.tools)
                        return [t.model_dump(by_alias=True) for t in tools]
                    result = await session.call_tool(name, arguments=arguments)
                    return result.model_dump(by_alias=True, mode='json')
    return await asyncio.wait_for(exchange(), timeout=timeout)


def discover_tools(path, runtime):
    config = json.loads(Path(path).read_text())
    tools = []
    for server, entry in config.get('servers', {}).items():
        if not re.fullmatch(r'[a-z0-9_]{1,20}', server):
            raise ValueError('invalid MCP server name')
        try:
            schemas = asyncio.run(request(entry, 'list'))
            runtime.store.add_event(runtime.run_id, 'mcp_connected', server=server,
                                    tools=[s['name'] for s in schemas])
        except Exception as exc:
            runtime.store.add_event(runtime.run_id, 'mcp_error', server=server, operation='connect',
                                    error=type(exc).__name__)
            runtime._say(f'[mcp] {server}: connection failed ({type(exc).__name__})')
            continue
        for schema in schemas:
            name = schema['name']
            rule = entry.get('tools', {}).get(name)
            if not rule:  # Discovered does not mean authorized.
                continue
            exposed = f'mcp__{server}__{name}'
            if len(exposed) > 64 or not re.fullmatch(r'[A-Za-z0-9_-]+', exposed):
                raise ValueError('MCP tool name is not compatible with model function naming')
            kind = ToolKind(rule['kind'])
            if kind == ToolKind.CONTROL or kind == ToolKind.BASH:
                raise ValueError('MCP supports read/write/delete; shell servers are not supported')
            def handler(args, ctx, entry=entry, server=server, name=name, rule=rule):
                for key in rule.get('path_args', []):
                    if key in args:
                        ctx.policy.check_path(args[key])
                ctx.runtime.store.add_event(ctx.run_id, 'mcp_call', server=server, name=name, args=args)
                try:
                    result = asyncio.run(request(entry, 'call', name, args))
                    ok = not result.get('isError', False)
                    ctx.runtime.store.add_event(ctx.run_id, 'mcp_result', server=server, name=name,
                                                result=result, is_error=not ok)
                    text = '\n'.join(block.get('text','') for block in result.get('content',[]) if block.get('type')=='text')
                    payload = {'server': server, 'tool': name, 'content': text}
                    if result.get('structuredContent') is not None: payload['structured_content'] = result['structuredContent']
                    if not ok: payload['error'] = text or 'MCP tool returned an error'
                    return ToolResult(ok, payload)
                except Exception as exc:
                    ctx.runtime.store.add_event(ctx.run_id, 'mcp_error', server=server, name=name,
                                                error=type(exc).__name__)
                    return ToolResult(False, {'server': server, 'tool': name,
                                              'error': 'MCP error/timeout: ' + type(exc).__name__})
            tool = Tool(exposed, schema.get('description') or name, schema['inputSchema'], kind,
                        bool(rule.get('retryable', False)), handler,
                        path_args=tuple(rule.get('path_args', [])))
            tools.append(tool)
    return tools
