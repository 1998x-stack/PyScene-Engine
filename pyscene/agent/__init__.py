"""Agent-facing, data-only tooling for PyScene.

The optional MCP transport is deliberately separate from this pure-Python core.
"""

from .gateway import AgentGateway, GatewayError

__all__ = ["AgentGateway", "GatewayError"]
