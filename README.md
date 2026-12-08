# Data Analyst Agent

Ask questions in plain English. The model writes SQL, runs it through a tool and explains the result.
The response includes every query, so you can check the answer.

## Run
    cp .env.example .env      # add your key and a model with tool calling
    docker compose up --build
Open http://localhost:8000 (API docs at /docs) and try: "Which city had the highest revenue?"

## Test (no API key needed)
    pip install -r requirements-dev.txt
    python -m pytest

## Safety
- Database opened read-only, plus an allow-list of read operations
- One statement per call, 50 rows returned, 3 second query timeout
- At most 5 model turns per question; SQL errors go back to the model to fix
- Each tool call is logged

## Limitations
- No login or rate limit: local use only
- Query results are sent to your model provider: use only data you may share
- These limits are for a demo, not a hardened sandbox
- The sample data is randomly generated
