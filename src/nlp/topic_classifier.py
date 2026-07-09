from src.core.enums import TopicCategory
from src.utils.config import load_config
from src.utils.helpers import setup_logger

logger = setup_logger("topic_classifier")

class TopicClassifier:
    """Classifies text into one of the 12 TopicCategory values."""

    def __init__(self) -> None:
        self.method = "keyword"
        self.model_path = None
        self.model = None
        
        # Load configuration
        try:
            config = load_config()
            tc_cfg = config.get("topic_classification", {})
            self.method = tc_cfg.get("method", "tfidf_classifier")
            self.model_path = tc_cfg.get("model_path")
            
            # Load ML model if configured and exists
            if self.method == "tfidf_classifier" and self.model_path:
                import os
                if os.path.exists(self.model_path):
                    from src.models.baseline import BaselineClassifier
                    self.model = BaselineClassifier.load(self.model_path)
                    logger.info(f"Loaded topic classifier model from {self.model_path}")
                else:
                    logger.warning(f"Topic classifier model not found at {self.model_path}. Using keyword fallback.")
                    self.method = "keyword"
        except Exception as e:
            logger.warning(f"Failed to load topic classifier configuration ({e}). Using keyword fallback.")
            self.method = "keyword"

        # Initialize keyword dictionary for fallback classification
        self.keywords = {
            TopicCategory.POLITICS: [
                "chính trị", "bầu cử", "đảng", "nhà nước", "quốc hội", "chính phủ", 
                "ngoại giao", "thủ tướng", "chủ tịch nước", "hiến pháp", "nghị quyết"
            ],
            TopicCategory.ECONOMY: [
                "kinh tế", "tài chính", "chứng khoán", "tiền tệ", "doanh nghiệp", 
                "ngân hàng", "bất động sản", "lạm phát", "xuất khẩu", "nhập khẩu", 
                "cổ phiếu", "đầu tư", "doanh thu", "thương mại", "thị trường"
            ],
            TopicCategory.EDUCATION: [
                "giáo dục", "học sinh", "sinh viên", "trường học", "tuyển sinh", 
                "tốt nghiệp", "đại học", "thi cử", "bài thi", "giáo viên", "học tập",
                "học đường", "sách giáo khoa", "phổ thông"
            ],
            TopicCategory.TECHNOLOGY: [
                "công nghệ", "trí tuệ nhân tạo", "ai", "phần mềm", "ứng dụng", 
                "điện thoại", "máy tính", "mạng xã hội", "internet", "chip", 
                "vi điều khiển", "phần cứng", "blockchain", "thuật toán", "robot"
            ],
            TopicCategory.HEALTH: [
                "y tế", "sức khỏe", "bệnh", "bác sĩ", "bệnh viện", "dược phẩm", 
                "vắc xin", "điều trị", "lây nhiễm", "dịch bệnh", "khẩu trang",
                "thuốc", "bệnh nhân", "chăm sóc sức khỏe"
            ],
            TopicCategory.WEATHER: [
                "thời tiết", "mưa", "bão", "giông", "nắng", "nhiệt độ", "dự báo", 
                "áp thấp", "lũ lụt", "hạn hán", "khí hậu", "không khí lạnh"
            ],
            TopicCategory.SOCIETY: [
                "xã hội", "đời sống", "giao thông", "dân cư", "từ thiện", 
                "cộng đồng", "môi trường", "rác thải", "ô nhiễm", "đô thị"
            ],
            TopicCategory.ENTERTAINMENT: [
                "giải trí", "phim", "nhạc", "nghệ sĩ", "ca sĩ", "diễn viên", 
                "showbiz", "bài hát", "liveshow", "album", "rạp phim", "hòa nhạc"
            ],
            TopicCategory.SPORTS: [
                "thể thao", "bóng đá", "cầu lông", "quần vợt", "giải đấu", 
                "vận động viên", "vô địch", "trận đấu", "cúp", "olympic", "sea games",
                "đội tuyển", "ghi bàn", "huấn luyện viên"
            ],
            TopicCategory.CRIME: [
                "tội phạm", "công an", "cảnh sát", "vụ án", "bắt giữ", "xét xử", 
                "tòa án", "khởi tố", "tù giam", "cướp", "trộm", "giết người", "pháp luật"
            ],
            TopicCategory.SCAM_WARNING: [
                "cảnh giác", "lừa đảo", "giả danh", "chiếm đoạt tài sản", "scam", 
                "cảnh báo", "lừa tiền", "thủ đoạn lừa đảo", "mã độc", "cuộc gọi rác"
            ]
        }

    def classify(self, text: str | None) -> TopicCategory:
        """Classifies text into a single TopicCategory."""
        if not isinstance(text, str) or not text.strip():
            return TopicCategory.OTHER

        # 1. Use ML model if loaded successfully
        if self.method == "tfidf_classifier" and self.model:
            try:
                # Preprocess input text before model prediction
                from src.data.preprocess import preprocess_text
                cleaned = preprocess_text(
                    text,
                    lowercase=True,
                    remove_punctuation=True,
                    use_vietnamese_segmentation=True
                )
                pred = self.model.predict([cleaned])[0]
                # Return prediction if it matches enum value
                return TopicCategory(pred)
            except Exception as e:
                logger.warning(f"ML classification failed ({e}). Falling back to keyword classification.")

        # 2. Use keyword-based fallback classification
        text_lower = text.lower().replace("_", " ")
        
        # Count keyword occurrences for each category
        scores = {}
        for category, kw_list in self.keywords.items():
            count = 0
            for kw in kw_list:
                # Count occurrences using simple substring search
                count += text_lower.count(kw)
            if count > 0:
                scores[category] = count
                
        if not scores:
            return TopicCategory.OTHER
            
        # Get category with highest keyword frequency count
        best_category = max(scores, key=scores.get)
        return best_category

    def classify_batch(self, texts: list[str]) -> list[TopicCategory]:
        """Classifies a list of text strings efficiently."""
        return [self.classify(t) for t in texts]
