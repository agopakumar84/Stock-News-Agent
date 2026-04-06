# TSLA Agent Tool Plan

## Purpose
This document defines the tool roadmap for the TSLA research agent so it can gather information, evaluate market relevance, store useful context, and send high-signal updates.

---

## Current Tooling Already Present

The agent already has a solid base:

- **News retrieval** via Google News RSS in `src/tsla_agent/news.py`
- **LLM reasoning** via LM Studio / Ollama in `src/tsla_agent/ollama_client.py`
- **Memory** via markdown files in `mind/` and `src/tsla_agent/memory.py`
- **State tracking / dedupe** via `src/tsla_agent/state.py` and `data/state.json`
- **Telegram notifications** via `src/tsla_agent/telegram.py`
- **Scheduling loop** via `watch_forever()` in `src/tsla_agent/agent.py`
- **Telemetry** via `src/tsla_agent/telemetry.py`

This means the project is already a functioning single-agent workflow.

---

## Required Tool Categories

To evolve this into a stronger TSLA intelligence agent, it should have tools in the following categories.

### 1. Information Gathering Tools

#### A. News Aggregation Tool
**Purpose:** Gather broad Tesla/TSLA headlines from multiple sources.

**Use:**
- Pull current TSLA/Tesla news
- Merge results from multiple feeds
- Improve breadth and timeliness

**Recommended sources:**
- Google News RSS
- `yfinance` news
- optional web search provider later

#### B. Market Data Tool
**Purpose:** Add real stock context around the news.

**Use:**
- current TSLA price
- daily change %
- volume
- intraday / historical OHLC data

**Recommended starting point:**
- `yfinance`

#### C. SEC / Filings Tool
**Purpose:** Ground the agent in fundamentals and official company disclosures.

**Use:**
- 10-K / 10-Q / 8-K monitoring
- earnings releases
- material events and guidance changes

#### D. Earnings Transcript Tool
**Purpose:** Pull management commentary and earnings-call insights.

**Use:**
- summarize transcripts
- detect recurring strategic themes
- compare commentary changes across quarters

#### E. Web Search Tool
**Purpose:** Find breaking stories and analyst commentary not yet captured by RSS.

**Use:**
- breaking news checks
- analyst upgrades/downgrades
- macro and competitor context

---

### 2. Processing and Intelligence Tools

#### A. Deduplication / Story Clustering Tool
**Purpose:** Prevent the same story from being processed repeatedly.

**Current state:**
- exact dedupe by `title + link` hash already exists

**Needed upgrade:**
- detect near-duplicate stories with different titles or URLs
- cluster repeated coverage into one event

#### B. Sentiment and Impact Scoring Tool
**Purpose:** Turn raw headlines into actionable signals.

**Use:**
- classify each story as bullish / bearish / neutral
- estimate market impact
- prioritize which stories are worth sending to Telegram

#### C. Structured Extraction Tool
**Purpose:** Convert LLM output into machine-readable summaries.

**Use:**
- JSON summaries
- impact score fields
- themes, catalysts, and risks
- easier dashboard / alert integration

#### D. Retrieval Tool
**Purpose:** Reuse older insights instead of only reacting to the latest run.

**Use:**
- compare today with previous days
- recall older TSLA themes
- answer historical questions better

#### E. Vector Database / Semantic Retrieval Tool
**Purpose:** Save gathered information as embeddings so the agent can search and reuse it later by meaning, not just by exact keywords.

**Use:**
- store summarized news items, filings, transcripts, and agent observations
- support future semantic search like “what did the agent say about Tesla deliveries last quarter?”
- retrieve related past market events to improve LLM answers
- build long-term memory beyond flat markdown files

**Recommended options:**
- **Chroma** for simple local-first development
- **Qdrant** for a stronger standalone vector database
- **pgvector** if PostgreSQL becomes the main long-term database

**What should be embedded:**
- headline + source + published date
- LLM summary
- sentiment / impact notes
- filing excerpts and transcript chunks
- user questions and agent conclusions when useful

---

### 3. Agent Control Tools

#### A. Planner / Decision Tool
**Purpose:** Decide what to do next based on the incoming data.

**Use:**
- decide whether to gather more data
- decide whether the update is urgent or routine
- decide whether to notify, store, or skip

#### B. Rule / Alert Engine
**Purpose:** Trigger important alerts automatically.

**Use:**
- if price move > threshold
- if sentiment flips sharply
- if major filing arrives
- if earnings or delivery news appears

#### C. Scheduler Tool
**Purpose:** Improve the timing of the agent.

**Current state:**
- fixed polling loop

**Needed upgrade:**
- market-hours schedule
- close-of-day digest
- faster polling on earnings days
- event-based alert schedules

---

### 4. Output and Integration Tools

#### A. Notification Tool
**Purpose:** Deliver results to the user.

**Current state:**
- Telegram support exists

**Future options:**
- email
- Discord / Slack webhook
- API/web dashboard output

#### B. Storage Tool
**Purpose:** Persist historical results and make them queryable.

**Current state:**
- flat JSON + markdown files

**Needed upgrade:**
- SQLite first for structured local history
- a **vector database** for semantic retrieval over gathered information
- PostgreSQL + `pgvector` later if scaling beyond local use

#### C. Dashboard / API Tool
**Purpose:** Make the agent easier to observe and query.

**Use:**
- recent summaries
- telemetry view
- market snapshot view
- ad hoc question endpoint

---

## Recommended Build Priority

### Phase 1 — Essential
Build these first:

1. **Market data tool** using `yfinance`
2. **Hybrid news tool** combining Google News RSS + `yfinance` news
3. **Better dedupe / ranking logic**
4. **Sentiment + impact scoring**
5. **Structured JSON output**
6. **Vector database storage for semantic memory**

### Phase 2 — High Value
Build next:

7. **SEC filings tool**
8. **Earnings transcript tool**
9. **Database storage**
10. **Alert rule engine**

### Phase 3 — Advanced
Build later:

10. **Web search tool**
11. **Competitor tracking tool**
12. **Dashboard / API**
13. **Backtesting / signal analysis**

---

## Recommended Agent Workflow

### Step 1: Gather
The agent should collect:
- Tesla / TSLA headlines
- current stock price and recent performance
- SEC and earnings context when relevant
- optional breaking search results

### Step 2: Normalize
Convert all raw inputs into common internal objects such as:
- `NewsItem`
- `MarketSnapshot`
- `FilingEvent`

### Step 3: Dedupe and Rank
The agent should:
- remove exact duplicates
- cluster near-duplicates
- rank by freshness and market relevance

### Step 4: Enrich
Attach context such as:
- TSLA price change
- volume
- historical comparisons
- sentiment and impact score

### Step 5: Reason with the LLM
The LLM should:
- summarize the important developments
- identify the core themes
- estimate likely market relevance
- decide whether the update deserves an alert

### Step 6: Store
Save:
- processed story IDs
- summaries
- sentiment results
- conversation history
- telemetry
- embeddings of important news, filings, and conclusions in a vector database

### Step 6A: Retrieve
Before answering future questions, the agent should:
- query the vector database for semantically related past events
- pull the most relevant TSLA summaries, filings, or transcript snippets
- inject that retrieved context into the LLM prompt

### Step 7: Notify
Send:
- urgent alerts
- regular market digests
- structured outputs for future dashboards or automations

---

## Proposed Future File Layout

```text
src/tsla_agent/
  agent.py
  planner.py
  news.py
  market_data.py
  filings.py
  transcripts.py
  dedupe.py
  scoring.py
  retrieval.py
  vector_store.py
  storage.py
  alerts.py
  scheduler.py
  telegram.py
  memory.py
  state.py
  config.py
  models.py
```

---

## Final Recommendation

For this project, the **most important near-term tool additions** are:

1. **`yfinance` for stock price and finance-linked news**
2. **improved dedupe and story ranking**
3. **sentiment / impact scoring**
4. **vector database storage for semantic recall**
5. **structured storage and alert logic**

This will turn the agent from a simple headline summarizer into a more complete **TSLA research and monitoring agent** with reusable long-term knowledge.
