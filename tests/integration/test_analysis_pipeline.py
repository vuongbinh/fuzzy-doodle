import pytest
from datetime import datetime
from unittest.mock import patch, MagicMock
from src.core.enums import SourceType
from src.core.models import AnalysisResult, StoryCluster, Digest
from src.pipelines.analyze import AnalysisPipeline

@patch("src.extraction.extractor.trafilatura.fetch_url")
@patch("src.extraction.extractor.trafilatura.extract")
@patch("sentence_transformers.SentenceTransformer")
def test_analysis_pipeline_run_success(mock_transformer, mock_extract, mock_fetch):
    # Mock SentenceTransformer to return dummy embeddings
    mock_model = MagicMock()
    mock_transformer.return_value = mock_model
    mock_model.encode.return_value = [[1.0, 0.0], [0.0, 1.0]]
    
    # Mock URL extractor
    mock_fetch.return_value = "<html>Mock HTML</html>"
    mock_extract.return_value = '{"text": "Báo cáo tài chính của doanh nghiệp cho thấy lợi nhuận tăng trưởng tốt.", "title": "Báo cáo tài chính doanh nghiệp", "date": "2026-07-09"}'
    
    pipeline = AnalysisPipeline()
    
    # Mixed inputs: 1 pasted text, 1 URL
    inputs = [
        {"content_type": SourceType.PASTED_TEXT, "content": "Tin tặc đang phát tán mã độc tống tiền qua mạng xã hội dưới dạng cảnh báo bảo mật giả danh."},
        {"content_type": SourceType.URL, "content": "https://example.com/finance"}
    ]
    
    results = pipeline.run(inputs)
    
    # Check return values
    assert len(results.analysis_results) == 2
    assert len(results.story_clusters) >= 1
    assert isinstance(results.digest, Digest)
    
    # Check that individual analysis is done
    ar_text = results.analysis_results[0]
    ar_url = results.analysis_results[1]
    
    assert ar_text.topic is not None
    assert ar_text.summary.one_sentence != ""
    assert ar_url.topic is not None
    
def test_analysis_pipeline_partial_failure():
    # Setup pipeline where a URL fetch fails
    pipeline = AnalysisPipeline()
    
    inputs = [
        {"content_type": SourceType.PASTED_TEXT, "content": "Tin tặc đang phát tán mã độc tống tiền qua mạng xã hội."},
        {"content_type": SourceType.URL, "content": "https://example.invalid/error-url"}
    ]
    
    # Should complete without throwing exceptions
    results = pipeline.run(inputs)
    
    # item 1 should be analyzed successfully, item 2 is marked as unknown/failed but processed
    assert len(results.analysis_results) == 2
    assert results.analysis_results[1].summary.one_sentence == ""  # failed item has empty summary
