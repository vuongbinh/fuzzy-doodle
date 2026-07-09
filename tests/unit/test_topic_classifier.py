import pytest
from src.core.enums import TopicCategory
from src.nlp.topic_classifier import TopicClassifier

def test_topic_classifier_individual():
    classifier = TopicClassifier()
    
    # Technology
    tech_text = "Học máy và trí tuệ nhân tạo đang thay đổi thế giới công nghệ phần mềm."
    assert classifier.classify(tech_text) == TopicCategory.TECHNOLOGY
    
    # Weather
    weather_text = "Dự báo thời tiết ngày mai có mưa giông diện rộng tại Nam Bộ."
    assert classifier.classify(weather_text) == TopicCategory.WEATHER
    
    # Sports
    sports_text = "Trận đấu bóng đá tối nay giữa hai đội tuyển quốc gia rất kịch tính."
    assert classifier.classify(sports_text) == TopicCategory.SPORTS
    
    # Empty / Unclassified
    assert classifier.classify("") == TopicCategory.OTHER
    assert classifier.classify("Abcxyz") == TopicCategory.OTHER

def test_topic_classifier_batch():
    classifier = TopicClassifier()
    texts = [
        "Công nghệ blockchain và ứng dụng.",
        "Cơn bão số 3 đang áp sát đất liền.",
        "Thông tin tuyển sinh đại học năm học mới."
    ]
    
    results = classifier.classify_batch(texts)
    
    assert len(results) == 3
    assert results[0] == TopicCategory.TECHNOLOGY
    assert results[1] == TopicCategory.WEATHER
    assert results[2] == TopicCategory.EDUCATION
