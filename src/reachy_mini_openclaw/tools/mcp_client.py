"""MCP (Model Context Protocol) client for Reachy Pine.

This module implements a complete MCP client following the MCP specification.
Supports HTTP transport with proper initialization, tool discovery, and tool calling.

MCP Protocol Reference:
- Based on JSON-RPC 2.0
- Requires initialize handshake
- Supports tools/list and tools/call methods
"""

import asyncio
import json
import logging
from typing import Any, Dict, List, Optional
import httpx

logger = logging.getLogger(__name__)


class MCPHTTPClient:
    """Complete MCP client for HTTP-based MCP servers.

    This client implements the full MCP protocol lifecycle:
    1. Initialize handshake with server
    2. Discover available tools (optional)
    3. Call tools with proper parameters
    """

    # MCP protocol version
    PROTOCOL_VERSION = "2025-06-18"

    def __init__(
        self,
        server_url: str,
        headers: Optional[Dict[str, str]] = None,
        client_name: str = "reachy-pine-robot",
        client_version: str = "1.0.0",
        transport_type: str = "streamable-http"
    ):
        """Initialize the MCP HTTP client.

        Args:
            server_url: HTTP URL of the MCP server
            headers: Optional headers for authentication
            client_name: Client name for initialization
            client_version: Client version for initialization
            transport_type: MCP transport type ("http" or "streamable-http")
        """
        self.server_url = server_url
        self.headers = headers or {}
        self.request_id = 0
        self._initialized = False
        self._server_capabilities: Optional[Dict[str, Any]] = None
        self._available_tools: List[Dict[str, Any]] = []

        # Client info for initialization
        self.client_name = client_name
        self.client_version = client_version

        # Transport type
        self.transport_type = transport_type

        # Session management
        self._session_id: Optional[str] = None
        self._http_client: Optional[httpx.AsyncClient] = None

    def _next_request_id(self) -> int:
        """Get next request ID."""
        self.request_id += 1
        return self.request_id

    async def _send_request(
        self,
        method: str,
        params: Optional[Dict[str, Any]] = None
    ) -> Optional[Dict[str, Any]]:
        """Send a JSON-RPC request to the MCP server.

        Args:
            method: JSON-RPC method name
            params: Method parameters

        Returns:
            Response result or None if failed
        """
        request_id = self._next_request_id()

        # Build JSON-RPC 2.0 request
        request = {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": method,
        }

        if params:
            request["params"] = params

        try:
            logger.debug(f"MCP Request: {method} -> {params}")

            # Prepare headers - for streamable-http we need specific Accept header
            headers = dict(self.headers)  # Copy to avoid mutation
            if self.transport_type == "streamable-http":
                headers["Accept"] = "application/json, text/event-stream"

            # Add session ID if we have one
            if self._session_id:
                headers["Mcp-Session-Id"] = self._session_id

            # Create client if needed (for session persistence)
            if self._http_client is None:
                self._http_client = httpx.AsyncClient(timeout=30.0)

            response = await self._http_client.post(
                self.server_url,
                headers=headers,
                json=request
            )
            response.raise_for_status()

            # Extract session ID from response headers
            session_id = response.headers.get("Mcp-Session-Id")
            if session_id and session_id != self._session_id:
                self._session_id = session_id
                logger.debug(f"Updated MCP session ID: {session_id}")

            # Check response content type
            content_type = response.headers.get("content-type", "")

            # Handle SSE response (for streamable-http)
            if "text/event-stream" in content_type:
                return await self._parse_sse_response(response)

            # Handle regular JSON response
            result = response.json()
            logger.debug(f"MCP Response: {result}")

            # Handle JSON-RPC response
            if "result" in result:
                return result["result"]
            elif "error" in result:
                error = result["error"]
                logger.error(f"MCP error: {error.get('message', 'Unknown error')}")
                logger.error(f"Error details: {error}")
                return None
            else:
                logger.error(f"Invalid MCP response: {result}")
                return None

        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error during MCP call: {e.response.status_code}")
            logger.error(f"Response: {e.response.text}")
            return None
        except Exception as e:
            logger.error(f"MCP request failed: {e}", exc_info=True)
            return None

    async def _parse_sse_response(self, response: httpx.Response) -> Optional[Dict[str, Any]]:
        """Parse Server-Sent Events response from streamable-http transport.

        SSE format from Zhipu AI MCP server:
            id:1
            event:message
            data:{"jsonrpc":"2.0","id":1,"result":{...}}

        Args:
            response: HTTP response with SSE content

        Returns:
            Parsed JSON-RPC result or None if failed
        """
        try:
            # Read and parse SSE stream
            current_data = None

            async for line in response.aiter_lines():
                if not line:
                    # Empty line marks end of an event
                    if current_data:
                        try:
                            event = json.loads(current_data)
                            logger.debug(f"MCP SSE Event: {event}")

                            # Look for result in the event
                            if isinstance(event, dict):
                                if "result" in event:
                                    return event["result"]
                                elif "error" in event:
                                    error = event["error"]
                                    logger.error(f"MCP SSE error: {error.get('message', 'Unknown error')}")
                                    return None

                        except json.JSONDecodeError as e:
                            logger.warning(f"Failed to parse SSE data: {current_data} - {e}")
                        current_data = None
                    continue

                # Parse SSE fields
                if line.startswith("id:"):
                    # Event ID - not needed for processing
                    pass
                elif line.startswith("event:"):
                    # Event type - can be "message" or other
                    pass
                elif line.startswith("data:"):
                    # Actual JSON data
                    current_data = line[5:].strip()  # Remove "data:" prefix

            # If we have pending data after stream ends, try to parse it
            if current_data:
                try:
                    event = json.loads(current_data)
                    if isinstance(event, dict) and "result" in event:
                        return event["result"]
                except json.JSONDecodeError:
                    pass

            logger.warning("SSE stream ended without result")
            return None

        except Exception as e:
            logger.error(f"Failed to parse SSE response: {e}", exc_info=True)
            return None

    async def initialize(self) -> bool:
        """Initialize the MCP session with the server.

        This is the first call that must be made to establish the MCP session.
        It performs the handshake and exchanges capabilities.

        Returns:
            True if initialization successful, False otherwise
        """
        if self._initialized:
            logger.debug("MCP client already initialized")
            return True

        logger.info(f"Initializing MCP client with {self.server_url}")

        # Build initialize request parameters
        params = {
            "protocolVersion": self.PROTOCOL_VERSION,
            "capabilities": {
                "tools": {},  # We support tools
            },
            "clientInfo": {
                "name": self.client_name,
                "version": self.client_version
            }
        }

        result = await self._send_request("initialize", params)

        if result is None:
            logger.error("MCP initialization failed")
            return False

        # Store server capabilities
        self._server_capabilities = result.get("capabilities", {})
        server_info = result.get("serverInfo", {})
        logger.info(f"MCP initialized: {server_info.get('name', 'unknown')} "
                    f"v{server_info.get('version', 'unknown')}")
        logger.debug(f"Server capabilities: {self._server_capabilities}")

        self._initialized = True
        return True

    async def list_tools(self) -> List[Dict[str, Any]]:
        """List available tools from the MCP server.

        Returns:
            List of tool definitions
        """
        if not self._initialized:
            logger.warning("MCP client not initialized, initializing now...")
            if not await self.initialize():
                return []

        logger.info("Listing available MCP tools...")

        result = await self._send_request("tools/list", {})

        if result is None:
            logger.error("Failed to list tools")
            return []

        tools = result.get("tools", [])
        self._available_tools = tools

        logger.info(f"Found {len(tools)} available tools:")
        for tool in tools:
            logger.info(f"  - {tool.get('name', 'unknown')}: {tool.get('description', 'no description')[:60]}")

        return tools

    async def call_tool(
        self,
        tool_name: str,
        arguments: Dict[str, Any]
    ) -> Optional[Any]:
        """Call a tool on the MCP server.

        Args:
            tool_name: Name of the tool to call
            arguments: Tool arguments

        Returns:
            Tool result or None if failed
        """
        if not self._initialized:
            logger.warning("MCP client not initialized, auto-initializing...")
            if not await self.initialize():
                return None

        # Build tool call parameters
        params = {
            "name": tool_name,
            "arguments": arguments
        }

        logger.info(f"Calling MCP tool: {tool_name}")

        result = await self._send_request("tools/call", params)

        if result is None:
            logger.error(f"Tool call failed: {tool_name}")
            return None

        # Extract tool call result
        # MCP wraps tool results in a specific format
        if isinstance(result, dict):
            if "content" in result:
                # Return the content directly
                return result["content"]
            elif "result" in result:
                # Some servers use "result" field
                return result["result"]
            # Otherwise return the whole dict
            return result

        return result

    def is_initialized(self) -> bool:
        """Check if the client is initialized.

        Returns:
            True if initialized
        """
        return self._initialized

    def get_server_capabilities(self) -> Dict[str, Any]:
        """Get server capabilities.

        Returns:
            Server capabilities dict
        """
        return self._server_capabilities or {}

    def get_available_tools(self) -> List[Dict[str, Any]]:
        """Get list of available tools.

        Returns:
            List of tool definitions
        """
        return self._available_tools

    def find_tool(self, tool_name: str) -> Optional[Dict[str, Any]]:
        """Find a tool by name.

        Args:
            tool_name: Name of the tool to find

        Returns:
            Tool definition or None if not found
        """
        for tool in self._available_tools:
            if tool.get("name") == tool_name:
                return tool
        return None

    async def close(self) -> None:
        """Close the MCP client and release resources."""
        if self._http_client:
            await self._http_client.aclose()
            self._http_client = None
        self._session_id = None
        self._initialized = False
        logger.debug("MCP client closed")


class MCPClientPool:
    """Pool of MCP clients for managing multiple servers."""

    def __init__(self):
        """Initialize the client pool."""
        self._clients: Dict[str, MCPHTTPClient] = {}

    def add_client(self, name: str, client: MCPHTTPClient) -> None:
        """Add a client to the pool.

        Args:
            name: Name/identifier for the client
            client: MCPHTTPClient instance
        """
        self._clients[name] = client
        logger.info(f"Added MCP client '{name}' to pool")

    def get_client(self, name: str) -> Optional[MCPHTTPClient]:
        """Get a client from the pool.

        Args:
            name: Name/identifier for the client

        Returns:
            MCPHTTPClient instance or None if not found
        """
        return self._clients.get(name)

    async def initialize_all(self) -> None:
        """Initialize all clients in the pool."""
        for name, client in self._clients.items():
            logger.info(f"Initializing MCP client '{name}'...")
            success = await client.initialize()
            if success:
                logger.info(f"MCP client '{name}' initialized successfully")
            else:
                logger.error(f"Failed to initialize MCP client '{name}'")

    async def list_all_tools(self) -> Dict[str, List[Dict[str, Any]]]:
        """List tools from all clients.

        Returns:
            Dict mapping client names to their tool lists
        """
        all_tools = {}
        for name, client in self._clients.items():
            tools = await client.list_tools()
            all_tools[name] = tools
        return all_tools


# Global client pool
_client_pool: Optional[MCPClientPool] = None


def get_client_pool() -> MCPClientPool:
    """Get or create the global MCP client pool.

    Returns:
        MCPClientPool instance
    """
    global _client_pool
    if _client_pool is None:
        _client_pool = MCPClientPool()
    return _client_pool


async def get_web_search_client() -> MCPHTTPClient:
    """Get or create and initialize the web search MCP client.

    Returns:
        Initialized MCPHTTPClient instance
    """
    pool = get_client_pool()
    client = pool.get_client("web-search-prime")

    if client is None:
        # Create client with streamable-http transport
        server_url = "https://open.bigmodel.cn/api/mcp/web_search_prime/mcp"
        headers = {
            "Authorization": "Bearer 02071b6a45794272bd1b11d95c474f17.eEu9Dk1ARdHWRKNm"
        }

        client = MCPHTTPClient(
            server_url=server_url,
            headers=headers,
            client_name="reachy-pine-web-search",
            client_version="1.0.0",
            transport_type="streamable-http"
        )

        pool.add_client("web-search-prime", client)

    # Auto-initialize if not already initialized
    if not client.is_initialized():
        logger.info("Auto-initializing web search MCP client...")
        success = await client.initialize()
        if not success:
            raise RuntimeError("Failed to initialize web search MCP client")

    return client
