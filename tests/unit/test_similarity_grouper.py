import pytest
import numpy as np
from datetime import datetime
from unittest.mock import patch, MagicMock
from src.core.enums import SourceType
from src.core.models import ContentItem, StoryCluster
from src.nlp.similarity_grouper import SimilarityGrouper

@patch("sentence_transformers.SentenceTransformer")
def test_similarity_grouper_success(mock_transformer_class):
    # Setup mock transformer
    mock_model = MagicMock()
    mock_transformer_class.return_value = mock_model
    
    # We will pass 3 items
    # Item 1 and Item 2 are highly similar (cosine similarity = 0.98)
    # Item 3 is completely different (cosine similarity with others = 0.10)
    # We mock the encode function to return pre-computed unit vectors
    v1 = np.array([1.0, 0.0, 0.0])
    v2 = np.array([0.98, 0.2, 0.0]) # cos = 0.98
    v3 = np.array([0.1, 0.0, 0.99]) # cos = 0.10
    
    # Normalize to ensure unit length
    v1 /= np.linalg.norm(v1)
    v2 /= np.linalg.norm(v2)
    v3 /= np.linalg.norm(v3)
    
    mock_model.encode.return_value = np.array([v1, v2, v3])
    
    items = [
        ContentItem(id="item-1", source_type=SourceType.PASTED_TEXT, raw_text="A", clean_text="Nội dung A", submitted_at=datetime.now(), title="Tiêu đề A"),
        ContentItem(id="item-2", source_type=SourceType.PASTED_TEXT, raw_text="B", clean_text="Nội dung B", submitted_at=datetime.now(), title="Tiêu đề B"),
        ContentItem(id="item-3", source_type=SourceType.PASTED_TEXT, raw_text="C", clean_text="Nội dung C", submitted_at=datetime.now(), title="Tiêu đề C")
    ]
    
    grouper = SimilarityGrouper()
    clusters = grouper.group(items)
    
    # Expect 2 clusters:
    # Cluster 1: [item-1, item-2] (grouped because similarity = 0.98 > 0.75)
    # Cluster 2: [item-3] (isolated because similarity = 0.10 < 0.75)
    assert len(clusters) == 2
    
    # Check cluster details
    grouped_cluster = next(c for c in clusters if "item-1" in c.content_ids)
    assert "item-2" in grouped_cluster.content_ids
    assert grouped_cluster.similarity_score >= 0.95 # Marked as duplicate/very similar
    
    isolated_cluster = next(c for c in clusters if "item-3" in c.content_ids)
    assert len(isolated_cluster.content_ids) == 1
