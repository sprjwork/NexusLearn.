# NexusLearn Improvement Plan

> Benchmark: Ohmie (ohmie.io) + Obsidian Learning Ecosystem  
> Current: CustomTkinter + SQLite + VaultReader  
> Goal: Smoother UI, smarter learning, richer features

---

## 1. Ohmie Design Analysis

### What Ohmie Does Well
- **4-tab bottom navigation**: Home, Explore, Profile, Settings — always visible, one-tap access
- **Modular course cards**: Each course is a self-contained "university" with subject tiles
- **Progressive difficulty**: Courses unlock in sequence; each lesson has clear mastery levels
- **Instant feedback**: Every answer gets immediate visual + textual feedback with explanation
- **Streak gamification**: Daily streak counter, achievement badges, progress rings
- **Clean whitespace**: Lots of padding, large touch targets, minimal text density
- **Smooth transitions**: Page slides, card animations, haptic-like visual feedback on taps
- **Search-first Explore**: Filter subjects by topic, difficulty, completion status
- **Dark/light mode toggle**: In settings, persists across sessions

### What Makes Ohmie "Smooth"
1. **Bottom tab bar** — no sidebar hunting, thumb-friendly
2. **Card-based hierarchy** — courses → subjects → lessons, all visual
3. **Consistent component language** — same button/card/style everywhere
4. **Micro-interactions** — progress rings animate, cards scale on hover/tap
5. **No scroll fatigue** — single-column layouts, progressive reveal

---

## 2. Obsidian Learning Ecosystem Analysis

### Key Plugins & Features to Adapt

| Plugin | Core Feature | NexusLearn Adaptation |
|---|---|---|
| **Spaced Repetition** (official) | FSRS algorithm, SM2 fallback, cloze deletion, rich media, AnkiConnect export | Upgrade from basic SM2 to FSRS (better interval prediction) |
| **MemAI** | Importance weighting (1-5), familiarity tracking, "hard/easy" manual overrides | Add importance levels to topics/flashcards; let user weight what matters most |
| **LearnKit** | FSRS scheduling, text-to-speech, AI-assisted flashcard generation | TTS for flashcard reviews (pyttsx3); AI-assisted card generation from vault notes |
| **Quiz Generator** | Auto-generates quizzes from notes | Quiz auto-generation from vault content (already partially exists) |
| **Dataview / Bases** | Query structured data from markdown | Queryable progress stats; "show me all topics rated <3 in last 7 days" |
| **AnkiConnect** | Sync with Anki desktop/mobile | Export/import flashcards to/from Anki |

### What Obsidian SRS Does Better Than NexusLearn
- **FSRS algorithm**: More accurate interval prediction than basic SM2
- **Cloze deletion**: Fill-in-the-blank style cards (not just Q/A)
- **Importance weighting**: User marks topics as 1-5 importance; FSRS schedules high-importance topics more frequently
- **Familiarity tracking**: "Again/Hard/Good/Easy" + custom tags ("#needs-review")
- **Rich media cards**: Images, LaTeX, code blocks on flashcards
- **Review statistics**: Heatmap graph of review activity, retention rate %
- **Deck management**: Group cards into decks, filter by tags

---

## 3. Improvement Proposals (Prioritized)

### Phase 1: UI Smoothness & Navigation (Ohmie-inspired)

#### 3.1 Bottom Tab Navigation
**Current**: Left sidebar with expandable categories  
**Proposed**: Add a bottom tab bar (like Ohmie) for primary navigation:
- 🏠 Home (dashboard)
- 📚 Study (flashcards / review)
- 📝 Practice (quizzes)
- 📊 Progress (stats)
- ⚙️ Settings

**Why**: Thumb-friendly, reduces sidebar cognitive load, matches Ohmie's proven UX pattern.

**Implementation**:
- Add `ctk.CTkFrame` at bottom of main window
- 5 tab buttons with icons and labels
- Switch content pane when tab is clicked
- Keep sidebar as secondary nav (for subject navigation when deep in a course)

#### 3.2 Card-Based Dashboard Redesign
**Current**: Subject cards in scrollable frame with progress bars  
**Proposed**: Ohmie-style course cards:
- Each course = large card with icon, title, and progress ring (not bar)
- Hover: card lifts (shadow), shows "Continue" button
- Click: opens subject list (not detail view directly)
- "Continue Learning" section at top: shows due flashcards + next quiz topic

#### 3.3 Micro-Animations
- Page transitions: fade in/out (0.3s) instead of instant switch
- Button feedback: scale down 95% on click, snap back
- Progress rings: animate from 0 to target %
- Card hover: slight shadow increase + 2px lift
- Streak counter: pulse animation when updated

**Implementation**: CustomTkinter doesn't support native animations, so use a custom animation helper:
```python
def fade_widget(self, widget, target_alpha, duration_ms=300):
    """Fade a widget's opacity (works with CTk transparency)"""
    steps = 20
    delay = duration_ms / steps
    current = widget._fg_color if hasattr(widget, '_fg_color') else "white"
    # Use CTkAnimation or manual after() calls
```

#### 3.4 Color & Theme Polish
**Current**: CustomCTkTheme with dark mode  
**Proposed**: Ohmie-inspired palette:
- Primary: `#4F46E5` (indigo — like Ohmie's accent)
- Success: `#10B981` (emerald — correct answers)
- Warning: `#F59E0B` (amber — easy/review due)
- Danger: `#EF4444` (red — incorrect/blackout)
- Background: `#0F172A` (dark navy) / `#F8FAFC` (light)
- Card bg: `#1E293B` (dark) / `#FFFFFF` (light)

---

### Phase 2: Learning Algorithm Upgrades (Obsidian SRS-inspired)

#### 4.1 FSRS Algorithm Integration
**Current**: Basic SM2 (standard Anki 2.1 algorithm)  
**Proposed**: FSRS (Free Spaced Repetition Scheduler) — the algorithm used by the official Obsidian SRS plugin

**Why FSRS is better**:
- Uses **memory strength** and **difficulty** factors, not just ease factor
- Considers **time since last review** (SM2 ignores this)
- Predicts **forgetting curve** more accurately
- Requires ~50 reviews to calibrate (then self-improves)

**Implementation**:
- Add `fsrs` Python package (`pip install fsrs`)
- Convert SM2 data to FSRS format on first run
- New reviews use FSRS for interval prediction
- Keep SM2 as fallback for first 50 cards

```python
from fsrs import FSRS, FSRSConfig

# Initialize with default config (can be tuned later)
fsrs = FSRS(FSRSConfig())

# Review a card
review_params = fsrs.repeat(card_state)["today"]["learn"][0]
# Returns: next review interval, difficulty, stability, retrievability

# After reviewing, update with actual performance
ratings = {"Again": 1, "Hard": 3, "Good": 4, "Easy": 5}
card_state = fsrs.manual_review(card_state, ratings["Good"])
```

#### 4.2 Importance Weighting (MemAI-inspired)
**Current**: No concept of topic importance  
**Proposed**: Let user rate each topic's importance (1-5) in vault frontmatter:

```yaml
---
importance: 4  # 1=unimportant, 5=critical
familiarity: 0.7  # 0=new, 1=mastered
tags: [electromagnetics, exam-critical]
---
```

- FSRS adjusts intervals based on importance: high-importance topics review more often
- Dashboard highlights importance-5 topics with a badge
- "Focus Mode" filters to show only high-importance due cards

#### 4.3 Cloze Deletion Cards
**Current**: Q/A flashcards only  
**Proposed**: Support Obsidian-style cloze deletion:

```
The capital of France is {{c1::Paris}}.
Ohm's law: V = {{c1::I}} × {{c2::R}}
```

- Auto-generate cloze cards from vault notes (detect `{{c1::...}}` patterns)
- Show cloze as a fill-in-the-blank input field
- Multiple clozes per note = multiple cards

#### 4.4 Review Statistics & Retention Tracking
**Current**: Basic stats (quiz avg, exam avg, flashcard count)  
**Proposed**: Ohmie/Obsidian-style review dashboard:
- **Heatmap graph**: Monthly review activity (like GitHub contribution graph)
- **Retention rate %**: % of cards answered "Good" or "Easy"
- **Forgetting curve chart**: Plot of accuracy vs. days since review
- **Streak calendar**: Visual calendar showing study days
- **Predicted next review**: For each topic, show when it's next due

---

### Phase 3: Feature Additions (Ohmie + Obsidian)

#### 5.1 Search & Filter
**Current**: Subject dropdown in quiz mode  
**Propose**: Ohmie-style search bar:
- Search across all topics, subjects, and flashcard text
- Filter by: status (new/learning/review/mature), difficulty, due date, importance, tags
- Search bar in sidebar header (always visible)

#### 5.2 Achievement & Gamification
**Current**: Streak counter only  
**Proposed**: Ohmie-style achievement system:
- Badges: "First Quiz", "Week Streak", "Flashcard Master (100 cards)", "Perfect Score (3x)"
- Progress rings on dashboard for each course
- "Learning XP" — points earned per quiz, exam, flashcard review
- Level system: Beginner → Apprentice → Scholar → Expert → Master

#### 5.3 AI-Assisted Learning
**Current**: None  
**Proposed** (if API access available):
- Auto-generate flashcards from vault notes (like Obsidian LearnKit AI)
- Generate practice questions from note content
- Explain wrong answers with AI-generated explanations
- Adaptive quiz difficulty (AI adjusts based on performance)

#### 5.4 Text-to-Speech
**Current**: None  
**Proposed**: Read flashcards aloud during review:
- Use `pyttsx3` (offline, no API needed)
- Toggle on/off in settings
- Read both question and answer

#### 5.5 AnkiSync
**Current**: None  
**Proposed**: Export/import flashcards to/from Anki:
- Use AnkiConnect API (`localhost:8765`)
- Export due cards as `.anki2` or `.apkg`
- Import new cards from Anki decks
- Bidirectional sync

---

## 4. Implementation Priority

| Priority | Feature | Effort | Impact | Inspiration |
|---|---|---|---|---|
| **P0** | Color/theme polish + micro-animations | Low | High | Ohmie |
| **P0** | ✅ Card-based dashboard redesign | Medium | High | Ohmie |
| **P1** | FSRS algorithm integration | Medium | Very High | Obsidian SRS |
| **P1** | Importance weighting (frontmatter) | Low | High | MemAI |
| **P1** | Review statistics (heatmap, retention) | Medium | High | Obsidian SRS |
| **P2** | Bottom tab navigation | Medium | High | Ohmie |
| **P2** | Search & filter | Low | Medium | Ohmie |
| **P2** | Cloze deletion support | Medium | Medium | Obsidian SRS |
| **P3** | Achievements & gamification | Medium | Medium | Ohmie |
| **P3** | Text-to-Speech | Low | Medium | LearnKit |
| **P3** | AnkiSync export/import | Medium | Low | AnkiConnect |
| **P4** | AI-assisted learning | High | High | LearnKit AI |

---

## 5. Code Changes Summary

### New Files
- `ui/tab_bar.py` — Bottom tab navigation widget
- `ui/animation_helper.py` — CustomTkinter animation utilities
- `data/fsrs_adapter.py` — FSRS algorithm wrapper + SM2→FSRS migration
- `data/flashcard_generator.py` — Cloze detection + auto-flashcard generation
- `data/achievements.py` — Achievement tracking system

### Modified Files
- `main.py` — Add tab bar, apply new theme colors
- `ui/dashboard.py` — Redesign with course cards, progress rings, heatmap
- `ui/subject_detail.py` — Add importance rating, cloze support, search
- `ui/flashcards.py` — Integrate FSRS, add importance display, TTS toggle
- `ui/quiz.py` — Add search/filter, achievement popups
- `data/db.py` — Add `importance`, `familiarity`, `cloze_text`, `tags` columns; add FSRS review method; add achievement tracking
- `data/vault_reader.py` — Parse importance/familiarity from frontmatter; detect cloze patterns

### Database Schema Changes (db.py)
```sql
ALTER TABLE flashcards ADD COLUMN importance INTEGER DEFAULT 3;
ALTER TABLE flashcards ADD COLUMN familiarity REAL DEFAULT 0.0;
ALTER TABLE flashcards ADD COLUMN cloze_text TEXT DEFAULT '';
ALTER TABLE flashcards ADD COLUMN tags TEXT DEFAULT '';

ALTER TABLE flashcards ADD COLUMN fsrs_s REAL DEFAULT 0.0;      -- stability
ALTER TABLE flashcards ADD COLUMN fsrs_d REAL DEFAULT 1.0;       -- difficulty
ALTER TABLE flashcards ADD COLUMN fsrs_r REAL DEFAULT 1.0;       -- retrievability
ALTER TABLE flashcards ADD COLUMN fsrs_last_interval REAL DEFAULT 0.0;

CREATE TABLE IF NOT EXISTS achievements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    description TEXT,
    unlocked INTEGER DEFAULT 0,
    unlocked_at TEXT
);

CREATE TABLE IF NOT EXISTS learning_xp (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    activity_type TEXT NOT NULL,
    xp_earned INTEGER NOT NULL,
    date TEXT NOT NULL
);
```

---

## 6. Risk Assessment

| Risk | Mitigation |
|---|---|
| FSRS requires ~50 reviews to calibrate | Keep SM2 as fallback; gradually migrate cards |
| CustomTkinter has limited animation support | Use `after()` with opacity/color transitions; keep animations subtle |
| Bottom nav conflicts with sidebar | Sidebar becomes secondary (subject tree); bottom nav for primary sections |
| Cloze parsing may miss complex cases | Start simple (only `{{c1::...}}`), expand patterns over time |
| `fsrs` package may not support Python 3.14 | Test install; if incompatible, use `fsrs-rs` Python bindings or port algorithm manually |
| Theme changes may break existing UI | Test all pages after theme update; add theme migration script |

---

## 7. Next Steps (Recommended Order)

1. **P0a**: Update theme colors + add micro-animations to existing UI
2. **P0b**: Redesign dashboard with Ohmie-style course cards + progress rings
3. **P1a**: Test `pip install fsrs` — verify Python 3.14 compatibility
4. **P1a**: Implement FSRS adapter with SM2→FSRS migration
5. **P1b**: Add importance/familiarity to vault frontmatter + DB schema
6. **P1c**: Build review statistics view (heatmap + retention chart)
7. **P2**: Implement bottom tab navigation
8. **P2**: Add search & filter to quiz/flashcard modes
