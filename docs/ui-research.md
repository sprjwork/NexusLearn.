# NexusLearn UI/UX Design Research

## Executive Summary

Research of top-tier desktop apps (Linear, Obsidian, Notion, Discord, VS Code, Anki) reveals consistent patterns for modern dark-themed educational software. The goal: make NexusLearn feel as polished and calm as these apps.

---

## 1. Design Principles from Top Apps

### Linear (Issue Tracker / Project Management)
**Source:** [Linear Design Refresh 2024-2026](https://linear.app/now/behind-the-latest-design-refresh)

- **"Don't compete for attention you haven't earned"** — Only the task at hand gets visual weight; navigation recedes
- **"Structure should be felt, not seen"** — Borders softened, fewer separators, rounded corners
- Calmer sidebar: dimmed compared to main content area
- Tabs more compact than full-width; smaller icons and text
- Reduced icon usage, removed unnecessary visual treatments (colored backgrounds)
- LCH-based color system (uniform perceptual lightness across hues)

### Obsidian (Note-taking)
**Source:** [Obsidian Community Themes](https://obsidian.md)

- **Three-tier sidebar depth:** Darkest = server/folder list, slightly lighter = channel/file list, lightest = content
- **Edge-to-edge sidebars** with minimal chrome
- **Colored icons** for different item types (notes, folders, images)
- **Capsule buttons** for navigation and actions
- **Frosted glass toolbar** for tabs and controls
- Focus mode: hides all UI chrome except content
- Text hierarchy through opacity, not size: `0.81` → `0.50` → `0.35`

### Notion (Workspace)
**Source:** [Notion Design System](https://www.notion.so)

- **Near-uniform background:** Sidebar and content share the same color
- **Thin outlines** on sidebars, not borders
- **Rounded tab pills** for active views
- **Capsule buttons** with subtle hover states
- **Status bar** = small rounded box (bottom-right), not a full bar
- Generous row heights for list items
- Calm dark mode: `#191919` background, `rgba(255,255,255,0.81)` primary text

### Discord (Communication)
**Source:** [Discord Design](https://discord.com)

- **Three-step surface depth:** `#1e1f22` → `#2b2d31` → `#313338` (dark theme)
- Dark-first design (designed for evening use)
- Color pops on dark backgrounds (accents, status indicators)
- Active item highlighted with accent color + subtle background change
- **Dark sidebar option** in light mode for grounding

### VS Code (Developer IDE)
**Source:** [VS Code UI Patterns](https://code.visualstudio.com)

- **Narrow left rail** for activity icons (~50px)
- **Explorer pane** for file/folder tree (~240px)
- **Main content area** takes remaining space
- Status bar at bottom (slim, contextual)
- Syntax-highlighted code blocks with distinct background
- Dark theme uses near-black `#1e1e1e` with layered surfaces

### Anki (Flashcards — direct competitor for NexusLearn)
**Source:** [Anki Desktop](https://apps.anki.dev)

- **Simple card flip animation** (2D flashcards)
- **Sm2 algorithm** for spaced repetition (same as NexusLearn uses)
- Dark mode: `#1e1e1e` background, `#2a2a2a` card backgrounds
- Color-coded due counts and progress
- **Keyboard-driven** workflow (number keys for rating)

---

## 2. Current NexusLearn UI Audit

### What Works ✅
- Dark theme color palette is solid (`#0E1117` background)
- Subject cards with hover states and mastery badges
- Dashboard with stats row and continue learning section
- Consistent color coding (green/yellow/red mastery levels)
- Flashcard rating system (Again/Hard/Good/Easy)

### What Needs Improvement 🔴

#### Chrome Overload
- Sidebar takes too much visual weight — it should recede
- Each view has a top bar with title + controls — Linear's principle: these should be compact
- Too many section headers with equal visual weight

#### Border/Border Density
- Every card has a visible border (`border_width=1, border_color=self.BORDERS`)
- Section containers all have borders and corner_radius=14
- Creates a "stack of cards" feeling instead of a unified interface

#### Typography Hierarchy
- Only two sizes used for most text (13 for primary, 11 for secondary)
- No size 9-10 for subtle labels, no size 18-22 for key stats
- All fonts are Segoe UI — could use weight variation (bold/light) for hierarchy

#### Color Usage
- Too many accent colors competing (indigo, purple, green, yellow, red, blue, orange)
- Each view defines its own color constants (dashboard has different accent than flashcards)
- No unified design token system

#### Layout Patterns
- Scrollable content frame (`main_canvas`) fills the entire content area — no visual separation from sidebar
- Cards use `padx=4, pady=4` — very tight spacing
- Stats row uses side-by-side tiles but no visual rhythm

---

## 3. Recommended Design System

### Color Palette (Unified Design Tokens)

| Token | Dark Mode | Purpose |
|-------|-----------|---------|
| `--bg-app` | `#0a0b0e` | Main window background |
| `--bg-sidebar` | `#0f1014` | Sidebar (darker than content) |
| `--bg-surface` | `#16181d` | Cards, panels, containers |
| `--bg-surface-hover` | `#1c1f26` | Hover states |
| `--bg-elevated` | `#1c1f26` | Elevated surfaces (modals, popovers) |
| `--border-subtle` | `#1e2028` | Dividers, card borders (very low contrast) |
| `--border-focus` | `#2a2e3a` | Active/selected states |
| `--text-primary` | `#e8eaed` | Body text, headings |
| `--text-secondary` | `#9aa0ab` | Subtitles, secondary info |
| `--text-muted` | `#5f6570` | Labels, hints, timestamps |
| `--accent` | `#6366f1` | Primary actions (indigo) |
| `--accent-hover` | `#818cf8` | Hover state for accent |
| `--success` | `#22c55e` | Mastery complete, correct |
| `--warning` | `#eab308` | In progress, caution |
| `--error` | `#ef4444` | Struggling, incorrect |
| `--info` | `#3b82f6` | Info, links |

**Key change:** One accent color (`#6366f1` indigo) used everywhere. Status colors (green/yellow/red) only for mastery/progress indicators.

### Surface Depth (3-Tier System)

```
Tier 0 (deepest): --bg-sidebar = #0f1014     ← Sidebar
Tier 1 (middle):  --bg-app = #0a0b0e          ← Main background
Tier 2 (lightest): --bg-surface = #16181d     ← Cards, panels
```

This creates depth without borders — the sidebar naturally recedes because it's darker.

### Typography Scale

| Element | Size | Weight | Color |
|---------|------|--------|-------|
| Page title | 24px | Bold | `--text-primary` |
| Section header | 15px | Medium | `--text-primary` |
| Card title | 14px | Medium | `--text-primary` |
| Body text | 13px | Regular | `--text-primary` |
| Secondary text | 12px | Regular | `--text-secondary` |
| Label / hint | 10px | Regular | `--text-muted` |

### Spacing System

| Token | Value | Usage |
|-------|-------|-------|
| `xs` | 4px | Pill buttons, tight spacing |
| `sm` | 8px | Card padding, list item spacing |
| `md` | 16px | Section padding, card gaps |
| `lg` | 24px | Between major sections |
| `xl` | 32px | Page margins |

### Corner Radius

| Element | Radius |
|---------|--------|
| Sidebar items | 6px (subtle) |
| Cards | 10px (medium) |
| Buttons | 8px (capsule-ish) |
| Pills/tags | 20px (full pill) |
| Modals/popovers | 12px |

---

## 4. Specific View Improvements

### Sidebar
- **Reduce width** from ~240px to ~220px
- **Darker background** than main content (creates depth via color, not borders)
- **Remove all vertical borders** — use background color difference
- **Active item:** subtle background highlight (`--bg-surface-hover`), not a border
- **Icons:** use Unicode emojis (current) but make them smaller and less saturated
- **Section labels** ("Dashboard", "Tools") in `--text-muted`, 10px, UPPERCASE with letter-spacing

### Dashboard View
- **Remove the `main_canvas` scroll frame** — let content flow directly
- **Stats row:** 4 tiles with no visible border, just surface color difference from background
- **Course cards:** remove border entirely, use only surface color + hover state
- **Mastery percentage:** make it more prominent (larger, colored pill)
- **Knowledge Overview:** replace text summary with a proper visual (stacked bars or donut chart)
- **Recent Activity:** use a list format with timestamps, not indented paragraphs

### Flashcards View
- **Remove top bar** with date — put session stats inline with the card
- **Card:** larger, centered, more white space (like Anki's clean flip card)
- **Rating buttons:** pill-shaped, color-coded (Again=red, Hard=orange, Good=green, Easy=blue)
- **Add keyboard shortcuts hint** (1=Again, 2=Hard, 3=Good, 4=Easy)
- **Progress bar** above the card (thin, 2px height, filled with accent color)

### Quiz View
- **Remove separate mode/difficulty selectors** from a top bar
- **Move selectors** into a collapsible panel above the question
- **Question card:** larger, more padding, centered layout
- **Submit button:** larger, more prominent (full width)
- **Results screen:** show score as a large circle/percentage, not just text

### Subject Detail View
- **Remove section borders**
- **Topic list:** row-based layout with mastery badge on the right
- **Progress bar** per topic (thin, inline)
- **Action buttons** (Study, Quiz) as small pill buttons next to each topic

---

## 5. Visual Design Patterns to Adopt

### Pattern 1: "Quiet Chrome"
Sidebar and top controls use the same background color family as the main content — just slightly different shades. No borders, no dividers. Visual separation comes from subtle color differences alone.

### Pattern 2: "Capsule Navigation"
Active view indicator is a small pill/badge, not a full-height highlighted column. Think Linear's tab bar or Notion's page tabs.

### Pattern 3: "Progress as Color"
Mastery levels shown as colored dots/badges, not text. Green = mastered, yellow = in progress, red = struggling. No percentages needed on individual items.

### Pattern 4: "Card-Only Content"
Main content uses cards on a slightly darker background. Cards have no borders — just surface color difference. On hover, surface gets slightly lighter.

### Pattern 5: "Action in Context"
Actions (buttons, links) appear only where needed, not in a persistent toolbar. Think "Review" button on a topic card, "Start Quiz" on the dashboard.

---

## 6. Implementation Priority

| Priority | Change | Effort | Impact |
|----------|--------|--------|--------|
| **P0** | Unified design tokens (colors) across all views | Low | High — instant visual consistency |
| **P0** | Remove all visible borders from cards/containers | Low | High — cleaner, more modern look |
| **P1** | Darker sidebar, lighter content (depth via color) | Low | High — better visual hierarchy |
| **P1** | Sidebar active state: background highlight only | Low | Medium — cleaner navigation |
| **P2** | Typography scale (9 sizes, consistent weights) | Medium | Medium — better readability |
| **P2** | Dashboard stats: remove borders, increase spacing | Medium | Medium — cleaner dashboard |
| **P3** | Flashcard card: centered, larger, Anki-style | Medium | Medium — better UX |
| **P3** | Keyboard shortcuts for flashcard rating | Low | Low-Medium — power user feature |
| **P4** | Progress bars / visual mastery indicators | Medium | Medium — better data visualization |
| **P4** | Subject detail: row-based topic list | Medium | Medium — cleaner organization |

---

## 7. References

1. [Linear: A calmer interface for a product in motion](https://linear.app/now/behind-the-latest-design-refresh) — 2026 design refresh principles
2. [Linear: How we redesigned the Linear UI](https://linear.app/now/how-we-redesigned-the-linear-ui) — 2024 redesign methodology
3. [Linear: Redesigning a dense dark UI](https://frontenddesignbasics.vercel.app/docs/cases/linear-redesign) — LCH color system, chrome reduction
4. [Obsidian Minimal Theme](https://community.obsidian.md/themes/minimal) — Distraction-free, customizable dark theme
5. [Obsidian Tahoe Theme](https://community.obsidian.md/themes/tahoe) — Mac-like, capsule buttons, frosted glass
6. [Discord UI Design Patterns](https://github.com/nexu-io/open-design/blob/main/design-systems/discord/DESIGN.md) — Three-tier surface depth, dark-first design
7. [Anki Desktop](https://apps.anki.dev) — Spaced repetition UI, card flip patterns
8. [VS Code UI Patterns](https://code.visualstudio.com) — Narrow activity bar, explorer pane, status bar
