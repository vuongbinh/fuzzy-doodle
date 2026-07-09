import re
from sklearn.feature_extraction.text import TfidfVectorizer
from src.core.models import HeadlineCheckResult
from src.utils.config import load_config
from src.utils.helpers import setup_logger

logger = setup_logger("headline_checker")

class HeadlineChecker:
    """Checks semantic consistency between an article's headline/title and its body text."""

    def __init__(self) -> None:
        self.threshold = 0.5
        try:
            config = load_config()
            hc_cfg = config.get("headline_check", {})
            self.threshold = hc_cfg.get("similarity_threshold", 0.5)
        except Exception as e:
            logger.warning(f"Failed to load headline checker configuration ({e}). Default threshold active.")

    def check(self, title: str | None, clean_text: str | None) -> HeadlineCheckResult:
        """Determines if the headline/title is consistent with the article body text."""
        if not isinstance(title, str) or not title.strip() or not isinstance(clean_text, str) or not clean_text.strip():
            return HeadlineCheckResult(
                is_consistent=True,
                divergence_score=0.0,
                explanation="Không có tiêu đề hoặc nội dung để kiểm tra tính nhất quán."
            )

        try:
            # Segment text into sentences to check max local similarity
            raw_sentences = re.split(r'(?<=[.!?])\s+', clean_text.strip())
            sentences = [s.strip() for s in raw_sentences if s.strip()]
            
            # Combine title + body sentences for vectorization
            all_documents = [title, clean_text] + sentences
            
            vectorizer = TfidfVectorizer()
            tfidf_matrix = vectorizer.fit_transform(all_documents)
            
            # Compute cosine similarity between title (idx 0) and entire body (idx 1)
            title_vector = tfidf_matrix[0]
            body_vector = tfidf_matrix[1]
            body_sim = float((title_vector * body_vector.T).toarray()[0][0])
            
            # Compute max cosine similarity between title and individual body sentences
            max_sentence_sim = 0.0
            if len(sentences) > 0:
                sentence_vectors = tfidf_matrix[2:]
                sentence_sims = (title_vector * sentence_vectors.T).toarray()[0]
                max_sentence_sim = float(max(sentence_sims)) if len(sentence_sims) > 0 else 0.0
                
            # Final similarity is the max of overall similarity and best sentence matching similarity
            final_similarity = max(body_sim, max_sentence_sim)
            divergence_score = round(1.0 - final_similarity, 2)
            
            # Bound score between 0.0 and 1.0
            divergence_score = max(0.0, min(1.0, divergence_score))
            
            is_consistent = divergence_score < self.threshold
            
            if is_consistent:
                explanation = "Tiêu đề nhất quán với nội dung bài viết."
            else:
                explanation = f"Tiêu đề và nội dung bài viết không nhất quán (độ lệch tương đồng {divergence_score}). Có dấu hiệu giật gân, nói quá hoặc lạc đề."
                
            return HeadlineCheckResult(
                is_consistent=is_consistent,
                divergence_score=divergence_score,
                explanation=explanation
            )
            
        except Exception as e:
            logger.warning(f"Error checking headline consistency: {e}")
            return HeadlineCheckResult(
                is_consistent=True,
                divergence_score=0.0,
                explanation="Tính nhất quán được giả định do lỗi phân tích kỹ thuật."
            )
