"""Spark tests run on the Colab machine; without PySpark they are not collected."""

from importlib.util import find_spec

import pytest


if find_spec("pyspark") is None:
    collect_ignore_glob = ["test_*.py"]


@pytest.fixture(scope="session")
def spark():
    from src.pipeline.session import spark_session

    session = spark_session()
    yield session
    session.stop()
