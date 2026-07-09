import streamlit as st
from src.core.enums import SourceType, RiskLevel, TopicCategory
from src.pipelines.analyze import AnalysisPipeline

# Set page config
st.set_page_config(
    page_title="TrustBrief - Điểm Tin Sáng & Cảnh Báo Tin Giả",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS for modern premium UI
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;700&display=swap');
    
    html, body, [class*="css"] {
        font-family: 'Outfit', sans-serif;
    }
    
    .main-title {
        font-size: 3rem;
        font-weight: 700;
        background: linear-gradient(135deg, #FF4B4B 0%, #852DF6 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 0.5rem;
    }
    
    .sub-title {
        font-size: 1.2rem;
        color: #888888;
        margin-bottom: 2rem;
    }
    
    .card {
        background: rgba(255, 255, 255, 0.05);
        backdrop-filter: blur(10px);
        padding: 1.5rem;
        border-radius: 12px;
        border: 1px solid rgba(255, 255, 255, 0.1);
        margin-bottom: 1.5rem;
    }
    
    .badge {
        padding: 0.3rem 0.6rem;
        border-radius: 6px;
        font-size: 0.85rem;
        font-weight: 600;
        display: inline-block;
        margin-right: 0.5rem;
    }
    
    .badge-tech { background-color: #852DF6; color: white; }
    .badge-economy { background-color: #0088FF; color: white; }
    .badge-politics { background-color: #FF5E00; color: white; }
    .badge-health { background-color: #00B050; color: white; }
    .badge-other { background-color: #555555; color: white; }
    
    .badge-high { background-color: #FF0000; color: white; }
    .badge-medium { background-color: #FFC000; color: black; }
    .badge-low { background-color: #00B050; color: white; }
    
    .risk-alert-box {
        background-color: rgba(255, 0, 0, 0.05);
        border-left: 5px solid #FF0000;
        padding: 1rem;
        border-radius: 4px;
        margin-bottom: 1rem;
    }
    
    .misinfo-alert-box {
        background-color: rgba(255, 192, 0, 0.05);
        border-left: 5px solid #FFC000;
        padding: 1rem;
        border-radius: 4px;
        margin-bottom: 1rem;
    }
    
    .story-title {
        font-size: 1.15rem;
        font-weight: 600;
        margin-bottom: 0.5rem;
    }
    
    .entity-tag {
        background-color: rgba(255, 255, 255, 0.1);
        padding: 0.2rem 0.5rem;
        border-radius: 4px;
        font-size: 0.85rem;
        margin-right: 0.4rem;
        margin-bottom: 0.4rem;
        display: inline-block;
    }
    
    .disclaimer {
        font-size: 0.8rem;
        color: #777777;
        margin-top: 3rem;
        border-top: 1px solid rgba(255, 255, 255, 0.1);
        padding-top: 1rem;
    }
</style>
""", unsafe_allow_html=True)

# Initialize pipeline
@st.cache_resource
def get_pipeline():
    return AnalysisPipeline()

pipeline = get_pipeline()

# Title banner
st.markdown("<h1 class='main-title'>🛡️ TrustBrief</h1>", unsafe_allow_html=True)
st.markdown("<p class='sub-title'>Hệ thống thu thập điểm tin sáng & Cảnh báo rủi ro tin giả tiếng Việt</p>", unsafe_allow_html=True)

# Session State for input rows
if "input_rows" not in st.session_state:
    st.session_state.input_rows = [{"type": "Text Input", "content": ""}]

# Sidebar controls
with st.sidebar:
    st.markdown("### 🛠️ Quản lý đầu vào")
    
    if st.button("➕ Thêm bài viết / liên kết", use_container_width=True):
        st.session_state.input_rows.append({"type": "Text Input", "content": ""})
        st.rerun()
        
    if len(st.session_state.input_rows) > 1:
        if st.button("➖ Xóa dòng cuối cùng", use_container_width=True):
            st.session_state.input_rows.pop()
            st.rerun()
            
    st.markdown("---")
    st.markdown("### ⚙️ Cấu hình hệ thống")
    st.caption("Ngưỡng cảnh báo scam: 0.60")
    st.caption("Ngưỡng trùng lặp tin tức: 0.75")
    st.caption("Mô hình embeddings: MiniLM-L12-v2")

# Main Input Section
st.markdown("### 📥 Nhập danh sách bài viết hoặc đường dẫn báo chí")
st.caption("Hệ thống tự động cào bài viết nếu nhập URL báo chí, và phân tích rủi ro tương ứng.")

formatted_inputs = []
for i, row in enumerate(st.session_state.input_rows):
    st.markdown(f"**Bài viết #{i + 1}**")
    col1, col2 = st.columns([1, 4])
    with col1:
        row_type = st.selectbox(
            "Loại đầu vào",
            ["Text Input", "URL"],
            key=f"type_{i}"
        )
        st.session_state.input_rows[i]["type"] = row_type
    with col2:
        if row_type == "URL":
            row_content = st.text_input(
                "Đường dẫn bài viết (URL)",
                placeholder="https://example.com/tin-tuc-sang-nay",
                key=f"content_{i}"
            )
        else:
            row_content = st.text_area(
                "Nội dung bài viết",
                placeholder="Dán nội dung tin tức tiếng Việt tại đây...",
                key=f"content_{i}",
                height=100
            )
        st.session_state.input_rows[i]["content"] = row_content

    # Format for pipeline execution
    if row_content.strip():
        src_type = SourceType.URL if row_type == "URL" else SourceType.PASTED_TEXT
        formatted_inputs.append({
            "content_type": src_type,
            "content": row_content.strip()
        })

st.markdown("---")

# Run Pipeline trigger
if st.button("🛡️ CHẠY PHÂN TÍCH HỆ THỐNG", type="primary", size="large", use_container_width=True):
    if not formatted_inputs:
        st.warning("Vui lòng điền nội dung hoặc URL bài viết trước khi chạy phân tích.")
    else:
        with st.spinner("Đang trích xuất nội dung và chạy phân tích NLP toàn diện..."):
            try:
                # Execute pipeline orchestration
                results = pipeline.run(formatted_inputs)
                
                st.session_state.results = results
                st.success("Phân tích hoàn tất thành công!")
            except Exception as e:
                st.error(f"Lỗi thực thi hệ thống: {e}")

# Results Display Section
if "results" in st.session_state:
    res = st.session_state.results
    
    st.markdown("## 📊 KẾT QUẢ BẢN TIN SÁNG (DIGEST)")
    
    # 1. TOP STORIES AND READING ORDER
    st.markdown("### 📰 Bản tin chọn lọc & Thứ tự đọc khuyến nghị")
    for story in res.digest.top_stories:
        # Match analysis result to show detail
        matching_ar = next((r for r in res.analysis_results if r.content_id == story.content_id), None)
        
        # Get appropriate badge color based on topic
        topic_name = story.topic.value.upper()
        badge_cls = "badge-other"
        if story.topic == TopicCategory.TECHNOLOGY:
            badge_cls = "badge-tech"
        elif story.topic == TopicCategory.ECONOMY:
            badge_cls = "badge-economy"
        elif story.topic == TopicCategory.POLITICS:
            badge_cls = "badge-politics"
        elif story.topic == TopicCategory.HEALTH:
            badge_cls = "badge-health"
            
        with st.container():
            st.markdown(f"""
            <div class='card'>
                <div class='story-title'>
                    <span class='badge {badge_cls}'>{topic_name}</span> 
                    Top {story.rank}: {matching_ar.headline_consistency.explanation if matching_ar else 'Bản tin sáng'}
                </div>
                <p style='margin-top: 0.5rem;'><strong>Tóm tắt một câu:</strong> {story.summary}</p>
            </div>
            """, unsafe_allow_html=True)
            
            # Show details in expander
            if matching_ar:
                with st.expander("🔍 Chi tiết phân tích bài viết"):
                    st.markdown("**Điểm tin chính:**")
                    for kp in matching_ar.summary.key_points:
                        st.markdown(f"- {kp}")
                    
                    st.markdown("---")
                    col_scam, col_mis = st.columns(2)
                    with col_scam:
                        st.markdown(f"**Rủi ro Scam:** {matching_ar.scam_risk.risk_level.value.upper()}")
                        st.caption(matching_ar.scam_risk.user_advice)
                    with col_mis:
                        st.markdown(f"**Rủi ro Tin giả (Misinfo):** {matching_ar.misinfo_risk.risk_level.value.upper()}")
                        st.caption(matching_ar.misinfo_risk.user_advice)

    # 2. RISK ALERTS
    st.markdown("### ⚠️ Cảnh báo rủi ro & Tin giả tiềm ẩn")
    if not res.digest.risk_alerts:
        st.info("Không phát hiện bất kỳ dấu hiệu rủi ro lừa đảo hoặc tin giả nghiêm trọng nào trong dữ liệu bản tin sáng.")
    else:
        for alert in res.digest.risk_alerts:
            matching_ar = next((r for r in res.analysis_results if r.content_id == alert.content_id), None)
            
            alert_class = "risk-alert-box" if alert.risk_type == "scam" else "misinfo-alert-box"
            badge_color = "badge-high" if alert.risk_level == RiskLevel.HIGH else "badge-medium"
            
            st.markdown(f"""
            <div class='{alert_class}'>
                <strong>[CẢNH BÁO {alert.risk_type.upper()}]</strong> 
                <span class='badge {badge_color}'>{alert.risk_level.value.upper()}</span>
                Phát hiện dấu hiệu rủi ro: '{alert.top_signal}' tại bài viết {alert.content_id[:8]}
            </div>
            """, unsafe_allow_html=True)
            
            if matching_ar:
                with st.expander(f"📍 Xem bằng chứng chi tiết bài viết {alert.content_id[:8]}"):
                    risk_obj = matching_ar.scam_risk if alert.risk_type == "scam" else matching_ar.misinfo_risk
                    st.write(f"**Lời khuyên:** {risk_obj.user_advice}")
                    st.write("**Các dấu hiệu đã bắt giữ:**")
                    for sig in risk_obj.signals:
                        st.info(f"**[{sig.signal_type}]** {sig.description}\n\n*Bằng chứng:* \"{sig.evidence_text}\"")

    # 3. STORY CLUSTERS & DUPLICATES
    st.markdown("### 🧬 Nhóm bài viết & Phát hiện trùng lặp")
    if not res.story_clusters:
        st.caption("Không đủ số lượng bài viết hợp lệ để thực hiện gom cụm.")
    else:
        for cluster in res.story_clusters:
            dup_badge = " [CÓ TRÙNG LẶP]" if len(cluster.content_ids) > 1 else ""
            with st.container():
                st.markdown(f"""
                <div class='card'>
                    <div class='story-title'>📌 Cụm chủ đề: {cluster.title} {dup_badge}</div>
                    <p>Số lượng bài viết trong cụm: <strong>{len(cluster.content_ids)}</strong> | Độ tương đồng nội bộ: <strong>{cluster.similarity_score}</strong></p>
                    <p style='font-size: 0.85rem; color: #888;'>Danh sách mã bài viết thuộc cụm: {', '.join(cluster.content_ids)}</p>
                </div>
                """, unsafe_allow_html=True)

    # 4. ENTITY SUMMARY
    st.markdown("### 🏷️ Tổng hợp thực thể nổi bật")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown("**👤 Nhân vật (Persons)**")
        persons = res.digest.entity_summary.get("persons", [])
        if persons:
            for p in persons:
                st.markdown(f"<span class='entity-tag'>{p}</span>", unsafe_allow_html=True)
        else:
            st.caption("Không phát hiện thực thể Nhân vật.")
    with col2:
        st.markdown("**🏢 Tổ chức (Organizations)**")
        orgs = res.digest.entity_summary.get("organizations", [])
        if orgs:
            for o in orgs:
                st.markdown(f"<span class='entity-tag'>{o}</span>", unsafe_allow_html=True)
        else:
            st.caption("Không phát hiện thực thể Tổ chức.")
    with col3:
        st.markdown("**📍 Địa danh (Locations)**")
        locs = res.digest.entity_summary.get("locations", [])
        if locs:
            for loc in locs:
                st.markdown(f"<span class='entity-tag'>{loc}</span>", unsafe_allow_html=True)
        else:
            st.caption("Không phát hiện thực thể Địa danh.")

# Disclaimer footer
st.markdown("""
<div class='disclaimer'>
    <strong>⚠️ CẢNH BÁO TỪ CHỐI TRÁCH NHIỆM (DISCLAIMER):</strong><br>
    Hệ thống TrustBrief hoạt động dựa trên các thuật toán xử lý ngôn ngữ tự nhiên (NLP) và thống kê heuristics để đưa ra dự đoán và phân loại tự động. 
    Các kết quả phân tích về tin giả (misinformation), rủi ro lừa đảo (scam) và tính nhất quán chỉ mang tính chất tham khảo học thuật/thử nghiệm hỗ trợ, 
    không đại diện cho phán quyết pháp lý hoặc kết luận cuối cùng của bất kỳ cơ quan chức năng nào. Người dùng cần đối chiếu cẩn thận thông tin với các nguồn chính thống trước khi thực hiện hành vi liên quan.
</div>
""", unsafe_allow_html=True)
