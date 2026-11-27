import pytest
from lightrag.kg.shared_storage import finalize_share_data

from src.utils.config import load_config


@pytest.fixture(autouse=True)
def fresh_lightrag_state():
    """LightRAG keeps process-wide locks; each test starts without them."""
    yield
    finalize_share_data()


@pytest.fixture
def config():
    return load_config()
