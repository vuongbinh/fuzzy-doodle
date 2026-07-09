import re
from src.core.enums import RiskLevel
from src.core.models import RiskResult, RiskSignal
from src.utils.config import load_config
from src.utils.helpers import setup_logger

logger = setup_logger("misinfo_detector")

class MisinfoDetector:
    """Misinformation risk signal detection combining heuristics and ML model prediction."""

    def __init__(self) -> None:
        self.use_heuristics = True
        self.use_ml = False
        self.ml_model_path = None
        self.ml_model = None
        self.thresholds = {"low": 0.3, "medium": 0.6, "high": 0.8}
        
        # Load config
        try:
            config = load_config()
            md_cfg = config.get("misinfo_detection", {})
            self.use_heuristics = md_cfg.get("use_heuristics", True)
            self.use_ml = md_cfg.get("use_ml", False)
            self.ml_model_path = md_cfg.get("ml_model_path")
            self.thresholds = md_cfg.get("risk_thresholds", self.thresholds)
            
            # Load ML model if configured
            if self.use_ml and self.ml_model_path:
                import os
                if os.path.exists(self.ml_model_path):
                    from src.models.baseline import BaselineClassifier
                    self.ml_model = BaselineClassifier.load(self.ml_model_path)
                    logger.info(f"Loaded misinfo classifier model from {self.ml_model_path}")
                else:
                    logger.warning(f"Misinfo classifier model not found at {self.ml_model_path}. ML disabled.")
                    self.use_ml = False
        except Exception as e:
            logger.warning(f"Failed to load misinfo detector configuration ({e}). Heuristics-only active.")
            self.use_ml = False

        # Misinfo indicators
        self.clickbait_keywords = [
            "sự thật kinh hoàng", "chưa từng có", "cực sốc", "bất ngờ", 
            "phải xem", "không thể tin nổi", "cực nóng", "rùng mình",
            "!!!", "???", "vỡ òa", "hé lộ", "bí mật động trời"
        ]
        
        self.sensational_keywords = [
            "cực kỳ nguy hiểm", "kinh hoàng", "chưa từng có", "tàn phá", 
            "gây sốc", "hoang mang", "kinh tởm", "sợ hãi", "chết người",
            "thảm họa", "động trời"
        ]
        
        self.vague_claim_keywords = [
            "đồn tai nhau", "tin đồn", "nghe nói", "rộ tin", "nguồn tin giấu tên", 
            "chưa kiểm chứng", "có thể là", "nghi vấn", "dự đoán rằng"
        ]
        
        # Attribution keywords that represent official/verified sources
        self.source_attribution_keywords = [
            "theo bộ", "cho biết", "tuyên bố", "nguồn từ", "báo cáo", 
            "công bố", "xác nhận", "thông cáo báo chí", "đại diện", "phát biểu",
            "theo thông tin từ"
        ]

    def detect(self, text: str | None, title: str | None = None) -> RiskResult:
        """Detects misinformation risk signals in the text and title, and returns a structured RiskResult."""
        if not isinstance(text, str) or not text.strip():
            return RiskResult(risk_type="misinformation", risk_level=RiskLevel.LOW, confidence=0.0)

        signals = []
        score = 0.0
        
        # Segment text into sentences to extract evidence
        raw_sentences = re.split(r'(?<=[.!?])\s+', text)
        sentences = [s.strip() for s in raw_sentences if s.strip()]

        matched_categories = set()

        if self.use_heuristics:
            # 1. Clickbait Headline Check (only if title is provided)
            if title:
                title_lower = title.lower()
                for kw in self.clickbait_keywords:
                    if kw in title_lower:
                        signals.append(RiskSignal(
                            signal_type="clickbait_headline",
                            evidence_text=title,
                            description=f"Title contains clickbait keyword/pattern '{kw}'"
                        ))
                        matched_categories.add("clickbait")
                        break

            # 2. Sensational/Extreme Language in Text Body
            for sentence in sentences:
                sentence_lower = sentence.lower()
                for kw in self.sensational_keywords:
                    if kw in sentence_lower:
                        if not any(s.signal_type == "sensational_language" and s.evidence_text == sentence for s in signals):
                            signals.append(RiskSignal(
                                signal_type="sensational_language",
                                evidence_text=sentence,
                                description=f"Sentence contains sensational keyword '{kw}'"
                            ))
                            matched_categories.add("sensational")

            # 3. Vague Claims/Rumors
            for sentence in sentences:
                sentence_lower = sentence.lower()
                for kw in self.vague_claim_keywords:
                    if kw in sentence_lower:
                        if not any(s.signal_type == "vague_claim" and s.evidence_text == sentence for s in signals):
                            signals.append(RiskSignal(
                                signal_type="vague_claim",
                                evidence_text=sentence,
                                description=f"Sentence contains rumor or vague claim keyword '{kw}'"
                            ))
                            matched_categories.add("vague_claim")

            # 4. Source Attribution Check
            # Check if there are no official source keywords in the text
            text_lower = text.lower()
            has_attribution = any(kw in text_lower for kw in self.source_attribution_keywords)
            # Only flag if there are other risk signals (to prevent flagging neutral short text)
            if not has_attribution and (matched_categories or len(sentences) >= 3):
                signals.append(RiskSignal(
                    signal_type="missing_source",
                    evidence_text=text[:150] + "...",
                    description="Text body lacks clear official source attribution (e.g. 'theo bộ', 'cho biết')"
                ))
                matched_categories.add("missing_source")

            # Scoring based on matched categories
            num_matches = len(matched_categories)
            if num_matches >= 3:
                score = 0.85
            elif num_matches == 2:
                score = 0.6
            elif num_matches == 1:
                score = 0.4
            else:
                score = 0.1

        # 5. ML model prediction
        if self.use_ml and self.ml_model:
            try:
                ml_prob = self.ml_model.predict_proba([text])[0][1]
                score = (score + ml_prob) / 2.0
            except Exception as e:
                logger.warning(f"ML misinfo prediction failed ({e}). Using heuristics score.")

        # Map score to RiskLevel
        if score >= self.thresholds["high"]:
            risk_level = RiskLevel.HIGH
        elif score >= self.thresholds["medium"]:
            risk_level = RiskLevel.MEDIUM
        else:
            risk_level = RiskLevel.LOW

        # Generate advice
        user_advice = "Nội dung trung lập, khách quan và không có tín hiệu phóng đại đáng ngờ."
        if risk_level == RiskLevel.HIGH:
            user_advice = "CẢNH BÁO CAO: Nội dung có nhiều dấu hiệu giật gân, thiếu nguồn chính thống hoặc tin đồn chưa kiểm chứng. Khuyên bạn nên đối chiếu kỹ với nguồn chính thống trước khi chia sẻ."
        elif risk_level == RiskLevel.MEDIUM:
            user_advice = "CẢNH BÁO TRUNG BÌNH: Nội dung sử dụng ngôn từ hơi phóng đại hoặc thiếu trích dẫn nguồn rõ ràng. Đọc giả nên cân nhắc."

        return RiskResult(
            risk_type="misinformation",
            risk_level=risk_level,
            confidence=round(score, 2),
            signals=signals,
            user_advice=user_advice
        )
