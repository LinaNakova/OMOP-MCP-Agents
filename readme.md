# Lab-data pipeline — multi-agent MCP system

## File structure

```
pipeline/
├── mcp_server.py          ← MCP server (run this)
├── orchestrator.py        ← master agent / coordinator
└── agents/
    ├── __init__.py
    ├── agent_ocr.py       ← stage 1: PDF → CSV
    ├── agent_translate.py ← stage 2: MK → EN
    ├── agent_loinc.py     ← stage 3: LOINC mapping + embedding cache
    └── agent_omop.py      ← stage 4: write to PostgreSQL
```

> The four agent classes are currently in a single file for clarity.
> Split them into the separate files shown above before running.

## Install

```bash
pip install mcp pdf2image ollama deep-translator \
            pandas sentence-transformers faiss-cpu \
            rapidfuzz psycopg2-binary python-dotenv \
            pyarrow          # needed for embedding cache (parquet)
```

## Run the MCP server

```bash
python mcp_server.py
```

The server speaks over stdin/stdout (MCP stdio transport) and exposes
three tools: `run_pipeline`, `run_stage`, `pipeline_status`.

## Connect to Claude Desktop

Add to `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "lab-pipeline": {
      "command": "python",
      "args": ["/path/to/pipeline/mcp_server.py"]
    }
  }
}
```

Restart Claude Desktop. You can then say things like:

> "Run the full lab pipeline on `/Users/.../new-pdfs`"
> "Run only stage 3 (LOINC mapping)"
> "What's the current pipeline status?"

## Tools

| Tool | Description |
|---|---|
| `run_pipeline` | Full run, stage 1→4. Pass `input_folder`. Optional `skip_to_stage`. |
| `run_stage` | Run one stage. Pass `stage` (1–4). Optional `input_folder` / `output_folder`. |
| `pipeline_status` | Returns status + elapsed time for each stage. |

## Embedding cache (improvement over original)

On the **first** run of stage 3, `CachedSemanticMatcher` encodes all
Athena LOINC concept names and saves:

```
/Users/.../cache/loinc_embeddings/
    embeddings.npy   ← float32 vectors
    concepts.parquet ← concept_code + concept_name
    meta.json        ← stores Athena file mtime for cache invalidation
```

Every subsequent run loads from disk — skipping the slow encode step.
The cache is automatically rebuilt if `CONCEPT.csv` changes on disk.

## Notes

- The original scripts are **not modified**. The agents import their
  logic directly so you can keep iterating on the scripts independently.
- Stage 4 (`agent_omop.py`) imports `generate_measurement` from your
  existing `loinc-prediction-to-omop.py`. Rename the file's `-` to `_`
  (`loinc_prediction_to_omop.py`) so Python can import it, or keep the
  original name and use `importlib`.
- All hardcoded paths are in `orchestrator.py` (`STAGE_DEFAULTS`) and
  in the agent class constants — change them once there.
