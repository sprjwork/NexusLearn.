# Flashcard App UI Design Research

## Apps Studied
**Anki** (desktop) · **Quizlet** (web/mobile) · **Brainscape** (web/mobile) · **AnkiMobile** (iOS) · **SpaceRep** (modern SRS)

---

## 1. Anki (2006–Present) — "Function Over Form"

**Philosophy:** "Nothing on screen exists unless it helps you remember."

### Visual Identity
- **Canvas:** Pale, neutral grey — reads as a tool, not a brand
- **Card:** Single white card, centred, plain sans-serif text
- **Answer reveal:** Front stays in place, thin horizontal rule separates front from back
- **Colour:** Rationed to meaning only — blue (new), red (learning), green (due for review)
- **Buttons:** Qt-style — thin borders, faint gradients, modest corners
- **Rating buttons:** "Again, Hard, Good, Easy" in a plain row, each with next interval printed above

### Key Design Strengths
- **The four-rating row with intervals is the heart of the interface.** It shows the consequence of your choice before you make it. Transferable to any SRS UI.
- **Distraction-free by design.** No brand colours flooding the window, no illustration, no decorative header.
- **Built for long daily sessions.** Learners use it for months/years — the interface must stay calm and consistent.
- **FSRS algorithm integration** (2023) updated the scheduler without requiring any interface change.

### Weaknesses / Criticisms
- Interface feels dated and uninviting to new users
- Steep learning curve — "UI is very unintuitive"
- Inconsistent with expected OS behavior
- "Functional" starts to feel grey and mismatched after long sessions
- No visual delight — it's purely utilitarian

---

## 2. Quizlet — "The Flashcard as Hero"

**Philosophy:** Flashcard motif drives every visual. Cards mid-flip is the brand identity.

### Visual Identity
- **Colors:** Purple-blue brand (`#4255FF`) on white (`#ffffff`) canvas, cool grey text (`#282E3E`)
- **Background:** Soft blue-white (`#F6F7FB`) — calm, distraction-free study environment
- **Cards:** White with 12–16px radius, soft purple-tinted shadows, 1px soft border
- **Buttons:** 12px radius, 200px pill on filled buttons
- **Typography:** Hurme Geometric (custom font), bold geometric type
- **Shadows:** Subtle `rgba(40,46,62,0.1)` — gentle elevation, not dramatic depth

### Study Mode UI
- **Progressive disclosure:** Study mode shows one card at a time, nothing else
- **Progress bar:** Thin line above card, shows position (e.g., "8 / 24")
- **Tap to flip:** 600ms 3D `rotateY` flip animation — the defining interaction
- **Swipe gestures:** Right = "Know" (green), Left = "Still learning" (orange)
- **Tab indicators:** Orange count on left edge, green on right — visual deck progress
- **Gear icon:** Settings for shuffle, restart, etc.

### Key Design Strengths
- **The 600ms flip animation is the emotional core.** It makes studying feel tactile and satisfying.
- **"Show, don't tell" onboarding.** Cards flip and peek to teach interaction without instructions.
- **Smooth, natural animation.** Feels like a deck of real cards — tilt, flip, peek.
- **Progressive disclosure.** Study mode is a full-screen card — no sidebars, no menus.
- **Learn mode adapts to performance.** Dynamic difficulty based on how you rate each card.
- **Keyboard shortcuts:** Space = flip, → = Know, ← = Still learning

### Weaknesses / Criticisms
- Many features now behind Quizlet Plus paywall
- Can feel "dense" with too many study modes
- Some features locked — basic flashcards are free but Learn/Test modes are premium

---

## 3. Brainscape — "Confidence Over Grades"

**Philosophy:** "Give learners meaningful control, while removing unnecessary configuration."

### Visual Identity
- **Colors:** Clean, modern palette — white background, green accent for correct, orange for incorrect
- **Cards:** Large, centered, generous white space around content
- **Typography:** Clean sans-serif, large and legible

### Study Mode UI
- **1–5 Confidence Scale:** After revealing the answer, rate how well you knew it (1 = not at all, 5 = totally). This is the central UX mechanic.
- **Confidence-based repetition:** Weak knowledge returns more frequently; strong knowledge is spaced further apart
- **Study mode:** Clean, full-screen card — one card at a time, no distractions
- **Active recall first:** You must retrieve the answer, reveal, then rate — mandatory interaction

### Key Design Strengths
- **1–5 scale is simpler than Anki's 4-button system.** Less cognitive load per decision.
- **Confidence-based repetition is intuitive.** You know how well you knew it — the app handles the scheduling.
- **Clean, mobile-first design.** Great for on-the-go review.
- **Customizable study controls** available but hidden behind settings — progressive disclosure done right.

### Weaknesses / Criticisms
- 1–5 scale is less precise than SM-2/FSRS algorithms
- Can feel clunky with large decks
- Limited card formats (no cloze deletions)
- Bulk editing and reorganizing is slow

---

## 4. AnkiMobile (iOS) — "Native Desktop, Mobile"

**Philosophy:** Power features, native feel, but interface changes have been divisive.

### Recent UI Changes (2025–2026)
- **New review screen:** Large floating capsule-style top bar → slim flat bar (iOS 26)
- **Top bar hidden:** Card background now reaches top of screen, no band behind status bar
- **Browse redesigned:** Faster search, rebuilt card rows, flags/marks clearer at a glance
- **Refreshed icons, spacing, typography** across Decks, Stats and Study Options
- **Compact mode:** Label-free display for simpler view

### Criticisms
- Recent changes made interface "much much worse" — eye-burning white panels
- Removed Slate/Dark/Black bar styles (contrast issues)
- Settings page turned from a full page into a small scrollable box
- Choice buttons made smaller and in gloomy colors
- "For this price, the app feels clunky"
- "No clear way to flip flashcards (or it's buried deep in the settings)"

---

## 5. SpaceRep (Modern SRS Alternative) — "Built for 2025"

**Philosophy:** Modern, intuitive interface with powerful spaced repetition underneath.

### Design Principles
- **Minimalism is king.** Card + reveal button + rate buttons. That's it. No menus, no ads, no toolbars.
- **Clear progress indicators.** Cards due count, session duration estimate, trending graph.
- **Effortless card creation.** Near-zero friction to add a new card.
- **Smart defaults.** Works out of the box — no configuration needed.
- **Progressive disclosure.** Advanced settings hidden behind a simple interface.
- **Flexible card templates.** Visual editor — no coding.

---

## 6. Flashcard UI Design Principles (Synthesized)

### Principle 1: Card-First, Full Screen
**Every app does this.** During study mode, the card is the entire screen. No sidebars, no headers, no extra chrome. The card IS the interface.

### Principle 2: The Flip is Emotional
Quizlet's 600ms 3D flip is the single most important interaction in flashcard design. It creates:
- A sense of **tactile reality** (feels like a real card)
- A **pacing mechanism** (the delay gives you time to mentally prepare)
- **Anticipation** (what's on the other side?)
- **Satisfaction** (the animation completes with a clean snap)

### Principle 3: Progressive Disclosure for Ratings
- **First reveal:** Just "Show Answer" — minimal friction
- **After reveal:** Rating buttons appear with context (intervals, confidence scale)
- **Never show all options upfront.** Don't make users choose a mode, difficulty, and rating all at once.

### Principle 4: Progress Is Invisible Until Needed
- Thin progress bar (not a chunky one)
- Small count indicator (e.g., "8 / 24")
- Edge tabs or dots for quick reference
- **Never let progress UI compete with the card content.**

### Principle 5: Rating Systems — Trade Study
| System | Apps | Pros | Cons |
|--------|------|------|------|
| 4-button (Again/Hard/Good/Easy) | Anki | Shows interval consequence | 4 choices, complex |
| 3-button (Again/Good/Easy) | Quizlet, AnkiMobile | Simpler, faster | Less nuance |
| 5-point confidence | Brainscape | Intuitive, one scale | Less precise |
| Binary (Know/Still Learning) | Quizlet Learn | Fastest | No nuance |

### Principle 6: Keyboard/Gesture Support
- **Space** = flip card (universal standard)
- **Arrow keys** = navigate / rate
- **Swipe** = rate on mobile (right = know, left = unknown)
- These make study sessions feel fluid and uninterrupted

### Principle 7: Minimal Chrome During Review
The review screen should have:
1. The card (front or back) — center stage
2. A reveal button (or tap-to-flip)
3. Rating buttons (after reveal)
4. A subtle progress indicator

**Everything else** (settings, deck list, stats) lives outside the review screen.

---

## 7. What This Means for NexusLearn Flashcards

### Current State vs. Best-in-Class

| Aspect | NexusLearn (Now) | Best-in-Class (Quizlet/Anki) |
|--------|------------------|------------------------------|
| Card size | Fills content area, tight padding | Centered, generous white space, large text |
| Flip animation | None (hide/show) | 600ms 3D rotateY |
| Rating buttons | Inline, mixed colors | Pill-shaped, color-coded, with interval hint |
| Progress | Date label at top | Thin progress bar + count (8/24) |
| Keyboard support | None | Space=flip, 1-4=rate |
| Context | Top bar with mode/difficulty selectors | Clean card-only screen, settings hidden |
| Card content | Plain text | Large, centered, readable |

### Recommended Changes (Prioritized)

1. **Add 3D flip animation** — This is the #1 thing that makes flashcard apps feel good. The 600ms rotateY animation is non-negotiable for a good flashcard experience.

2. **Make cards larger and centered** — More padding, larger font (20-24px for the question), generous line height. The card should dominate the screen.

3. **Rating buttons as pills, color-coded** — Again (red), Hard (orange), Good (green), Easy (blue). Each shows its interval above the button (like Anki's strength).

4. **Thin progress bar** — 2-3px height at the top of the card area, filled with accent color. Shows "8 / 24" count.

5. **Keyboard shortcuts** — Space = flip, 1 = Again, 2 = Hard, 3 = Good, 4 = Easy. Power users will love this.

6. **Remove top bar during review** — No mode/difficulty selectors during the actual flashcard session. Those belong in a pre-study screen.

7. **Edge color tabs** — Small colored strips on the left/right edges showing remaining cards (orange for due, green for mastered).

### What NOT to Change
- **Spaced repetition algorithm** (SM-2) — works fine
- **Deck/topic organization** — fine as is
- **Card creation flow** — works fine, just improve visual polish
