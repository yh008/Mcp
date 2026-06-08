from __future__ import annotations

import argparse
import logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Literal, Sequence

from mcp.server.fastmcp import FastMCP

from ai_app_mcp.config import Settings, get_settings
from ai_app_mcp.knowledge import ensure_knowledge_dir, read_document, search_documents
from ai_app_mcp.logging import configure_logging

logger = logging.getLogger(__name__)
Transport = Literal["stdio", "streamable-http"]


@dataclass(frozen=True)
class AppContext:
    settings: Settings


@asynccontextmanager
async def lifespan(_server: FastMCP) -> AsyncIterator[AppContext]:
    settings = get_settings()
    ensure_knowledge_dir(settings.knowledge_dir)
    logger.info("MCP session started with knowledge_dir=%s", settings.knowledge_dir)
    yield AppContext(settings=settings)
    logger.info("MCP session stopped")


settings = get_settings()
mcp = FastMCP(settings.server_name, lifespan=lifespan, json_response=True)


@mcp.tool()
def health_check() -> dict[str, object]:
    """Return server health and runtime configuration."""
    current = get_settings()
    return {
        "status": "ok",
        "server": current.server_name,
        "knowledge_dir": str(current.knowledge_dir),
        "max_text_chars": current.max_text_chars,
    }


@mcp.tool()
def normalize_user_query(query: str, lowercase: bool = False) -> dict[str, str | int]:
    """Normalize user text before retrieval, routing, or agent planning."""
    cleaned = re.sub(r"\s+", " ", query).strip()
    if lowercase:
        cleaned = cleaned.lower()
    return {
        "query": cleaned,
        "length": len(cleaned),
    }


@mcp.tool()
def search_knowledge_base(query: str, limit: int = 8) -> list[dict[str, object]]:
    """Search local knowledge files by keyword."""
    current = get_settings()
    hits = search_documents(current.knowledge_dir, query=query, limit=limit)
    return [
        {
            "path": hit.path,
            "line": hit.line,
            "preview": hit.preview,
        }
        for hit in hits
    ]


@mcp.tool()
def get_document(relative_path: str) -> dict[str, str]:
    """Read a document from the configured knowledge directory."""
    current = get_settings()
    content = read_document(current.knowledge_dir, relative_path, current.max_text_chars)
    return {
        "path": relative_path,
        "content": content,
    }


@mcp.tool()
def build_rag_prompt(question: str, context: str, answer_style: Literal["concise", "detailed"] = "concise") -> str:
    """Build a grounded RAG prompt from a question and retrieved context."""
    style = "Answer concisely and give the conclusion first." if answer_style == "concise" else (
        "Answer in detail, including evidence and limitations."
    )
    return (
        "You are a careful AI application assistant. Answer only from the provided context. "
        "If the context is insufficient, say what information is missing.\n\n"
        f"Answer style: {style}\n\n"
        f"User question:\n{question.strip()}\n\n"
        f"Context:\n{context.strip()}"
    )


@mcp.resource("config://runtime")
def runtime_config() -> dict[str, object]:
    """Expose safe runtime configuration."""
    current = get_settings()
    return {
        "server_name": current.server_name,
        "knowledge_dir": str(current.knowledge_dir),
        "max_text_chars": current.max_text_chars,
    }


@mcp.prompt()
def rag_answer_prompt(question: str, context: str) -> str:
    """Reusable prompt template for grounded RAG answers."""
    return build_rag_prompt(question=question, context=context, answer_style="detailed")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the AI application MCP server.")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
        help="MCP transport to use. Use stdio for local AI clients and streamable-http for HTTP debugging.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Host for HTTP transports.")
    parser.add_argument("--port", type=int, default=8000, help="Port for HTTP transports.")
    return parser.parse_args(argv)


def run_server(transport: Transport, host: str, port: int) -> None:
    current = get_settings()
    configure_logging(current.log_level)

    logger.info("Starting %s", current.server_name)
    logger.info("Transport=%s", transport)
    logger.info("Knowledge directory=%s", current.knowledge_dir)

    if transport == "stdio":
        logger.info("stdio mode uses stdin/stdout for MCP messages; logs are written to stderr")
        mcp.run(transport="stdio")
        return

    mcp.settings.host = host
    mcp.settings.port = port
    logger.info("HTTP endpoint=http://%s:%s/mcp", host, port)
    mcp.run(transport="streamable-http")


def main() -> None:
    args = parse_args()
    run_server(transport=args.transport, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
