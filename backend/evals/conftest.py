import pytest


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "eval: RAGAS evaluation tests (require OpenAI API and running services)"
    )
