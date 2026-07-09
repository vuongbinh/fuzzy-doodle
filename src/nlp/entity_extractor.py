import re
from src.core.models import EntityResult
from src.utils.config import load_config

try:
    from underthesea import ner as underthesea_ner
    UNDERTHESEA_NER_AVAILABLE = True
except ImportError:
    UNDERTHESEA_NER_AVAILABLE = False

class EntityExtractor:
    """Named Entity Recognition module combining NLP libraries (underthesea) and regex patterns."""

    def __init__(self) -> None:
        try:
            self.config = load_config()
            ner_cfg = self.config.get("ner", {})
            self.use_regex = ner_cfg.get("use_regex_augmentation", True)
        except Exception:
            self.use_regex = True

    def extract(self, text: str | None) -> EntityResult:
        """Extracts person, organization, location, and structured entities from text."""
        if not isinstance(text, str) or not text.strip():
            return EntityResult()

        persons = []
        organizations = []
        locations = []
        dates = []
        times = []
        
        # 1. NLP-based extraction using underthesea if available
        if UNDERTHESEA_NER_AVAILABLE:
            try:
                ner_tuples = underthesea_ner(text)
                
                current_entity = []
                current_type = None  # "PER", "ORG", "LOC", "DAT"
                
                for word, pos, chunk, tag in ner_tuples:
                    # Clean underscores from word
                    word_clean = word.replace("_", " ").strip()
                    
                    if tag.startswith("B-"):
                        if current_entity and current_type:
                            self._save_nlp_entity(current_entity, current_type, persons, organizations, locations, dates)
                        current_entity = [word_clean]
                        current_type = tag.split("-")[1]
                    elif tag.startswith("I-") and current_type and tag.split("-")[1] == current_type:
                        current_entity.append(word_clean)
                    else:
                        if current_entity and current_type:
                            self._save_nlp_entity(current_entity, current_type, persons, organizations, locations, dates)
                        current_entity = []
                        current_type = None
                        
                # Save the last entity if remaining
                if current_entity and current_type:
                    self._save_nlp_entity(current_entity, current_type, persons, organizations, locations, dates)
                    
            except Exception:
                # Graceful fallback on internal model errors
                pass

        # 2. Regex-based extraction (Structured entities)
        emails = []
        phone_numbers = []
        urls = []
        money_amounts = []
        bank_names = []
        government_agencies = []

        if self.use_regex:
            # Emails
            email_pattern = r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+'
            emails = re.findall(email_pattern, text)
            
            # Phone numbers (Vietnamese and standard formats)
            phone_pattern = r'\b(?:\+?84|0)(?:3[2-9]|5[2689]|7[06-9]|8[1-9]|9[0-9])\d{7}\b|\b\d{10,11}\b'
            phone_numbers = re.findall(phone_pattern, text)
            
            # URLs
            url_pattern = r'https?://[^\s/$.?#].[^\s]*'
            raw_urls = re.findall(url_pattern, text)
            urls = [u.rstrip('.,?!;:') for u in raw_urls]
            
            # Money amounts (e.g. 50.000.000 đồng, 10 tỷ, 100 USD, 500k)
            money_pattern = r'\b\d+(?:[\.,]\d+)*\s*(?:triệu|tỷ|đồng|vnd|usd|k|củ|lít|tờ|vạn|đ)\b'
            money_amounts = re.findall(money_pattern, text, re.IGNORECASE)
            
            # Bank names (common Vietnamese banks)
            bank_keywords = [
                "Vietcombank", "Agribank", "Techcombank", "BIDV", "Vietinbank",
                "MB Bank", "VPBank", "Sacombank", "ACB", "TPBank", "VIB", "Shinhan"
            ]
            bank_pattern = r'(?i)\b(?:ngân hàng\s+(?:cp\s+)?(?:thương mại\s+)?(?:cổ phần\s+)?(?:á châu|đầu tư và phát triển|ngoại thương|nông nghiệp|quân đội|kỹ thương|công thương|sài gòn)|' + "|".join(bank_keywords) + r')\b'
            bank_names = re.findall(bank_pattern, text)
            
            # Government agencies
            gov_pattern = r'(?i)\b(?:bộ\s+(?:giáo dục|y tế|công an|tài chính|thông tin và truyền thông|tư pháp|ngoại giao|quốc phòng|giao thông vận tải|nông nghiệp và phát triển nông thôn)|ủy ban nhân dân|ubnd|sở\s+(?:giáo dục|y tế|công an|tài chính|tư pháp)|công an quận|công an thành phố|viện kiểm sát|tòa án nhân dân)\b'
            government_agencies = re.findall(gov_pattern, text)

        # Deduplicate while preserving order
        return EntityResult(
            persons=list(dict.fromkeys(persons)),
            organizations=list(dict.fromkeys(organizations)),
            locations=list(dict.fromkeys(locations)),
            dates=list(dict.fromkeys(dates)),
            times=list(dict.fromkeys(times)),
            money_amounts=list(dict.fromkeys(money_amounts)),
            phone_numbers=list(dict.fromkeys(phone_numbers)),
            urls=list(dict.fromkeys(urls)),
            emails=list(dict.fromkeys(emails)),
            bank_names=list(dict.fromkeys(bank_names)),
            government_agencies=list(dict.fromkeys(government_agencies))
        )

    def _save_nlp_entity(self, words: list[str], ent_type: str, persons: list, orgs: list, locs: list, dates: list) -> None:
        ent_str = " ".join(words).strip()
        if not ent_str:
            return
            
        if ent_type == "PER":
            persons.append(ent_str)
        elif ent_type == "ORG":
            orgs.append(ent_str)
        elif ent_type in ("LOC", "GPE"):
            locs.append(ent_str)
        elif ent_type in ("DAT", "DATE"):
            dates.append(ent_str)
