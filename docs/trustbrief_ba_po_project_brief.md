# TrustBrief — NLP-Based Morning News Summarization and Risk Detection

## 1. Project Overview

**TrustBrief** is a web service that helps users quickly catch up with news and public posts in the morning.

The system accepts news articles, e-paper content, online news links, or pasted social media posts, then produces a short structured digest. It also checks each content item for possible misinformation, misleading content, or scam signals.

The main goal is to reduce information overload and help users read news more safely and efficiently.

---

## 2. Business Problem

Users often read information from many sources every morning, including:

- E-paper articles
- Online news websites
- Facebook posts
- Shared messages
- Public social media content

This creates several problems:

1. Users spend too much time reading repeated or long content.
2. Important information is mixed with low-value or misleading content.
3. Scam posts and suspicious messages can look similar to normal news.
4. Users may not notice exaggerated headlines or unsupported claims.
5. Users need a quick, reliable summary before deciding what to read in detail.

---

## 3. Business Goal

Build a web service that can:

1. Summarize news articles and social posts into short, readable briefings.
2. Group related or duplicate stories.
3. Highlight important topics, people, places, dates, and organizations.
4. Detect potential scam signals.
5. Detect potential misinformation or misleading-news signals.
6. Explain why an item is considered risky.
7. Generate a morning digest that users can read quickly.

---

## 4. Proposed Product Name

**TrustBrief: Explainable Morning News Summarization and Scam Alert System**

Alternative names:

- MorningBrief
- NewsRadar
- BriefSafe
- InfoShield

---

## 5. Target Users

### 5.1 Primary Users

General users who want to quickly catch up with daily news in the morning.

### 5.2 Secondary Users

- Students
- Office workers
- Elderly users who may be more vulnerable to scams
- Users who read news from mixed sources such as Facebook and online newspapers

---

## 6. High-Level Business Flow

```text
User submits news links or pasted text
        ↓
System extracts and cleans content
        ↓
System analyzes each content item
        ↓
System summarizes the content
        ↓
System detects topic, entities, and duplicate stories
        ↓
System checks misinformation and scam risk
        ↓
System generates an explainable morning digest
        ↓
User reviews summary, risk alerts, and detailed evidence
```

---

## 7. MVP Scope

The MVP should focus on a manual-input workflow first.

### 7.1 In Scope

The MVP includes:

1. User can paste article URLs.
2. User can paste raw article text.
3. User can paste Facebook-style post text manually.
4. System extracts clean text from supported URLs.
5. System summarizes each content item.
6. System extracts key points.
7. System identifies topic/category.
8. System extracts important named entities.
9. System detects possible scam risk.
10. System detects possible misinformation or misleading-content risk.
11. System explains detected risk signals.
12. System groups duplicate or related stories.
13. System generates a morning digest.

### 7.2 Out of Scope for MVP

The MVP does not include:

1. Automatic Facebook scraping.
2. Login to user social media accounts.
3. Real-time news crawling from all websites.
4. Browser extension.
5. Mobile app.
6. Full factual verification against external trusted databases.
7. Personalized news recommendation engine.
8. Multilingual support beyond the selected MVP language.
9. Notification scheduling.
10. User account system, unless required by the development team.

---

## 8. Key Product Modules

## 8.1 Content Input Module

### Purpose

Allow users to submit content for analysis.

### Input Types

- News article URL
- Raw article text
- Social media post text
- Multiple items in one submission

### Expected Behavior

The user can submit 1 or more content items. The system stores each item as a separate content record.

### Required Fields

| Field | Description |
|---|---|
| Content title | Optional if pasted text, auto-extracted if URL |
| Content source | URL or manual input |
| Content body | Main article or post text |
| Submitted time | Time when user submits content |
| Source type | Article, e-paper, Facebook-style post, unknown |

---

## 8.2 Content Extraction and Cleaning Module

### Purpose

Convert raw URLs or pasted text into clean readable text.

### Expected Behavior

For URL input:

1. Fetch article page.
2. Extract title.
3. Extract main content.
4. Remove ads, navigation text, footers, and unrelated text.
5. Store clean article text.

For pasted text:

1. Normalize whitespace.
2. Remove repeated empty lines.
3. Detect whether the text looks like an article or social post.

### Open Point

Supported websites for URL extraction are not finalized. The team should confirm the initial supported source list.

---

## 8.3 Summarization Module

### Purpose

Generate short summaries so users can understand content quickly.

### Output

Each content item should include:

- One-sentence summary
- 3 to 5 key points
- Optional detailed summary

### Example Output

```text
Summary:
The article reports a new policy update that may affect university admission timelines.

Key points:
- The policy is expected to apply from the next admission cycle.
- Students may need to prepare additional documents.
- Universities are waiting for final guidance.
```

### Business Rule

The summary must not invent details that are not present in the original content.

---

## 8.4 Topic Classification Module

### Purpose

Classify content into a topic so the morning digest can be organized.

### Suggested Topic Categories

- Politics
- Economy
- Education
- Technology
- Health
- Weather
- Society
- Entertainment
- Sports
- Crime
- Scam / Warning
- Other

### Open Point

Final topic categories need confirmation. The list above is only a proposed starting point.

---

## 8.5 Named Entity Extraction Module

### Purpose

Identify important entities in the content.

### Entity Types

- Person
- Organization
- Location
- Date
- Time
- Money amount
- Phone number
- URL
- Email
- Bank name
- Government agency

### Example Output

```json
{
  "persons": ["Nguyen Van A"],
  "organizations": ["Ministry of Education"],
  "locations": ["Ho Chi Minh City"],
  "dates": ["July 9, 2026"],
  "urls": ["example.com"]
}
```

---

## 8.6 Duplicate and Related Story Grouping Module

### Purpose

Group content items that talk about the same event or highly similar topic.

### Expected Behavior

If multiple articles discuss the same story, the system should group them together and show one combined topic in the morning digest.

### Example

```text
Story Cluster: Heavy rain warning in Ho Chi Minh City

Related items:
- Article A
- Article B
- Facebook post C
```

### Business Value

This prevents users from reading repeated content from multiple sources.

---

## 8.7 Scam Risk Detection Module

### Purpose

Detect whether a content item contains scam-like signals.

### Scam Risk Levels

- Low
- Medium
- High

### Scam Signals

Examples of scam signals:

- Urgent call to action
- Suspicious link
- Prize or reward bait
- Request for OTP
- Request for password
- Request for bank account information
- Impersonation of bank, police, government, or delivery company
- Threat such as account lock or legal action
- Request to transfer money
- Unrealistic financial benefit

### Example Output

```text
Scam risk: High

Detected signals:
- Urgent wording: "xác minh ngay"
- Threat: "tài khoản sẽ bị khóa"
- Suspicious link detected
```

### Business Rule

The system should show this as a risk assessment, not as a legal or final judgment.

---

## 8.8 Misinformation / Misleading Content Risk Module

### Purpose

Detect whether a content item may be unreliable, misleading, exaggerated, or unsupported.

### Risk Levels

- Low
- Medium
- High

### Risk Signals

Examples:

- Emotional or exaggerated headline
- Headline does not match body content
- No clear source or author
- No date or unclear date
- Vague claims without evidence
- Extreme language
- Unsupported health, financial, or political claims
- Clickbait phrases
- Missing named entities for serious claims

### Example Output

```text
Misinformation risk: Medium

Detected signals:
- Headline uses exaggerated language.
- Main claim is vague.
- No clear source is mentioned.
```

### Important Limitation

The MVP does not perform full real-world fact-checking. It only detects risk signals based on NLP analysis.

---

## 8.9 Headline-Content Consistency Check

### Purpose

Detect whether a headline may exaggerate or misrepresent the article body.

### Example

Headline:

```text
Thousands panic after dangerous outbreak
```

Body:

```text
Three cases were reported. Officials said the risk remains low.
```

Expected output:

```text
Headline risk: Misleading / exaggerated

Reason:
The headline suggests large-scale panic, but the article body only reports three cases and states that the risk is low.
```

### Open Point

This feature requires the content item to have a headline. For pasted social posts without a headline, this check may be skipped.

---

## 8.10 Morning Digest Generation Module

### Purpose

Create a final user-friendly summary of all submitted content.

### Digest Should Include

1. Top important stories.
2. Short summary for each story.
3. Related stories grouped together.
4. Risk alerts.
5. Suggested reading order.
6. Key entities mentioned today.
7. Source list.

### Example Digest

```text
Morning Digest

Top Stories:
1. Education: New admission update announced.
2. Weather: Heavy rain expected in Ho Chi Minh City.
3. Technology: New AI tool released.

Risk Alerts:
- 1 item has high scam risk.
- 2 items have medium misinformation risk.

Suggested Reading:
1. Education update article
2. Weather warning article
3. Technology release article
4. Suspicious Facebook post - review with caution
```

---

## 9. Risk Score Explanation

Every risk score must include an explanation.

### Required Fields

| Field | Description |
|---|---|
| Risk type | Scam or misinformation |
| Risk level | Low, Medium, High |
| Confidence score | Optional percentage |
| Detected signals | List of matched risk signals |
| Evidence text | Sentence or phrase that triggered the signal |
| User advice | Simple caution message |

### Example

```json
{
  "risk_type": "scam",
  "risk_level": "high",
  "confidence": 0.91,
  "detected_signals": [
    "urgent_action",
    "account_lock_threat",
    "suspicious_link"
  ],
  "evidence": [
    "xác minh ngay",
    "tài khoản của bạn sẽ bị khóa"
  ],
  "user_advice": "Do not click the link or provide personal information before verifying the source."
}
```

---

## 10. User Roles

## 10.1 Guest User

Can:

- Paste text
- Paste URL
- Generate digest
- View risk analysis

Cannot:

- Save history
- Create scheduled morning brief
- Customize news preferences

## 10.2 Registered User

This role is not required for MVP unless confirmed.

Potential future capabilities:

- Save history
- Set preferred topics
- Schedule morning digest
- Manage trusted sources
- Receive notifications

---

## 11. Functional Requirements

## FR-001: Submit Content

The system shall allow users to submit one or more content items.

## FR-002: Support URL Input

The system shall allow users to submit article URLs from supported websites.

## FR-003: Support Pasted Text Input

The system shall allow users to paste raw article or social media text.

## FR-004: Extract Article Content

The system shall extract the title and main content from a submitted URL when possible.

## FR-005: Clean Text

The system shall clean extracted or pasted text before NLP processing.

## FR-006: Generate Summary

The system shall generate a short summary for each content item.

## FR-007: Generate Key Points

The system shall generate 3 to 5 key points for each content item.

## FR-008: Classify Topic

The system shall classify each content item into one topic category.

## FR-009: Extract Named Entities

The system shall extract important people, organizations, locations, dates, money amounts, URLs, phone numbers, and other relevant entities.

## FR-010: Group Related Stories

The system shall group similar or duplicate content items.

## FR-011: Detect Scam Risk

The system shall detect scam risk and assign a risk level.

## FR-012: Detect Misinformation Risk

The system shall detect misinformation or misleading-content risk and assign a risk level.

## FR-013: Explain Risk Signals

The system shall explain why a content item receives a risk score.

## FR-014: Generate Morning Digest

The system shall generate a combined digest from all submitted content.

## FR-015: Show Source Evidence

The system shall show source phrases or sentences that support risk detection.

## FR-016: Show Processing Limitation

The system shall inform users that risk detection is an assistant feature and not a final truth verification system.

---

## 12. Non-Functional Requirements

## NFR-001: Response Time

For MVP, the system should process 5 to 10 content items within an acceptable demo time.

Exact performance target is not confirmed.

## NFR-002: Explainability

Risk detection must include reasons and evidence.

## NFR-003: Accuracy

The system should avoid making unsupported claims in summaries or risk explanations.

## NFR-004: Security

The system should not execute unknown links or scripts from submitted URLs.

## NFR-005: Privacy

The system should not require users to connect personal social media accounts in the MVP.

## NFR-006: Maintainability

The NLP modules should be separated clearly so they can be improved independently.

Suggested modules:

- Content extractor
- Summarizer
- Entity extractor
- Topic classifier
- Similarity grouper
- Scam detector
- Misinformation detector
- Digest generator

---

## 13. Suggested System Architecture

```text
Frontend
  - Streamlit or React

Backend
  - FastAPI

Database
  - SQLite for MVP
  - PostgreSQL for future production version

NLP Services
  - Text extraction
  - Summarization
  - NER
  - Topic classification
  - Similarity grouping
  - Scam risk detection
  - Misinformation risk detection
  - Digest generation
```

---

## 14. Suggested MVP Technology Stack

| Area | Suggested Tool |
|---|---|
| Frontend | Streamlit for fastest demo |
| Backend | FastAPI |
| Database | SQLite |
| NLP preprocessing | spaCy / underthesea / regex |
| Vietnamese model | PhoBERT or multilingual transformer |
| Summarization baseline | TextRank |
| Advanced summarization | Transformer or LLM-based summarizer |
| Similarity grouping | Sentence embeddings + cosine similarity |
| Visualization | Simple cards, tables, and risk badges |

---

## 15. Suggested Data Model

## 15.1 ContentItem

```json
{
  "id": "content_001",
  "source_type": "url",
  "source_url": "https://example.com/article",
  "title": "Article title",
  "raw_text": "...",
  "clean_text": "...",
  "submitted_at": "2026-07-09T08:00:00+07:00",
  "language": "vi"
}
```

## 15.2 AnalysisResult

```json
{
  "content_id": "content_001",
  "summary": "...",
  "key_points": ["...", "..."],
  "topic": "Education",
  "entities": {
    "persons": [],
    "organizations": [],
    "locations": [],
    "dates": []
  },
  "scam_risk": {
    "level": "low",
    "score": 0.12,
    "signals": []
  },
  "misinformation_risk": {
    "level": "medium",
    "score": 0.61,
    "signals": ["exaggerated_headline"]
  }
}
```

## 15.3 Digest

```json
{
  "digest_id": "digest_001",
  "created_at": "2026-07-09T08:05:00+07:00",
  "top_stories": [],
  "risk_alerts": [],
  "story_clusters": [],
  "suggested_reading_order": []
}
```

---

## 16. Main User Stories

## US-001: Submit News Content

As a user, I want to paste news links or text so that the system can analyze them.

### Acceptance Criteria

- User can submit at least one content item.
- User can submit multiple items.
- System validates empty input.
- System shows an error if URL extraction fails.

---

## US-002: Read Short Summary

As a user, I want to see a short summary of each article so that I do not need to read the full content immediately.

### Acceptance Criteria

- Each content item has a summary.
- Each summary is short and readable.
- Each summary is based only on the submitted content.

---

## US-003: View Key Points

As a user, I want to see key points so that I can quickly understand the main details.

### Acceptance Criteria

- Each item shows 3 to 5 key points.
- Key points should not duplicate each other.

---

## US-004: View Risk Detection

As a user, I want to know whether an item may be a scam or misleading so that I can be more careful.

### Acceptance Criteria

- Each item shows scam risk.
- Each item shows misinformation risk.
- Each risk has Low, Medium, or High level.
- Medium and High risks include explanations.

---

## US-005: View Evidence

As a user, I want to see the phrases that caused risk detection so that I understand the result.

### Acceptance Criteria

- Risk explanation includes evidence phrases or sentences.
- Evidence should come from the submitted text.

---

## US-006: View Morning Digest

As a user, I want to receive a combined digest so that I can catch up quickly.

### Acceptance Criteria

- Digest lists top stories.
- Digest groups related stories.
- Digest highlights risk alerts.
- Digest suggests reading order.

---

## US-007: View Related Stories

As a user, I want related articles to be grouped so that I do not waste time reading repeated content.

### Acceptance Criteria

- Similar items are grouped.
- Each group has a topic title.
- User can see which items belong to the group.

---

## 17. Error and Edge Cases

## 17.1 URL Cannot Be Extracted

Expected behavior:

- Show a clear error message.
- Ask user to paste the article text manually.

## 17.2 Content Is Too Short

Expected behavior:

- Show message that the content is too short for reliable analysis.
- Skip summarization or provide limited analysis.

## 17.3 Content Has No Headline

Expected behavior:

- Skip headline-content consistency check.
- Continue other analysis.

## 17.4 Content Has Multiple Languages

Expected behavior:

- Detect primary language.
- Process only if supported.
- Show limitation if unsupported.

## 17.5 Duplicate Content Submitted

Expected behavior:

- Mark as duplicate.
- Avoid showing repeated summary in digest.

## 17.6 Scam and Misinformation Risk Conflict

Example:

- Scam risk: High
- Misinformation risk: Low

Expected behavior:

- Show both separately.
- Do not merge into one score.

## 17.7 Model Is Not Confident

Expected behavior:

- Show risk level as uncertain or low-confidence.
- Avoid strong wording.

Open point: final UI wording for low-confidence results needs confirmation.

---

## 18. Open Questions for Product Owner / Team

These points are not clear yet and should be confirmed before implementation.

1. What is the MVP language?
   - Vietnamese only?
   - English only?
   - Vietnamese and English?

2. Which input sources should be supported first?
   - Pasted text only?
   - News URLs?
   - RSS feeds?
   - Facebook-style manually pasted posts?

3. Are we allowed to crawl or scrape e-paper/news websites for this project?
   - If yes, which websites?
   - If no, should users paste content manually?

4. Should user accounts be included in MVP?
   - If no, digest history will not be saved.

5. Should the morning digest be generated manually by clicking a button, or automatically on a schedule?

6. Should the project detect fake news as a final truth judgment, or only misinformation risk signals?
   - Recommended: risk signals only.

7. Should the system support real external fact-checking?
   - Example: compare claims with trusted sources.
   - This is not included in the proposed MVP.

8. What risk labels should be used?
   - Low / Medium / High
   - Safe / Suspicious / Dangerous
   - Numeric score only

9. What topic categories should be finalized?

10. Should the system personalize the digest based on user interests?
    - Example: technology, finance, education, local news.

11. What is the expected number of content items per digest?
    - Example: 5, 10, 20 items.

12. What is the expected processing time for MVP demo?

13. Do we need an admin page to review model results and update rules?

14. Should the system store submitted content?
    - If yes, for how long?

15. Should sensitive content such as phone numbers, emails, and bank accounts be masked in the UI?

---

## 19. Recommended MVP Decision

Recommended initial MVP:

```text
Language: Vietnamese
Input: pasted text + article URL
Source support: manual input first, limited URL extraction second
Digest generation: manual button click
User account: not required
Risk detection: misinformation risk signals and scam risk signals
Fact-checking: not included
UI: Streamlit
Backend: FastAPI optional
Database: SQLite optional
```

---

## 20. Success Criteria

The MVP is considered successful if:

1. User can submit 5 to 10 news/post items.
2. System generates a readable morning digest.
3. System summarizes each item correctly enough for demo use.
4. System groups similar items.
5. System detects obvious scam examples.
6. System detects misleading or suspicious news examples.
7. System explains risk signals using evidence from the text.
8. System clearly separates scam risk from misinformation risk.
9. System avoids claiming that it can fully verify truth.
10. The demo clearly shows NLP value, not just UI value.

---

## 21. Future Enhancements

Possible future features:

1. RSS feed integration.
2. User account and saved digest history.
3. Scheduled morning digest.
4. Email or mobile notification.
5. Trusted source management.
6. External fact-checking integration.
7. Browser extension.
8. Mobile app.
9. Facebook or social media integration if legally and technically allowed.
10. Personalized topic ranking.
11. Cross-source claim comparison.
12. Trend detection across multiple days.
13. Admin dashboard for rule and model monitoring.

---

## 22. Final Notes

This project should be positioned as an NLP-based information assistant, not as a final authority on truth.

The strongest value is the combination of:

1. Summarization
2. Topic grouping
3. Named entity extraction
4. Scam risk detection
5. Misinformation risk detection
6. Explainable evidence

The MVP should stay focused on manual or limited-source input first. Automatic scraping and full fact-checking should be treated as future enhancements unless the team confirms they are required.
