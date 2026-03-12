"""Web search tool for Reachy Pine robot assistant.

This tool enables the robot to search the internet for current information.
"""

import asyncio
import json
import logging

logger = logging.getLogger(__name__)


async def web_search(query: str, max_results: int = 5) -> str:
    """Search the web for current information.

    Args:
        query: Search query string
        max_results: Maximum number of results to return (default: 5)

    Returns:
        Search results as a formatted string
    """
    try:
        # Try using the MCP client
        from .mcp_client import get_web_search_client

        logger.info(f"Searching web for: {query}")

        # Get MCP client (auto-initializes if needed)
        client = await get_web_search_client()

        # Call the web search tool
        result = await client.call_tool(
            "webSearchPrime",
            {
                "search_query": query,
                "search_recency_filter": "oneMonth",
                "content_size": "medium"
            }
        )

        if result:
            logger.info(f"Search result received: {type(result)}")

            # MCP returns result in various formats:
            # Format 1: {"content": [{"type": "text", "text": "[...]"}]}
            # Format 2: [{"type": "text", "text": "[...]"}]
            # where the "text" field contains a JSON string of search results
            search_results = None

            # Helper to extract and parse JSON string
            def parse_json_string(text_field):
                try:
                    # First parse: JSON string -> string
                    first_parse = json.loads(text_field)
                    # Second parse: string -> actual data (array or object)
                    if isinstance(first_parse, str):
                        return json.loads(first_parse)
                    else:
                        return first_parse
                except json.JSONDecodeError:
                    return None

            # Handle list format
            if isinstance(result, list):
                if len(result) > 0 and isinstance(result[0], dict):
                    first_item = result[0]
                    if "text" in first_item:
                        search_results = parse_json_string(first_item["text"])

            # Handle dict format
            elif isinstance(result, dict):
                content = result.get("content", [])
                if content and len(content) > 0:
                    first_item = content[0]
                    if isinstance(first_item, dict) and "text" in first_item:
                        search_results = parse_json_string(first_item["text"])

            # Fallback: try to parse result directly
            if search_results is None:
                result_str = str(result)
                search_results = parse_json_string(result_str)
                if search_results is None:
                    return result_str

            # Format the search results
            if isinstance(search_results, list) and len(search_results) > 0:
                formatted = f"关于'{query}'的搜索结果：\n\n"
                for i, item in enumerate(search_results[:max_results], 1):
                    title = item.get("title", "无标题")
                    link = item.get("link", "")
                    content = item.get("content", "")
                    publish_date = item.get("publish_date", "")

                    formatted += f"{i}. {title}\n"
                    if publish_date:
                        formatted += f"   时间: {publish_date}\n"
                    if content:
                        # Clean and truncate
                        import re
                        clean_content = re.sub(r'<[^>]+>', '', content)
                        clean_content = clean_content.replace('\n', ' ').strip()
                        if len(clean_content) > 150:
                            clean_content = clean_content[:150] + "..."
                        formatted += f"   摘要: {clean_content}\n"
                    if link:
                        formatted += f"   链接: {link}\n"
                    formatted += "\n"

                return formatted.strip()
        else:
            return f"未找到关于 '{query}' 的相关信息"

    except Exception as e:
        logger.error(f"Web search error: {e}", exc_info=True)
        # Return a helpful message instead of crashing
        return f"抱歉，联网搜索功能暂时不可用。关于'{query}'的问题，我无法进行实时搜索，但我可以尝试根据我的知识库回答。"


# Simple synchronous fallback for testing
def web_search_sync(query: str, max_results: int = 3) -> str:
    """Synchronous fallback for web search (for testing).

    Args:
        query: Search query string
        max_results: Maximum number of results to return (default: 3)

    Returns:
        Search results as a formatted string
    """
    try:
        # Use an alternative search API or return mock results for testing
        logger.info(f"Using synchronous search for: {query}")

        # For now, return a placeholder that indicates the feature is being tested
        return f"关于'{query}'的搜索功能正在开发中。这是一个测试回复，实际的联网搜索功能将在后续更新中启用。"
    except Exception as e:
        logger.error(f"Sync web search error: {e}")
        return f"搜索失败：{str(e)}"


# Tool specification for OpenAI function calling
WEB_SEARCH_TOOL_SPEC = {
    "type": "function",
    "function": {
        "name": "web_search",
        "description": (
            "搜索互联网获取最新信息。当你需要回答关于时事、新闻、最新技术、"
            "天气、体育比分等需要最新数据的问题时使用此工具。"
            "可以搜索事实、定义、解释等。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "搜索查询字符串，描述你想要搜索的内容"
                },
                "max_results": {
                    "type": "integer",
                    "description": "返回的最大结果数量（默认5，范围1-10）",
                    "default": 5,
                    "minimum": 1,
                    "maximum": 10
                }
            },
            "required": ["query"]
        }
    }
}


async def execute_web_search(query: str, max_results: int = 5) -> str:
    """Execute web search and return results.

    This is the main entry point called by the voice handler.

    Args:
        query: Search query
        max_results: Maximum number of results

    Returns:
        Formatted search results
    """
    return await web_search(query, max_results)
