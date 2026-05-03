# Transparent DCF AI

Transparent DCF AI is a local valuation workspace for building discounted cash flow models from free-form user prompts. The product goal is not to make DCF math more complicated. The core USP is to make the assumptions, data sources, and reasoning behind the model more stable, inspectable, and less prompt-sensitive than a generic LLM or spreadsheet add-in.

The app currently focuses on:

- Free-form valuation prompts, for example `Value Apple` or `Value Apple assuming AI gives a very high return`.
- Persistent chat workspaces with checkpoints.
- A deterministic DCF pipeline.
- Traceable assumptions with question-mark explainers.
- Stable assumption canonicalization for revenue growth, WACC, and terminal growth.
- A deeper revenue growth build using historical data, industry/segment heuristics, and source-backed event uplifts.
- A tabbed frontend for final values, assumptions, DCF table, sensitivity, and raw fetched data.

## Quick Start

Run the local frontend:

```powershell
python scripts/run_frontend.py
```

Or use the Windows launcher:

```powershell
powershell -ExecutionPolicy Bypass -File .\start_frontend.ps1
```

Open:

```text
http://127.0.0.1:8765
```

Run tests:

```powershell
python -m unittest discover -s tests
```

Run a sample valuation from the command line:

```powershell
python scripts/run_sample_valuation.py
```

## Deployment

The Vercel deployment pipeline is documented in [docs/vercel_deployment.md](docs/vercel_deployment.md). The deployable serverless entrypoint is [api/index.py](api/index.py), backed by the shared FastAPI app in [app/asgi.py](app/asgi.py).

## Environment

The project reads `.env` through [app/core/config.py](app/core/config.py).

Supported environment variables:

```text
ALPHA_VANTAGE_API_KEY=...
OPENAI_API_KEY=...
OPENAI_CHAT_MODEL=gpt-5-mini
```

`ALPHA_VANTAGE_API_KEY` enables Alpha Vantage data fetches. `OPENAI_API_KEY` enables the optional grounded LLM chat path. Without an OpenAI key, the app still works through deterministic parsing and rules.

Optional packages:

```powershell
python -m pip install yfinance pandas
```

`yfinance` is used for Yahoo Finance data and some public research context. The deterministic sample client works offline.

## High-Level Architecture

The app has three major layers:

```text
User prompt / chat
    -> workflow parser and chat memory
    -> data ingestion and reconciliation
    -> assumption canonicalization and assumption generation
    -> deterministic DCF engine
    -> presenter payload
    -> browser UI
```

Important entry points:

- [app/web_server.py](app/web_server.py) serves the local HTTP API and static frontend.
- [app/chat/service.py](app/chat/service.py) manages chat memory, checkpoints, follow-ups, and model rebuilds.
- [app/workflow.py](app/workflow.py) parses free-form valuation requests into structured valuation plans.
- [app/pipeline.py](app/pipeline.py) runs the valuation pipeline end-to-end.
- [web/index.html](web/index.html), [web/app.js](web/app.js), and [web/styles.css](web/styles.css) implement the frontend.

## Request Flow

1. The user enters a free-form prompt in the chat UI.
2. [app/workflow.py](app/workflow.py) resolves company, ticker, provider, valuation date, scenario style, and projection years.
3. If required context is missing, the app asks a lightweight clarification inside the chat.
4. Once ready, [app/chat/service.py](app/chat/service.py) calls [app/pipeline.py](app/pipeline.py).
5. The pipeline fetches financials through [app/data/ingestion.py](app/data/ingestion.py).
6. Assumptions are generated in [app/assumptions/generator.py](app/assumptions/generator.py).
7. The DCF model runs in [app/valuation/dcf.py](app/valuation/dcf.py).
8. [app/api/presenter.py](app/api/presenter.py) creates the UI-ready payload with traces, raw data, warnings, assumptions, projections, and sensitivity.
9. The frontend renders the model in tabs.

## Data Layer

Data models live in [app/data/models.py](app/data/models.py).

Core data objects:

- `SourceReference`: metadata for a data source.
- `TraceableValue`: a numeric value with source, method, reasoning, and confidence.
- `HistoricalFinancials`: revenue, EBIT, and free cash flow history.
- `MarketData`: price, shares, beta, cash, debt, and optional interest expense.
- `CompanyFinancials`: complete normalized financial data for one valuation run.

Data clients:

- [app/data/clients/sample.py](app/data/clients/sample.py): deterministic offline sample data.
- [app/data/clients/yahoo_finance.py](app/data/clients/yahoo_finance.py): Yahoo Finance via `yfinance`.
- [app/data/clients/alpha_vantage.py](app/data/clients/alpha_vantage.py): Alpha Vantage API client.

[app/data/reconciliation.py](app/data/reconciliation.py) blends Yahoo and Alpha Vantage when both are available and flags material discrepancies. This is important because one major product goal is to reduce data-timing mismatch and visibly mark questionable values.

## Assumption System

The assumption system is the heart of the product.

The key files are:

- [app/assumptions/canonical.py](app/assumptions/canonical.py)
- [app/assumptions/revenue.py](app/assumptions/revenue.py)
- [app/assumptions/generator.py](app/assumptions/generator.py)
- [app/assumptions/overrides.py](app/assumptions/overrides.py)
- [app/assumptions/constraints.py](app/assumptions/constraints.py)
- [app/assumptions/models.py](app/assumptions/models.py)

### Canonicalization

[app/assumptions/canonical.py](app/assumptions/canonical.py) maps prompt wording into stable scenario buckets.

For example, these prompts should converge:

```text
Value Apple assuming very high growth
Value Apple assuming AI gives a very high return
```

Both map to the same `high_growth` scenario bucket. The goal is to avoid random assumption drift from small wording changes.

Canonical policy currently controls:

- Revenue growth adjustment.
- WACC adjustment.
- Terminal growth adjustment.
- Matched prompt signals.
- Stability note shown in the UI.

### Revenue Growth Build

[app/assumptions/revenue.py](app/assumptions/revenue.py) builds the revenue growth path using a deterministic framework:

```text
historical CAGR
  + industry benchmark
  + segment growth framework
  + canonical prompt adjustment
  + bounded year-specific event uplifts
  -> year-by-year revenue growth path
```

This module is where future revenue intelligence should continue to improve.

It currently supports:

- Historical revenue CAGR.
- Industry growth benchmark based on sector/industry.
- Segment growth frameworks for selected large companies such as Apple, Microsoft, Alphabet, and Amazon.
- Source-backed event extraction from fetched public sources.
- Year-specific uplift rules when a source mentions product launches, AI investments, data centers, expansion, or similar revenue drivers.
- Deterministic caching in `data_cache/revenue_research`.

The UI exposes this under the `Assumptions` tab in `Revenue Growth Build`.

### Assumption Generation

[app/assumptions/generator.py](app/assumptions/generator.py) creates the full `DcfAssumptions` object:

- Revenue growth rates.
- EBIT margin.
- Tax rate.
- Reinvestment rate.
- Terminal growth rate.
- WACC inputs.
- WACC.
- Canonical policy metadata.

Every assumption is a `TraceableValue`, so the frontend can show its source, method, reasoning, and warning status.

### Overrides

[app/assumptions/overrides.py](app/assumptions/overrides.py) applies user-driven changes from chat or UI controls. Overrides preserve traceability by changing the source to `Interactive chat override`.

## Valuation Engine

The valuation code is intentionally simple and deterministic.

Key files:

- [app/valuation/dcf.py](app/valuation/dcf.py)
- [app/valuation/wacc.py](app/valuation/wacc.py)
- [app/valuation/terminal_value.py](app/valuation/terminal_value.py)
- [app/valuation/sensitivity.py](app/valuation/sensitivity.py)
- [app/valuation/models.py](app/valuation/models.py)

[app/valuation/dcf.py](app/valuation/dcf.py) computes:

- Projected revenue.
- EBIT.
- NOPAT.
- Reinvestment.
- Free cash flow.
- Present value of free cash flow.
- Terminal value.
- Enterprise value.
- Equity value.
- Intrinsic value per share.

The DCF math is not meant to be the differentiator. The differentiation is in stable, source-backed assumptions and transparent auditability.

## Audit And Traceability

Audit files:

- [app/audit/validator.py](app/audit/validator.py)
- [app/audit/rules.py](app/audit/rules.py)
- [app/audit/traceability.py](app/audit/traceability.py)
- [app/audit/models.py](app/audit/models.py)

The audit layer checks:

- WACC must exceed terminal growth.
- Terminal growth cannot exceed configured bounds.
- Assumptions must have source/method/reasoning metadata.
- Revenue growth and margin assumptions should remain within reasonable bounds.

The presenter marks data quality issues in red and the frontend exposes details through question-mark trace buttons.

## Chat And Memory

[app/chat/service.py](app/chat/service.py) owns the chat workspace.

It supports:

- Creating a chat from a prompt.
- Persisting chats to `data_cache/chat_memory.json`.
- Selecting old chats.
- Creating checkpoints.
- Restoring checkpoints.
- Applying follow-up scenario changes.
- Answering questions about assumptions, sources, and specific years.
- Proposing evidence-based bullish cases before applying them.

Important behavior:

- Plain questions should not create checkpoints.
- Model-changing requests create checkpoints.
- A proposed scenario can be confirmed later by saying `yes`, `apply`, or similar.

## Optional LLM Path

The optional LLM client is in [app/llm/client.py](app/llm/client.py).

If `OPENAI_API_KEY` is configured, the chat service can call the OpenAI Responses API for grounded chat responses. The prompt tells the model to stay inside the workflow, assumptions, results, and chat history.

The LLM is not supposed to directly invent DCF values. The safer product direction is:

```text
LLM interprets language
Deterministic policy engine sets assumptions
DCF engine calculates valuation
Presenter explains everything
```

## API And Presenter

[app/api/presenter.py](app/api/presenter.py) transforms a valuation report into UI-ready JSON.

It creates:

- Summary metrics.
- Assumption policy.
- Assumption rows.
- Projection rows.
- Sensitivity rows.
- Quality issues.
- Raw fetched data.

The presenter also creates derived traceable values, such as projected revenue and present value of free cash flow, so the user can click question marks next to model outputs and see how numbers were built.

## Frontend

Frontend files:

- [web/index.html](web/index.html)
- [web/app.js](web/app.js)
- [web/styles.css](web/styles.css)

The UI has three main panes:

- Left: broad chat topics.
- Middle: current conversation and checkpoints.
- Right: valuation dashboard.

The dashboard uses tabs:

- `Final Values`: summary metrics and explanation.
- `Assumptions`: assumption policy, revenue growth build, and assumption table.
- `DCF Table`: projected DCF table.
- `Sensitivity`: WACC and terminal growth sensitivity.
- `Raw Data`: fetched historical financials, market data, and source metadata.

The frontend is intentionally plain HTML/CSS/JavaScript with no build step.

## Scripts

- [scripts/run_frontend.py](scripts/run_frontend.py): starts the local web server.
- [scripts/run_sample_valuation.py](scripts/run_sample_valuation.py): runs a sample valuation.
- [scripts/fetch_financials.py](scripts/fetch_financials.py): fetches financial data for debugging.

## Tests

Tests live in [tests](tests).

Important test areas:

- Workflow parsing and prompt stability.
- Chat persistence and checkpoint behavior.
- DCF math.
- WACC.
- Terminal value constraints.
- Assumption validation.
- Traceability.
- Data reconciliation.

Run all tests:

```powershell
python -m unittest discover -s tests
```

## Development Notes

When improving the product, prioritize these principles:

- Keep DCF math deterministic.
- Do not let the LLM directly invent assumption numbers.
- Canonicalize prompt intent before changing assumptions.
- Make every important number traceable.
- Mark data mismatches visibly instead of hiding them.
- Prefer source-backed revenue reasoning over generic prompt adjectives.
- Add tests for prompt invariability whenever a new prompt interpretation rule is added.

## Suggested Next Improvements

High-value next steps:

- Expand segment frameworks beyond the initial large-cap tech names.
- Improve source retrieval for investor relations documents and earnings transcripts.
- Add analyst-estimate ingestion where legally and technically available.
- Store source snippets and event extraction results in a visible evidence table.
- Add tolerance tests for paraphrase clusters.
- Add export to Excel once assumptions are stable and transparent.
