import uuid
import numpy as np
from src.core.models import ContentItem, StoryCluster
from src.utils.config import load_config
from src.utils.helpers import setup_logger

logger = setup_logger("similarity_grouper")

class SimilarityGrouper:
    """Groups similar or duplicate ContentItem objects using sentence embeddings and cosine similarity."""

    def __init__(self) -> None:
        self.model_name = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
        self.threshold = 0.75
        self.model = None
        
        # Load config
        try:
            config = load_config()
            sim_cfg = config.get("similarity", {})
            self.model_name = sim_cfg.get("model_name", self.model_name)
            self.threshold = sim_cfg.get("threshold", self.threshold)
        except Exception as e:
            logger.warning(f"Failed to load similarity configuration ({e}). Defaults active.")

    def _lazy_init_model(self) -> None:
        """Loads the SentenceTransformer model on first usage to optimize startup time."""
        if self.model is None:
            try:
                from sentence_transformers import SentenceTransformer
                logger.info(f"Loading SentenceTransformer model: {self.model_name}")
                self.model = SentenceTransformer(self.model_name)
            except Exception as e:
                logger.error(f"Failed to load SentenceTransformer: {e}")
                raise

    def group(self, items: list[ContentItem]) -> list[StoryCluster]:
        """Groups list of ContentItem objects into StoryCluster objects."""
        if not items:
            return []
            
        N = len(items)
        if N == 1:
            item = items[0]
            cluster_title = item.title or (item.clean_text[:50] + "..." if len(item.clean_text) > 50 else item.clean_text)
            return [StoryCluster(
                cluster_id=str(uuid.uuid4()),
                title=cluster_title,
                content_ids=[item.id],
                similarity_score=1.0
            )]

        try:
            # 1. Initialize embedding model
            self._lazy_init_model()
            
            # 2. Extract texts and compute sentence embeddings
            texts = [item.clean_text for item in items]
            embeddings = self.model.encode(texts)
            
            # 3. Compute pairwise cosine similarity matrix
            # Normalize embeddings to unit vectors for direct dot product
            norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
            norms = np.where(norms > 0, norms, 1e-9)
            normalized_embeddings = embeddings / norms
            sim_matrix = np.dot(normalized_embeddings, normalized_embeddings.T)
            
        except Exception as e:
            # Rollback: on model loading/inference failure, put each item in its own cluster
            logger.warning(f"Embedding grouping failed ({e}). Falling back to single item clusters.")
            clusters = []
            for item in items:
                title = item.title or (item.clean_text[:50] + "..." if len(item.clean_text) > 50 else item.clean_text)
                clusters.append(StoryCluster(
                    cluster_id=str(uuid.uuid4()),
                    title=title,
                    content_ids=[item.id],
                    similarity_score=1.0
                ))
            return clusters

        # 4. Greedy clustering algorithm
        clusters = []
        assigned_indices = set()
        
        for i in range(N):
            if i in assigned_indices:
                continue
                
            # Start a new cluster with i as seed
            cluster_indices = [i]
            assigned_indices.add(i)
            
            # Find all other unassigned items that have similarity > threshold to seed i
            for j in range(i + 1, N):
                if j in assigned_indices:
                    continue
                if sim_matrix[i, j] >= self.threshold:
                    cluster_indices.append(j)
                    assigned_indices.add(j)
                    
            # Create StoryCluster
            cluster_items = [items[idx] for idx in cluster_indices]
            cluster_content_ids = [item.id for item in cluster_items]
            
            # Find the best title for the cluster (prefer non-empty title with longest length)
            best_title = None
            for item in cluster_items:
                if item.title and item.title.strip():
                    if best_title is None or len(item.title) > len(best_title):
                        best_title = item.title
            if not best_title:
                first_clean = cluster_items[0].clean_text
                best_title = first_clean[:50] + "..." if len(first_clean) > 50 else first_clean
                
            # Compute average pairwise similarity in cluster (exclude self-similarity)
            sz = len(cluster_indices)
            if sz > 1:
                # Average of similarities between elements in cluster
                pairwise_sims = []
                for a in range(sz):
                    for b in range(a + 1, sz):
                        idx_a = cluster_indices[a]
                        idx_b = cluster_indices[b]
                        pairwise_sims.append(sim_matrix[idx_a, idx_b])
                avg_similarity = float(np.mean(pairwise_sims))
            else:
                avg_similarity = 1.0
                
            clusters.append(StoryCluster(
                cluster_id=str(uuid.uuid4()),
                title=best_title,
                content_ids=cluster_content_ids,
                similarity_score=round(avg_similarity, 2)
            ))
            
        return clusters
