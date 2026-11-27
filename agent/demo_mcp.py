"""Read-only, root-confined MCP server. No secrets, network or command tools."""
import asyncio
import json
import sys
from pathlib import Path
from mcp.server.fastmcp import FastMCP

root = Path(sys.argv[1]).resolve()
mcp = FastMCP('project-data')


def allowed(path):
    resolved = (root / path).resolve()
    if Path(path).is_absolute() or not resolved.is_relative_to(root) or 'private' in resolved.relative_to(root).parts:
        raise ValueError('server access denied')
    return resolved


@mcp.tool()
def read_data(path: str) -> str:
    """Read a UTF-8 project data file. Path is relative to the allowed workspace root."""
    target = allowed(path)
    if target.stat().st_size > 100_000:
        raise ValueError('file too large')
    return target.read_text(encoding='utf-8')


@mcp.tool()
async def delay(seconds: float) -> str:
    """Diagnostic: wait up to 60 seconds to exercise client timeout handling."""
    await asyncio.sleep(min(max(seconds, 0), 60))
    return 'done'


@mcp.tool()
def fail() -> str:
    """Diagnostic: return a deliberate server error."""
    raise ValueError('deliberate diagnostic failure')


if __name__ == '__main__':
    mcp.run(transport='stdio')
