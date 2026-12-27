import json
import logging
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from davai_pokuffaem.core.logs import JsonFormatter, RequestLogMiddleware


class Collector(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.setFormatter(JsonFormatter())
        self.lines: list[dict[str, object]] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(json.loads(self.format(record)))


@pytest.fixture
def collector() -> Iterator[Collector]:
    logger = logging.getLogger("davai_pokuffaem")
    handler = Collector()
    level = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    yield handler
    logger.removeHandler(handler)
    logger.setLevel(level)


def client() -> TestClient:
    app = FastAPI()
    app.add_middleware(RequestLogMiddleware)

    @app.get("/hello")
    def hello() -> str:
        logging.getLogger("davai_pokuffaem.test").info("inside")
        return "hi"

    return TestClient(app)


def test_every_log_line_of_a_request_carries_its_id(collector: Collector) -> None:
    response = client().get("/hello?token=secret")

    request_id = response.headers["x-request-id"]
    inside, access = collector.lines
    assert inside["message"] == "inside"
    assert inside["request_id"] == access["request_id"] == request_id
    assert (access["method"], access["path"], access["status"]) == ("GET", "/hello", 200)
    assert "secret" not in json.dumps(collector.lines)


def test_each_request_gets_its_own_id_and_ignores_the_callers(collector: Collector) -> None:
    app = client()

    first = app.get("/hello", headers={"X-Request-ID": "forged"}).headers["x-request-id"]
    second = app.get("/hello").headers["x-request-id"]

    assert first != second
    assert first != "forged"


@pytest.mark.parametrize("path", ["/boards/join/sEcReT", "/year/sEcReT", "/year/sEcReT/more"])
def test_a_link_that_opens_something_is_not_written_down(collector: Collector, path: str) -> None:
    client().get(path)

    [access] = collector.lines
    assert "sEcReT" not in json.dumps(access)
    assert str(access["path"]).startswith(("/boards/join/***", "/year/***"))
