"""
Reads teaching data from the Obsidian vault.
Parses knowledge maps, dependency graphs, and weakness trackers.
"""
import re
import os
import json
from dataclasses import dataclass, field, asdict
from typing import Optional
from datetime import datetime
from data.keys import make_topic_id
from data.config import resolve_vault_path, resolve_teacher_files_path, resolve_physics_dir

@dataclass
class TopicMastery:
    name: str
    mastery: str  # 'green', 'yellow', 'red', 'white'
    coverage: str = ""
    notes: str = ""
    last_covered: str = ""
    baseline: str = ""               # vault's own rating, remembered once
    score: Optional[float] = None    # 0-100, None until there's evidence
    evidence: int = 0                # number of reviews behind the score
    topic_id: str = ""               # stable ID: "{subject}__{topic_name}"
    prerequisites: list = field(default_factory=list)  # topic prerequisites from dependency graph
    unlocks: list = field(default_factory=list)        # what this topic unlocks
    evidence_by_kind: dict = field(default_factory=dict)  # G12: {item_type: count}
    green_blockers: list = field(default_factory=list)    # G12: unmet green requirements

@dataclass
class PhysicsWeek:
    week_num: str  # e.g. "Week 01"
    title: str  # e.g. "Vectors"
    chapter: str  # e.g. "Chapter 2: Vectors"
    learning_objectives: list[str] = field(default_factory=list)
    key_concepts: list[str] = field(default_factory=list)
    file_path: str = ""  # relative path to Obsidian vault file

@dataclass
class SubjectArea:
    name: str
    course_id: str = ""
    description: str = ""  # Human-readable description
    topics: list[TopicMastery] = field(default_factory=list)
    dependencies: dict = field(default_factory=dict)  # topic -> prerequisites
    unlocks: dict = field(default_factory=dict)  # topic -> what it unlocks
    physics_weeks: list[PhysicsWeek] = field(default_factory=list)  # for Physics (PHY 2048)

@dataclass
class TeachingData:
    subjects: dict[str, SubjectArea] = field(default_factory=dict)
    weaknesses: list[dict] = field(default_factory=list)
    progress_log: list[dict] = field(default_factory=list)
    student_profile: dict = field(default_factory=dict)
    psychology: dict = field(default_factory=dict)
    preferences: dict = field(default_factory=dict)
    baseline: str = ""  # Raw text of enm knowledge.md

    def to_dict(self):
        return {
            'subjects': {k: asdict(v) for k, v in self.subjects.items()},
            'weaknesses': self.weaknesses,
            'progress_log': self.progress_log,
            'student_profile': self.student_profile,
            'psychology': self.psychology,
            'preferences': self.preferences,
            'baseline': self.baseline[:500] if self.baseline else "",
        }

    @staticmethod
    def from_dict(d):
        obj = TeachingData()
        if 'subjects' in d:
            obj.subjects = {k: SubjectArea(**v) for k, v in d['subjects'].items()}
        if 'weaknesses' in d:
            obj.weaknesses = d['weaknesses']
        if 'progress_log' in d:
            obj.progress_log = d['progress_log']
        if 'student_profile' in d:
            obj.student_profile = d['student_profile']
        if 'psychology' in d:
            obj.psychology = d['psychology']
        if 'preferences' in d:
            obj.preferences = d['preferences']
        if 'baseline' in d:
            obj.baseline = d['baseline']
        return obj


class VaultReader:
    """Parses Obsidian teacher files into structured data."""

    def __init__(self, vault_path: str = None):  # type: ignore
        if vault_path is None:
            vault_path = resolve_teacher_files_path()
            if vault_path is None:
                vault_path = r'C:\Users\sprje\Hermes_Work\Obsidian Vault\RW\Teacher Files'
        self.vault_path = vault_path
        self.raw_files = {}

    def _read_file(self, filename: str) -> str:
        path = os.path.join(self.vault_path, filename)
        try:
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read()
            self.raw_files[filename] = content
            return content
        except FileNotFoundError:
            return ""

    def parse_mastery_icon(self, icon: str) -> str:
        mapping = {
            '🟢': 'green', '🟡': 'yellow', '🔴': 'red', '⚪': 'white',
            'green': 'green', 'yellow': 'yellow', 'red': 'red', 'white': 'white',
        }
        return mapping.get(icon, 'white')

    def parse_knowledge_map(self) -> dict[str, SubjectArea]:
        """Parse 03 Knowledge Map.md into structured data."""
        content = self._read_file("03 Knowledge Map.md")
        if not content:
            return {}

        subjects = {}
        current_subject = None
        current_course = None
        in_other_topics = False

        for line in content.split('\n'):
            line = line.strip()

            # Track section boundaries
            if '## Other Topics' in line:
                in_other_topics = True
                continue

            # Detect course headers (em-dash format for semester courses)
            if '### ' in line and (' — ' in line or '—' in line):
                title = line.replace('### ', '').strip()
                # Extract course code and name
                parts = title.split(' — ')
                course_id = parts[0].strip() if parts else title
                description = ' — '.join(parts[1:]).strip() if len(parts) > 1 else ""
                current_course = {'id': course_id, 'name': title, 'topics': []}
                subjects[title] = SubjectArea(name=title, course_id=course_id, description=description)
                current_subject = subjects[title]

            # Also detect non-em-dash headers in "Other Topics" section
            elif in_other_topics and '### ' in line and '|' not in line and not line.startswith('>') and not line.startswith('---') and not line.startswith('|'):
                title = line.replace('### ', '').strip()
                if title:
                    # Try to extract a course code from the title
                    import re as _re
                    code_match = _re.match(r'([A-Z]{2,4}\s+\d{3,4})\s*[-—–]\s*(.*)', title)
                    if code_match:
                        course_id = code_match.group(1).strip()
                        description = code_match.group(2).strip()
                    else:
                        # Use the title itself as course_id and strip "(Self-Study)" for description
                        course_id = title
                        description = title.replace(' (Self-Study)', '').replace(' (Personal Interest)', '').strip()
                    subjects[title] = SubjectArea(name=title, course_id=course_id, description=description)
                    current_subject = subjects[title]

            # Parse table rows
            elif '|' in line and current_subject and 'Topic' not in line and '---' not in line:
                cells = [c.strip() for c in line.split('|') if c.strip()]
                if len(cells) >= 3:
                    topic_name = cells[0]
                    mastery_cell = cells[1]
                    mastery = self.parse_mastery_icon(mastery_cell)

                    coverage = cells[2] if len(cells) > 2 else ""
                    notes = cells[3] if len(cells) > 3 else ""

                    topic = TopicMastery(
                        name=topic_name,
                        mastery=mastery,
                        coverage=coverage,
                        notes=notes,
                        topic_id=make_topic_id(current_subject.name, topic_name),
                    )
                    current_subject.topics.append(topic)

        return subjects

    def parse_dependency_graph(self, subjects: dict) -> dict:
        """Parse 07 Concept Dependency Graph.md for prerequisites."""
        content = self._read_file("07 Concept Dependency Graph.md")
        if not content:
            return {}

        dependencies = {}
        current_domain = None
        in_tree = False
        tree_lines = []

        for line in content.split('\n'):
            # Detect domain headers
            if '## ' in line and 'Dependency Chain' in line:
                current_domain = line.replace('## ', '').replace('Dependency Chain', '').strip()
                in_tree = False
                continue

            # Detect ASCII tree blocks
            if line.strip() == '```':
                in_tree = not in_tree
                continue

            if in_tree:
                tree_lines.append(line)
                continue

            # Parse detailed dependency tables
            if '|' in line and 'Prerequisites' in line and 'Unlocks' in line:
                continue

            if '|' in line and current_domain and 'Prerequisites' not in line:
                cells = [c.strip() for c in line.split('|') if c.strip()]
                if len(cells) >= 3:
                    topic = cells[0]
                    prereqs_str = cells[1]
                    unlocks_str = cells[2]

                    prereqs = [p.strip() for p in prereqs_str.split(',')
                              if p.strip() and p.strip() != 'None']
                    unlocks = [u.strip() for u in unlocks_str.split(',')
                               if u.strip() and u.strip() != '']

                    dependencies[topic] = {
                        'prerequisites': prereqs,
                        'unlocks': unlocks,
                    }

        # Also parse tree format to extract domain
        if tree_lines and current_domain:
            for line in tree_lines:
                if line.strip() and not line.startswith('```'):
                    topic = line.replace('├──', '').replace('│   ', '').replace('└──', '').strip()
                    if topic and topic not in dependencies:
                        dependencies[topic] = {'prerequisites': [], 'unlocks': []}

        return dependencies

    def parse_weaknesses(self) -> list[dict]:
        """Parse 04 Weakness Tracker.md."""
        content = self._read_file("04 Weakness Tracker.md")
        if not content:
            return []

        weaknesses = []
        in_active = False
        in_historical = False
        in_patterns = False
        in_foundations = False

        for line in content.split('\n'):
            if 'Active Struggles' in line:
                in_active = True
                in_historical = in_patterns = in_foundations = False
                continue
            elif 'Historical Struggles' in line:
                in_active = False
                in_historical = True
                in_patterns = in_foundations = False
                continue
            elif 'Common Mistake Patterns' in line:
                in_active = in_historical = False
                in_patterns = True
                in_foundations = False
                continue
            elif 'Topic Prerequisites' in line:
                in_active = in_historical = in_patterns = False
                in_foundations = True
                continue

            # Skip headers and empty lines
            if line.strip().startswith('||') or not line.strip() or line.strip().startswith('>'):
                continue

            if in_active and '|' in line:
                cells = [c.strip() for c in line.split('|') if c.strip()]
                if len(cells) >= 3:
                    weaknesses.append({
                        'topic': cells[0],
                        'what_hard': cells[1],
                        'how_solved': cells[2],
                        'status': cells[3] if len(cells) > 3 else 'active',
                    })

        return weaknesses

    def _parse_physics_weeks(self) -> list[PhysicsWeek]:
        """Parse PHY 2048 weekly notes from RW/Physics/Calc/ folder."""
        physics_dir = resolve_physics_dir()
        if physics_dir is None:
            physics_dir = r'C:\Users\sprje\Hermes_Work\Obsidian Vault\RW\Physics\Calc'
        weeks = []
        if not os.path.isdir(physics_dir):
            return weeks

        import fnmatch
        week_files = [f for f in os.listdir(physics_dir)
                      if fnmatch.fnmatch(f, 'PHY 2048-Week*.md')]

        for fname in sorted(week_files):
            fpath = os.path.join(physics_dir, fname)
            with open(fpath, 'r', encoding='utf-8') as f:
                content = f.read()

            # Parse frontmatter (YAML between ---)
            fm_start = content.find('---')
            fm_end = content.find('---', fm_start + 3)
            title = ""
            chapter = ""
            if fm_start != -1 and fm_end != -1:
                fm = content[fm_start + 3:fm_end].strip()
                for fm_line in fm.split('\n'):
                    fm_line = fm_line.strip()
                    if fm_line.startswith('title:'):
                        title = fm_line.split(':', 1)[1].strip()
                    elif fm_line.startswith('chapter:'):
                        chapter = fm_line.split(':', 1)[1].strip()

            # Extract week number and short title from filename
            week_match = re.search(r'Week\s*(\d+)', fname)
            week_num = f"Week {int(week_match.group(1)):02d}" if week_match else "Unknown"
            # Extract short topic title from filename (after week number)
            title_match = re.search(r'Week\s*\d+[-_\s]+(.+)', fname)
            short_title = title_match.group(1).strip().replace('-', ' ').replace('_', ' ') if title_match else ""
            # Clean up .md from title if present
            if short_title.endswith('.md'):
                short_title = short_title[:-3].strip()

            # Extract chapter number/heading from content (e.g. "Chapter 5: Newton's laws of motion")
            chapter_match = re.search(r'Chapter\s+(\d+)[:\s]+(.+?)\n', content)
            if chapter_match:
                ch_title = chapter_match.group(2).strip()
                # Handle chapter titles that span two lines (unclosed parenthesis)
                if ch_title.count('(') > ch_title.count(')'):
                    next_match = re.search(r'(.+?)\n', content[chapter_match.end():])
                    if next_match:
                        ch_title += " " + next_match.group(1).strip().rstrip('\n')
                chapter = f"Chapter {chapter_match.group(1)}: {ch_title}"
            elif not chapter:
                # Infer chapter from week number when no explicit chapter reference exists
                week_num_val = week_match.group(1) if week_match else ""
                chapter = f"Chapter {int(week_num_val):01d}: {short_title}"

            # Extract learning objectives from content
            objectives = []
            # Look for "Learning goals:" or "Learning objectives:" section
            obj_section = None
            for marker in ['Learning goals:', 'Learning objectives:']:
                idx = content.find(marker)
                if idx != -1:
                    obj_section = content[idx:]
                    break

            if obj_section:
                # Grab until the next ## heading or bullet/• section that's clearly separate
                lines_after = obj_section.split('\n')
                for line in lines_after[1:]:
                    stripped = line.strip()
                    if stripped.startswith('## ') or stripped.startswith('Chapter ') or (stripped and not stripped.startswith('\u25aa') and not stripped.startswith('•') and not stripped.startswith('-') and stripped == stripped.upper() and len(stripped) > 10):
                        break
                    # Handle ▪ (U+25AA small black square / triangle bullets)
                    if stripped.startswith('\u25aa') or stripped.startswith('•') or stripped.startswith('-'):
                        # Clean bullet
                        obj = re.sub(r'^[\u25aa\u25aa\u25b7\u25b9\u25c7\-•\s]+', '', stripped).strip()
                        if obj and len(obj) > 3:
                            objectives.append(obj)
                    elif stripped and not stripped.startswith('#') and len(stripped) > 5:
                        # Could be continuation
                        objectives.append(stripped)
            else:
                # For files without "Learning goals:", extract section-like headings from slide text
                # Look for patterns like "1st law:", "Spring Force:", "Practice:", "Example:", "Question:"
                slide_heading_patterns = [
                    r'^(?:1st|2nd|3rd|4th|5th|6th)\s+law\s*:',
                    r'^[A-Z][a-z]+\s+(?:Law|Force|Principle|Motion|Theorem|Rule)\b',
                    r'^Practice\s*:',
                    r'^Example\s*:',
                    r'^Question\s*:',
                    r'^Concept\s*:',
                    r'^Key\s+(?:idea|point|concept|result)\b',
                    r'^Summary\s*:',
                ]
                for line in content.split('\n'):
                    stripped = line.strip()
                    if stripped and len(stripped) < 80 and len(stripped) > 5:
                        for pat in slide_heading_patterns:
                            if re.match(pat, stripped, re.IGNORECASE):
                                obj = re.sub(r'^(1st|2nd|3rd|4th|5th|6th)\s+law\s*:\s*', lambda m: m.group(0).title() if 'law' in m.group(0).lower() else '', stripped)
                                if obj and obj not in objectives and len(obj) < 80:
                                    objectives.append(obj)
                                break
                if not objectives:
                    # Last resort: grab meaningful lines from content after frontmatter
                    after_fm = content[content.find('# ') + 2:content.find('\n#')].split('\n')
                    objectives = [l.strip() for l in after_fm if l.strip() and len(l.strip()) > 10][:10]

            # Extract key concepts - use learning objectives as concepts when available
            # Filter out noise (image URLs, random slide captions)
            noise_patterns = [
                r'^http', r'OpenStax', r'Flickr', r'wikipremed', r'jpg',
                r'example:\s*\d+', r'example\s+\d+',
            ]
            noise_re = re.compile('|'.join(noise_patterns), re.IGNORECASE)

            key_concepts = []
            if objectives:
                # The learning objectives ARE the key concepts
                for obj in objectives[:20]:
                    if obj not in key_concepts and len(obj) < 100 and not noise_re.search(obj):
                        key_concepts.append(obj)
                # Also add ## headings from the rest of the content
                for m in re.finditer(r'##\s+(.+)', content[:5000]):
                    concept = m.group(1).strip()
                    if concept and len(concept) < 80 and concept not in key_concepts and 'Source' not in concept and not noise_re.search(concept):
                        key_concepts.append(concept)
            else:
                # For files without objectives, extract ## headings directly
                for m in re.finditer(r'##\s+(.+)', content[:5000]):
                    concept = m.group(1).strip()
                    if concept and len(concept) < 80 and 'Source' not in concept and not noise_re.search(concept):
                        key_concepts.append(concept)

            weeks.append(PhysicsWeek(
                week_num=week_num,
                title=short_title,
                chapter=chapter,
                learning_objectives=objectives[:15],  # cap at 15
                key_concepts=key_concepts[:20],
                file_path=f"RW/Physics/Calc/{fname}",
            ))

        return weeks

    def parse_all(self) -> TeachingData:
        """Parse all teaching files and return structured data."""
        data = TeachingData()

        # Parse knowledge map
        subjects = self.parse_knowledge_map()
        data.subjects = subjects

        # Parse dependencies and attach to subjects
        deps = self.parse_dependency_graph(subjects)
        for topic_name, dep_info in deps.items():
            for subject in subjects.values():
                for topic in subject.topics:
                    if topic.name == topic_name:
                        # Attach prerequisites/unlocks to the topic object itself
                        topic.prerequisites = dep_info.get('prerequisites', [])
                        topic.unlocks = dep_info.get('unlocks', [])
                        # Also build subject-level dependency map
                        subject.dependencies[topic_name] = dep_info
                        break

        # Parse weaknesses
        data.weaknesses = self.parse_weaknesses()

        # Parse student profile
        profile_content = self._read_file("01 Learning Profile.md")
        if profile_content:
            data.student_profile = {'raw': profile_content[:2000]}

        # Parse psychology
        psych_content = self._read_file("06 Student Psychology.md")
        if psych_content:
            data.psychology = {'raw': psych_content[:2000]}

        # Parse preferences
        pref_content = self._read_file("02 Teaching Preferences.md")
        if pref_content:
            data.preferences = {'raw': pref_content[:2000]}

        # Parse baseline knowledge
        baseline_content = self._read_file("enm knowledge.md")
        if baseline_content:
            data.baseline = baseline_content

        # Parse progress log
        progress_content = self._read_file("05 Progress Log.md")
        if progress_content:
            data.progress_log = [{'raw': progress_content[:1000]}]

        # Parse Physics weeks and attach to Physics subject
        physics_weeks = self._parse_physics_weeks()
        for subject in data.subjects.values():
            if 'Physics' in subject.name or 'PHY' in subject.name:
                subject.physics_weeks = physics_weeks
                break

        return data


# Quick test
if __name__ == '__main__':
    reader = VaultReader()
    data = reader.parse_all()
    print(f"Loaded {len(data.subjects)} subjects")
    for name, subj in data.subjects.items():
        print(f"  {name}: {len(subj.topics)} topics")
        for t in subj.topics[:3]:
            print(f"    [{t.mastery}] {t.name}")
    print(f"Weaknesses: {len(data.weaknesses)}")
