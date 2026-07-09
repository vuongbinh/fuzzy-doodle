import re
from src.core.enums import RiskLevel
from src.core.models import RiskResult, RiskSignal
from src.utils.config import load_config
from src.utils.helpers import setup_logger

logger = setup_logger("scam_detector")

class ScamDetector:
    """Scam risk signal detection combining regex rules and ML model prediction."""

    def __init__(self) -> None:
        self.use_rules = True
        self.use_ml = False
        self.ml_model_path = None
        self.ml_model = None
        self.thresholds = {"low": 0.3, "medium": 0.6, "high": 0.8}
        
        # Load config
        try:
            config = load_config()
            sd_cfg = config.get("scam_detection", {})
            self.use_rules = sd_cfg.get("use_rules", True)
            self.use_ml = sd_cfg.get("use_ml", False)
            self.ml_model_path = sd_cfg.get("ml_model_path")
            self.thresholds = sd_cfg.get("risk_thresholds", self.thresholds)
            
            # Load ML model if configured
            if self.use_ml and self.ml_model_path:
                import os
                if os.path.exists(self.ml_model_path):
                    from src.models.baseline import BaselineClassifier
                    self.ml_model = BaselineClassifier.load(self.ml_model_path)
                    logger.info(f"Loaded scam classifier model from {self.ml_model_path}")
                else:
                    logger.warning(f"Scam classifier model not found at {self.ml_model_path}. ML disabled.")
                    self.use_ml = False
        except Exception as e:
            logger.warning(f"Failed to load scam detector configuration ({e}). Rules-only active.")
            self.use_ml = False

        # Scam keywords categories for rule-based matching
        self.scam_rules = {
            "urgent_action": [
                "xác minh ngay", "khẩn cấp", "ngay lập tức", "yêu cầu xác thực", 
                "nhấp ngay", "truy cập ngay", "click ngay", "hạn chót"
            ],
            "threats": [
                "khóa tài khoản", "phong tỏa", "ngừng hoạt động", "bị khóa", 
                "tạm khóa", "bị hủy", "truy tố", "phạt tù", "xử phạt hành chính"
            ],
            "prize_bait": [
                "trúng thưởng", "quà tặng miễn phí", "nhận thưởng", "giải đặc biệt", 
                "nhận tiền miễn phí", "mã giảm giá khủng", "tặng củ", "phần quà miễn phí"
            ],
            "credentials_request": [
                "cung cấp otp", "nhập mật khẩu", "gửi otp", "chia sẻ otp", 
                "mã giao dịch", "đăng nhập lại", "cung cấp số thẻ", "số ccv"
            ],
            "money_transfer": [
                "chuyển khoản gấp", "nạp tiền", "chuyển tiền", "phí kích hoạt", 
                "tiền cọc", "lệ phí thủ tục", "vào tài khoản"
            ],
            "suspicious_link": [
                "http://", "https://"  # Flagged if paired with other scam cues
            ],
            "impersonation": [
                "giả danh", "mạo danh", "bộ công an", "công an quận", "viện kiểm sát",
                "tòa án nhân dân", "ngân hàng nhà nước", "tổng đài hỗ trợ", "cskh"
            ]
        }

    def detect(self, text: str | None) -> RiskResult:
        """Detects scam risk signals in the text and returns a structured RiskResult."""
        if not isinstance(text, str) or not text.strip():
            return RiskResult(risk_type="scam", risk_level=RiskLevel.LOW, confidence=0.0)

        signals = []
        score = 0.0
        
        # Segment text into sentences to extract precise evidence
        raw_sentences = re.split(r'(?<=[.!?])\s+', text)
        sentences = [s.strip() for s in raw_sentences if s.strip()]

        matched_categories = set()
        
        # 1. Rule-based signal check
        if self.use_rules:
            for category, keywords in self.scam_rules.items():
                for sentence in sentences:
                    sentence_lower = sentence.lower()
                    for keyword in keywords:
                        # Find occurrences of the keyword in the sentence
                        if keyword in sentence_lower:
                            # Avoid duplicate signals of same type in same sentence
                            if not any(s.signal_type == category and s.evidence_text == sentence for s in signals):
                                signals.append(RiskSignal(
                                    signal_type=category,
                                    evidence_text=sentence,
                                    description=f"Detected keyword '{keyword}' related to '{category}'"
                                ))
                                matched_categories.add(category)
            
            # Simple scoring based on unique matched categories
            num_matches = len(matched_categories)
            if num_matches >= 3:
                score = 0.9  # High risk
            elif num_matches == 2:
                score = 0.6  # Medium-high boundary
            elif num_matches == 1:
                score = 0.4  # Medium-low boundary
            else:
                score = 0.1  # Low risk

        # 2. ML model prediction (optional fallback/hybrid scoring)
        if self.use_ml and self.ml_model:
            try:
                # Average rule score with ML predicted probability
                ml_prob = self.ml_model.predict_proba([text])[0][1] # Probability of positive (scam) class
                score = (score + ml_prob) / 2.0
            except Exception as e:
                logger.warning(f"ML scam prediction failed ({e}). Using rule-based score.")

        # Determine risk level from final score and thresholds
        if score >= self.thresholds["high"]:
            risk_level = RiskLevel.HIGH
        elif score >= self.thresholds["medium"]:
            risk_level = RiskLevel.MEDIUM
        else:
            risk_level = RiskLevel.LOW

        # Provide actionable advice based on detected signals
        user_advice = "Nội dung an toàn. Không có dấu hiệu lừa đảo đáng nghi ngờ."
        if risk_level == RiskLevel.HIGH:
            user_advice = "CẢNH BÁO NGUY HIỂM: Tuyệt đối KHÔNG nhấp vào liên kết, không cung cấp mã OTP/mật khẩu, và không thực hiện bất kỳ giao dịch chuyển tiền nào theo yêu cầu."
        elif risk_level == RiskLevel.MEDIUM:
            user_advice = "CẢNH BÁO CẦN LƯU Ý: Nội dung chứa các dấu hiệu đáng nghi (như yêu cầu xác thực khẩn cấp hoặc trúng thưởng). Hãy kiểm chứng lại qua các kênh chính thống của cơ quan/tổ chức."

        return RiskResult(
            risk_type="scam",
            risk_level=risk_level,
            confidence=round(score, 2),
            signals=signals,
            user_advice=user_advice
        )
