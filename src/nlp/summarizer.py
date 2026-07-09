import re
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from src.core.models import SummaryResult

class TextRankSummarizer:
    """Extractive text summarizer using the TextRank algorithm (PageRank on TF-IDF cosine similarity)."""

    def __init__(self, damping_factor: float = 0.85, max_iter: int = 50, tol: float = 1e-4) -> None:
        self.damping_factor = damping_factor
        self.max_iter = max_iter
        self.tol = tol

    def summarize(self, text: str | None, max_key_points: int = 5) -> SummaryResult:
        """Summarizes the input text by extracting key sentences using TextRank."""
        if not isinstance(text, str) or not text.strip():
            return SummaryResult(one_sentence="", key_points=[])
            
        # Segment text into sentences using underthesea if available, falling back to regex
        try:
            from underthesea import sent_tokenize
            sentences = [s.strip() for s in sent_tokenize(text) if s.strip()]
        except Exception:
            # Splitting by common Vietnamese punctuation markers, preserving trailing space boundaries
            raw_sentences = re.split(r'(?<=[.!?])\s+', text.strip())
            sentences = [s.strip() for s in raw_sentences if s.strip()]
        
        N = len(sentences)
        if N == 0:
            return SummaryResult(one_sentence="", key_points=[])
        if N == 1:
            return SummaryResult(one_sentence=sentences[0], key_points=[sentences[0]])
            
        try:
            # Build similarity matrix using TF-IDF representation of sentences
            vectorizer = TfidfVectorizer()
            tfidf_matrix = vectorizer.fit_transform(sentences)
            
            # Compute pairwise cosine similarity matrix
            # cosine_sim[i, j] = inner_product(v_i, v_j) / (norm(v_i) * norm(v_j))
            similarity_matrix = (tfidf_matrix * tfidf_matrix.T).toarray()
            
            # Zero out the diagonal to ignore self-similarity
            np.fill_diagonal(similarity_matrix, 0)
            
            # Build stochastic transition matrix (row stochastic)
            row_sums = similarity_matrix.sum(axis=1, keepdims=True)
            # Avoid division by zero warning by using a safe denominator
            row_sums_safe = np.where(row_sums > 0, row_sums, 1.0)
            transition_matrix = np.where(
                row_sums > 0,
                similarity_matrix / row_sums_safe,
                1.0 / N
            )
            
            # Power iteration to compute PageRank
            pr = np.ones(N) / N
            for _ in range(self.max_iter):
                pr_next = (1 - self.damping_factor) / N + self.damping_factor * transition_matrix.T.dot(pr)
                # Convergence check
                if np.linalg.norm(pr_next - pr, ord=1) < self.tol:
                    pr = pr_next
                    break
                pr = pr_next
                
            # Get index of best sentence for one-sentence summary
            best_idx = int(np.argmax(pr))
            one_sentence = sentences[best_idx]
            
            # Get top indices for key points
            actual_max_kps = min(max_key_points, N)
            top_indices = np.argsort(pr)[::-1][:actual_max_kps]
            
            # Sort top indices by their original appearance order for readability
            top_indices_ordered = sorted(top_indices.tolist())
            key_points = [sentences[idx] for idx in top_indices_ordered]
            
            return SummaryResult(
                one_sentence=one_sentence,
                key_points=key_points
            )
            
        except Exception:
            # Fallback to simple sentence truncation on failure (e.g. TF-IDF vocabulary errors)
            actual_max_kps = min(max_key_points, N)
            return SummaryResult(
                one_sentence=sentences[0],
                key_points=sentences[:actual_max_kps]
            )
