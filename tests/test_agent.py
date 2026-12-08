import json
from types import SimpleNamespace as NS

import pytest

from app import agent, db


@pytest.fixture
def path(tmp_path):
    p = str(tmp_path / "shop.db")
    db.seed(p)
    return p


def sql(path, query):
    return agent.call_tool(path, "run_sql", json.dumps({"query": query}))


@pytest.mark.parametrize("query", [
    "DELETE FROM orders", "DROP TABLE orders", "UPDATE products SET price = 0",
    "SELECT 1; DELETE FROM orders", "ATTACH DATABASE 'x.db' AS x", "PRAGMA query_only=0",
    "WITH x AS (SELECT 1) DELETE FROM orders", "",
])
def test_unsafe_sql_blocked(path, query):
    assert "error" in sql(path, query)
    assert sql(path, "SELECT COUNT(*) FROM orders")["rows"] == [[500]]


def test_row_limit(path):
    result = sql(path, "SELECT * FROM orders")
    assert len(result["rows"]) == db.MAX_ROWS and result["truncated"]


def test_slow_query_stopped(path, monkeypatch):
    monkeypatch.setattr(db, "TIMEOUT_SECONDS", 0.1)
    endless = "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM c) SELECT SUM(x) FROM c"
    assert "interrupted" in sql(path, endless)["error"]


def test_bad_arguments(path):
    assert "error" in agent.call_tool(path, "run_sql", "not json")
    assert "error" in agent.call_tool(path, "other", "{}")


class Message(NS):
    def model_dump(self, **_):
        return {"role": "assistant"}


def tool_message(query):
    call = NS(id="1", function=NS(name="run_sql", arguments=json.dumps({"query": query})))
    return Message(content=None, tool_calls=[call])


def fake_client(replies):
    def create(**_):
        return NS(choices=[NS(message=next(replies))])
    return NS(chat=NS(completions=NS(create=create)))


def test_agent_recovers_from_error(path):
    replies = iter([tool_message("SELECT nope FROM orders"),
                    tool_message("SELECT COUNT(*) FROM orders"),
                    Message(content="500 orders", tool_calls=None)])
    out = agent.run_agent(fake_client(replies), "m", path, "How many orders?")
    assert out["answer"] == "500 orders"
    assert set(out["seconds"]) == {"model", "database"}
    assert "error" in out["steps"][0]["result"]
    assert out["steps"][1]["result"]["rows"] == [[500]]


def test_agent_stops_at_step_limit(path):
    replies = iter([tool_message("SELECT 1")] * 10)
    out = agent.run_agent(fake_client(replies), "m", path, "loop")
    assert len(out["steps"]) == agent.MAX_STEPS


def test_web_page_and_schema(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    monkeypatch.setattr(main, "DB_PATH", str(tmp_path / "web.db"))
    client = TestClient(main.app)
    assert "Data Analyst Agent" in client.get("/").text
    tables = client.get("/schema").json()
    assert [(t["name"], t["rows"]) for t in tables] == [("orders", 500), ("products", 5)]
    assert not list(tmp_path.glob("*.tmp"))
