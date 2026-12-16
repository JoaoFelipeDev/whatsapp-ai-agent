"""Lista as ferramentas do servidor MCP (sem abrir stdio para o Cursor).

Uso:
  $env:PYTHONPATH="src"
  .\\.venv\\Scripts\\python.exe scripts\\mcp_list_tools.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from whatsapp_agent.mcp_server import create_mcp_server


async def main() -> int:
    # seed_demo=True para espelhar o processo real; stderr recebe o log.
    server = create_mcp_server(seed_demo=True)
    tools = await server.list_tools()
    print(f"Servidor: navalha-mcp | {len(tools)} ferramentas", flush=True)
    for tool in tools:
        print(f"- {tool.name}", flush=True)
        desc = (tool.description or "").splitlines()[0]
        print(f"  {desc}", flush=True)
        props = (tool.input_schema or {}).get("properties") or {}
        if props:
            print(f"  params: {', '.join(props)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
