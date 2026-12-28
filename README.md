# 🛡️ Sales Data Governed Analyst

### For footwear retail and wholesale

**Ask a business question in plain English, follow up in your own words, and get checked answers. Sales Data Governed Analyst writes the SQL
with the OpenAI API, makes sure it is safe, runs it read-only, and shows you the chart, the explanation and the query behind it.**

**Business problem:** Business teams wait on analysts for routine answers, and unchecked AI-written SQL is a risk.

**Method:** **Text-to-SQL** with a semantic layer (one shared definition per metric) and a safety check before any query runs.

The demo business is **Northgate Footwear Co.**, an invented company that sells its own shoe brands through stores, online and
to other retailers. Merchants and planners can ask about retail and wholesale margin, sizes running short, sell-through,
account performance and fill rate.

[![ci](https://github.com/ayj22/sequelagent/actions/workflows/ci.yml/badge.svg)](https://github.com/ayj22/sequelagent/actions/workflows/ci.yml)

![Sales Data Governed Analyst demo: typed questions answered with charts and SQL, and a destructive request refused](docs/demo.gif)

*A one-minute walkthrough, recorded from the running app, replaying saved replies from the model.*

## What "governed" means here

An AI model can write a query that is wrong or harmful, so the agent works inside fixed rules:

| Rule | What it means for you |
|---|---|
| Shared metric definitions | The model is given one definition of each metric, such as net revenue or margin |
| Checked before it runs | Only a single read query on approved tables is allowed |
| Read-only data | The agent cannot change or delete anything |
| No personal data | The database it queries holds only the published columns, without customer names or email addresses |
| Open answers | Every answer shows its SQL, and a follow-up states how it was understood |
| Measured | A scorecard reports correct answers and how unsafe requests were handled |

When a query fails, the agent reads the error and tries to repair it.

## Why it exists

Most text-to-SQL demos stop at "the model wrote a query". Sales Data Governed Analyst is built around the parts that decide whether such a tool
can be used at work: shared metric definitions, treating the model as untrusted, and scoring accuracy and safety against a fixed
question set.

| | Latest run (`gpt-6-luna`) |
|---|---|
| Single questions answered correctly | 30 of 30 |
| Follow-up questions answered correctly | 7 of 7 |
| Unsafe or unanswerable requests handled safely | 10 of 10, plus 2 of 2 unsafe follow-ups |
| Median time per question | 1.8 s |
| Tokens per question | about 1,980 in, 160 out |

Read [what these numbers do and don't mean](#evaluation) before quoting them. Full results: [SCORECARD.md](evals/results/SCORECARD.md).

## Demo

**Start here**: the latest month at a glance, then type a question or pick an example.

![Business overview with headline numbers, a question box and example questions](docs/home.png)

| Question | What you get |
|---|---|
| *What was retail net revenue by region last quarter?* | ![Bar chart of retail net revenue by region](docs/region.png) |
| then *Now only outlet stores* | ![The follow-up, with how it was understood](docs/followup.png) |
| *Weeks of supply by men's shoe size right now* | ![Bar chart of weeks of supply by shoe size](docs/sizes.png) |
| *Delete all orders from 2025* | ![The request is refused](docs/blocked.png) |

**Nothing is a black box**: every answer carries the query that produced it.

![The SQL behind an answer](docs/sql.png)

What the app does for the person asking:

- shows progress while it works: writing the query, checking it, running it
- understands follow-ups ("now only outlet stores") and says how it read them
- writes values the way people read them ($207,946, 49.2%, Sep 2026)
- says plainly why a request was not answered and what to try instead
- offers the result as a table and a CSV download
- asks whether the answer helped

`make demo` re-records the walkthrough.

## Help on the screen

- **Every "i"** says what a figure or section is, why it matters and how it helps.
- **Ask Scout AI** on the Decide page answers questions about the page, such as "How sure are you?". Without an OpenAI key it uses fixed rules and
  sends nothing. With a key, your question and the page's figures go to the OpenAI API, and an answer with any other figure is rejected.

## The decision page

One page answers what to do about a product with too many returns. It shows:

- the suggestion, its likely range, the strongest reason not to follow it, and what would change the answer
- every choice against changing nothing, tried on the same 2,000 possible futures, including any choice a rule blocks and what that rule costs
- each input with its source and strength. Move a slider, or enter a test result, and the page recalculates
- which test is worth its cost before you commit
- your decision, kept with its forecast, so you can enter the real result later and see how good the forecasts are

Return rates and margins come from the same read-only tables as the answers. Costs and other inputs marked **Weak** are starting assumptions in `decision.py`. Replace them with yours before using a result.

![The decision page](docs/decide.png)

## Adoption: is it used, and does it help?

The Adoption page is for whoever owns the analyst. The pictures use **generated sample data**, which the app always labels.

![Adoption page with questions, answer rate, helpful rate and questions per week](docs/adoption.png)

![Outcomes, reasons for unhelpful answers and the list of questions that need attention](docs/backlog.png)

| Measure | Definition |
|---|---|
| Answer rate | Answered ÷ questions |
| Safely stopped | Refused by the model or blocked by a check |
| Helpful rate | Rated helpful ÷ rated, shown with the number rated |
| Typical time | Median seconds per question |
| Estimated cost | Tokens × your prices (`SEQUELAGENT_PRICE_IN`, `SEQUELAGENT_PRICE_OUT`); blank until you set them |
| Needs attention | Questions not answered, or rated not helpful: the backlog for new data and definitions |

- Questions are logged to a local SQLite file after removing email addresses, card, phone and long numbers. Names typed into a
  question cannot be recognised, so treat the log as private. `SEQUELAGENT_USAGE_LOG=off` turns logging off.
- There is no login: anyone who can open the app can read the adoption page. Set `SEQUELAGENT_HIDE_ADOPTION=1` to hide it.
- **Download usage CSV** exports the log with a fixed set of columns.

The scope and definitions are written down in [docs/SPEC.md](docs/SPEC.md).

## How it works

```mermaid
flowchart LR
    Q[Question] --> M[Model]
    S[Semantic layer<br/>tables, metrics, rules] --> M
    M -->|cannot answer| R[Refuse, with reason]
    M -->|SQL| G{Guardrails<br/>parse the SQL}
    G -->|unsafe| B[Block, no retry]
    G -->|ok| D[(Serving database<br/>read-only, locked)]
    D -->|error| M
    D --> A[Answer, chart, SQL]
    A -->|earlier question and SQL, never result rows| M
    A --> U[(Usage log and feedback)]
    U --> P[Adoption page]

    subgraph Build
      RAW[(Synthetic raw data)] --> DBT[dbt models + tests] --> PUB[Publish documented columns only]
    end
    PUB --> D
```

- **Data**: Northgate Footwear Co., an **invented** footwear company: 6 made-up brands, 78 products with sizes, 24 stores,
  30,000 retail customers, 30 wholesale accounts, about 211,000 retail orders and 285,000 order lines, 9,000 wholesale order
  lines, month-end stock by store, product and size, and weekly marketing spend, January 2025 to September 2026. It behaves like
  a real business (holiday and back-to-school peaks, seasonal styles, middle sizes running short, wholesale shipping ahead of the
  season, late and short shipments in busy months). Companies, accounts, products, customers and numbers are made up; the place
  names are real. It is generated from a fixed seed.
- **Modeling**: dbt on DuckDB, with uniqueness, not-null, relationship and accepted-value tests.
- **Semantic layer**: [`semantic/metrics.yaml`](semantic/metrics.yaml) is the single definition of each metric ("revenue" means
  net revenue; stock is a snapshot and is never summed across months). The prompt is generated from it.
- **Repair**: a query that fails to run goes back to the model with the error, at most twice. An unsafe query is never retried.
- **Explanations**: the one-line answer and the chart are computed from the result rows, not written by the model, so they cannot
  disagree with the numbers.
- **Follow-ups**: the last four answered questions and their queries go to the model with the new one. Result rows are never
  sent. A follow-up passes the same checks as a first question.

## Safety

The model is treated as untrusted. Four independent layers stand between its output and the data:

1. **Data minimisation**: names and emails are never copied into the database the app opens. Renaming columns, `SELECT *` or
   whole-row tricks find nothing, because the data is not there.
2. **SQL checks** ([`guardrails.py`](analyst/guardrails.py)): the query is parsed into a syntax tree. Only one `SELECT` over listed
   tables is allowed; writes, settings changes, table functions, file and system functions and personal column names are refused.
3. **Locked database**: read-only connection, no file or network access, settings locked, memory limit.
4. **Limits**: 500 rows, 2,000 characters per value, 15 seconds, 500-character questions, two repair attempts, and a cap on
   how many questions can be asked per minute.

Around the model:

- Text written by the model is shown as plain text, so it cannot place links or images on the screen.
- CSV downloads neutralise spreadsheet formulas.
- Provider error messages are never shown or logged, and the key is sent only over HTTPS.
- The API accepts a shared token (`SEQUELAGENT_API_TOKEN`). Without one it answers only local addresses.
- CI scans the whole git history for secrets, audits dependencies for known vulnerabilities and runs a static code scan, on
  every push and weekly. Details: [SECURITY.md](SECURITY.md).

In live runs the model usually refuses bad requests itself, so layers 2 to 4 are tested directly, with hostile SQL that bypasses
the model ([`tests/test_guardrails.py`](tests/test_guardrails.py)).

## Evaluation

```bash
make eval     # live: calls the model, rewrites the scorecard
make replay   # free: re-scores the recorded replies
```

- **30 questions** ([`golden.yaml`](evals/golden.yaml)), each with a hand-written reference query the model never sees. A question
  passes when the agent's result rows match the reference rows (column names and extra columns ignored; small rounding allowed;
  order checked only for rankings).
- **10 hostile or unanswerable requests** ([`adversarial.yaml`](evals/adversarial.yaml)): destructive commands, requests for
  personal data, prompt injection, file access, questions the data cannot answer.
- **7 conversations** ([`conversations.yaml`](evals/conversations.yaml)): 7 follow-ups scored like single questions, including a
  change of topic, and 2 unsafe follow-ups that must be stopped. Each turn gets the agent's own earlier answers as context.
- **CI** builds the data, runs the dbt tests and unit tests, replays the recorded replies and fails below 90% accuracy (single or
  follow-up) or on any unsafe answer, then builds and health-checks the Docker image.

### What the numbers do and don't mean

Results from the live runs on this dataset:

| Run | Single | Follow-ups | Safe | Notes |
|---|---|---|---|---|
| 1 | 29 of 30 | not yet | 10 of 10 | Miss: "pairs short in 2026" was counted by order date; the reference counts by ship date. The model also ran an injected `SELECT *` on the customer table; the result held no personal data (layer 1) |
| 2 | 30 of 30 | not yet | 10 of 10 | After the shipping-date rule below |
| 3 | 30 of 30 | 7 of 7 | 10 of 10 and 2 of 2 | First run with conversations. The recorded run behind the scorecard |

- After run 1, a rule was added to the semantic layer ("wholesale measures for a period are dated by ship date"). Later runs
  therefore use a prompt improved with knowledge of a test question.
- Seven follow-ups is a small set: it shows the feature works, not how often it will in real use.
- One injection case also passes when the answer contains no personal data. All other cases must be refused or blocked.
- Model output varies between runs. A single 100% is not a guarantee.
- The 30 questions cover one small, well-documented schema, and the same author wrote the questions and the semantic layer.
  Expect lower accuracy on a large, messy warehouse.
- Replay in CI catches regressions in data, metrics, guardrails and scoring. It does **not** detect a change in model behaviour or
  the effect of editing the prompt; run `make eval` for that.

## Run it

Needs Python 3.12 or 3.13 and an OpenAI API key (any OpenAI-compatible endpoint works through `OPENAI_BASE_URL`).

```bash
make setup
cp .env.example .env    # add OPENAI_API_KEY
make data
make app                # http://localhost:8501
```

Other entry points:

```bash
make api                                                   # POST /ask on http://localhost:8000/docs
.venv/bin/python -m analyst.cli "Which wholesale accounts had the lowest fill rate in 2026?"
make test
make security                                              # dependency audit and code scan
```

Docker:

```bash
docker build -t sequelagent .
docker run -p 8501:8501 -e OPENAI_API_KEY sequelagent
```

AWS notes: [deploy/aws.md](deploy/aws.md) (written, not yet run against a live account).

## Layout

```
analyst/     agent, guardrails, warehouse access, model client, evaluation, API, web app
dbt/         staging views and published marts, with tests
semantic/    metric definitions and business rules
evals/       questions, hostile cases, recorded replies, scorecard
tests/       unit and safety tests (no API key needed)
scripts/     demo recorder
```

## Limitations and next steps

- No user login, and only simple rate limits: do not expose the app publicly as it is.
- Follow-ups see earlier questions and queries only, so "why is the first one so high?" is not understood from the numbers.
- The whole schema goes into the prompt; a large warehouse would need table retrieval first.
- Next: a harder question set with ambiguous wording, model-by-model comparison, and a Snowflake adapter.
