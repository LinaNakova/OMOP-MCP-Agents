"""
MCP server that exposes the full lab-data pipeline as callable tools.

Install deps:
    pip install mcp

Run:
    python mcp_server.py
"""

import asyncio
import json
import traceback
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp import types

from orchestrator import Orchestrator

app = Server("lab-pipeline")
orchestrator = Orchestrator()


@app.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="run_pipeline",
            description=(
                "Run the full lab-data pipeline: "
                "OCR PDFs → translate Macedonian analysis names to English → "
                "map to LOINC codes → write to OMOP PostgreSQL. "
                "Returns a status summary for each stage."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "input_folder": {
                        "type": "string",
                        "description": "Path to the folder containing input PDF files.",
                    },
                    "skip_to_stage": {
                        "type": "integer",
                        "description": "Start from stage 1–4 (skip earlier stages). Default 1.",
                        "default": 1,
                        "minimum": 1,
                        "maximum": 4,
                    },
                },
                "required": ["input_folder"],
            },
        ),
        types.Tool(
            name="run_stage",
            description=(
                "Run a single pipeline stage independently.\n"
                "Stage 1 – OCR: PDF → CSV\n"
                "Stage 2 – Translate: Macedonian → English column\n"
                "Stage 3 – LOINC mapping: fuzzy + semantic search\n"
                "Stage 4 – OMOP: write measurements to PostgreSQL"
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "stage": {
                        "type": "integer",
                        "description": "Which stage to run (1–4).",
                        "minimum": 1,
                        "maximum": 4,
                    },
                    "input_folder": {
                        "type": "string",
                        "description": "Input folder for this stage. Defaults to the stage's configured folder.",
                    },
                    "output_folder": {
                        "type": "string",
                        "description": "Output folder for this stage. Defaults to the stage's configured folder.",
                    },
                },
                "required": ["stage"],
            },
        ),
        types.Tool(
            name="pipeline_status",
            description="Return the current status and last-run results of each pipeline stage.",
            inputSchema={"type": "object", "properties": {}},
        ),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    try:
        if name == "run_pipeline":
            result = await orchestrator.run_pipeline(
                input_folder=arguments["input_folder"],
                skip_to_stage=arguments.get("skip_to_stage", 1),
            )
        elif name == "run_stage":
            result = await orchestrator.run_stage(
                stage=arguments["stage"],
                input_folder=arguments.get("input_folder"),
                output_folder=arguments.get("output_folder"),
            )
        elif name == "pipeline_status":
            result = orchestrator.get_status()
        else:
            result = {"error": f"Unknown tool: {name}"}
    except Exception as e:
        result = {"error": str(e), "traceback": traceback.format_exc()}

    return [types.TextContent(type="text", text=json.dumps(result, indent=2))]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
