"""
Content generator — generates study content (flashcards, MCQs, FRQs) from any subject's topics.

Works with Topic data from VaultReader to create study materials per subject/topic.
Also supports reading physics week files from Obsidian for detailed physics content.
"""
import os
import re
import random
from dataclasses import dataclass, field
from typing import List, Optional, Any
from data.config import resolve_physics_dir, _guess_vault
from data.check_format import check_format


@dataclass
class FlashcardData:
    """A question/answer pair for flashcard review."""
    question: str
    answer: str
    topic: str
    chapter: str = ""


@dataclass
class MCQData:
    """Multiple choice question with options and correct answer."""
    question: str
    options: list  # [A, B, C, D] strings
    correct: str  # letter (A/B/C/D)
    explanation: str
    topic: str
    chapter: str = ""
    is_authored: bool = False   # True = sourced from vault files; False = template/AI-generated
    format_ok: bool = True      # result of check_format (authored items always pass)
    format_issue: str = ""      # reason when format_ok is False
    hint_count: int = 0         # G9: number of hint levels revealed so far
    hints_used: list = field(default_factory=list)  # G9: hint levels revealed (R0-R5 ints)

    def get_hint(self, level: int, subject: str = "") -> Optional[str]:
        """G9: hint text for one ladder level (does not record usage)."""
        from data.hints import get_hint
        return get_hint(subject or self.chapter, self.topic, self, level)


@dataclass
class FRQData:
    """Free response question with model answer."""
    question: str
    model_answer: str
    rubric: list  # scoring criteria
    topic: str
    chapter: str = ""
    points: int = 5
    is_authored: bool = False   # True = sourced from vault files; False = template/AI-generated
    format_ok: bool = True      # result of check_format (authored items always pass)
    format_issue: str = ""      # reason when format_ok is False
    hint_count: int = 0         # G9: number of hint levels revealed so far
    hints_used: list = field(default_factory=list)  # G9: hint levels revealed (R0-R5 ints)

    def get_hint(self, level: int, subject: str = "") -> Optional[str]:
        """G9: hint text for one ladder level (does not record usage)."""
        from data.hints import get_hint
        return get_hint(subject or self.chapter, self.topic, self, level)


def _apply_format_check(item, subject_key: str, answer_key: str,
                        distractors: Optional[list] = None):
    """G4: authored items pass through; generated items are validated.

    Records the result on item.format_ok / item.format_issue. Does not
    change item.is_authored — that reflects the source, not the check result.
    """
    if item.is_authored:
        item.format_ok, item.format_issue = True, ""
    else:
        item.format_ok, item.format_issue = check_format(
            subject_key, item.question, answer_key, distractors)
    return item


# --- Generic content generators for any subject ---

class SubjectContentGenerator:
    """Generates study content from any subject's topic list (from VaultReader)."""

    def __init__(self, topics: list, subject_name: str = ""):
        """
        Args:
            topics: list of TopicInfo objects from VaultReader (have .name, .mastery)
            subject_name: name of the subject (e.g. "PHY 2048 — Physics I")
        """
        self.topics = topics
        self.subject_name = subject_name

    @staticmethod
    def _parse_subject_key(subject_name: str) -> str:
        """Parse subject key from subject_name (e.g. 'PHY 2048 — Physics I' → 'PHY')."""
        for key in ('PHY', 'MTH', 'CHE', 'CS', 'ENG'):
            if key in subject_name:
                return key
        return "PHY"

    def _subject_key(self) -> str:
        return self._parse_subject_key(self.subject_name)

    def generate_flashcards(self, n: int = 20) -> List[FlashcardData]:
        """Generate flashcards from topic names and mastery levels."""
        cards = []
        topic_names = [t.name for t in self.topics if t.name]

        # Generate Q&A cards from topics
        templates_q = [
            "What is {topic}?",
            "Explain the concept of {topic}.",
            "What does {topic} mean?",
            "Describe {topic} and its key principles.",
        ]
        templates_a = [
            "{topic} is a fundamental concept in this subject.",
            "Key principles of {topic} include understanding its definitions, applications, and relationships to other concepts.",
            "When studying {topic}, focus on the core definitions and how they connect to other topics.",
            "{topic} builds on foundational knowledge and is essential for understanding advanced topics in this area.",
        ]

        # Generate formula/equation cards
        formula_templates = [
            ("What is the formula for {topic}?",
             "The standard formula for {topic} is derived from first principles and applied in problem-solving."),
            ("How do you calculate {topic}?",
             "To calculate {topic}, apply the relevant formulas and principles from this topic's framework."),
        ]

        # Generate application cards
        app_templates = [
            "Give an example of how {topic} is used in practice.",
            "How does {topic} relate to other topics in this subject?",
            "What are the common applications of {topic}?",
        ]

        for topic in topic_names:
            q = random.choice(templates_q).format(topic=topic)
            a = random.choice(templates_a).format(topic=topic)
            cards.append(FlashcardData(question=q, answer=a, topic=topic, chapter=self.subject_name))

            # Formula card
            f_template = random.choice(formula_templates)
            f_q = f_template[0].format(topic=topic)
            f_a = f_template[1].format(topic=topic)
            cards.append(FlashcardData(question=f_q, answer=f_a, topic=f"Formula: {topic}", chapter=self.subject_name))

            # Application card
            a_q = random.choice(app_templates).format(topic=topic)
            cards.append(FlashcardData(question=a_q, answer=f"Application of {topic}: Used in real-world scenarios and problem-solving related to this subject's framework.", topic=topic, chapter=self.subject_name))

        # Remove duplicates
        seen = set()
        unique = []
        for card in cards:
            if card.question not in seen:
                seen.add(card.question)
                unique.append(card)
        cards = unique

        random.shuffle(cards)
        return cards[:max(n, len(cards))]

    def generate_mcqs(self, n: int = 10) -> List[MCQData]:
        """Generate MCQ questions from topics with format validation.

        Authored questions (read from physics week files) pass automatically.
        AI-generated questions are checked for answer leaks and quality.
        """
        subject_key = self._subject_key()
        questions = []
        topic_names = [t.name for t in self.topics if t.name]

        for topic in topic_names:
            if len(questions) >= n:
                break

            question_text = f"Which of the following best describes {topic}?"
            correct = f"The correct description of {topic}"
            wrong_options = [
                f"A common misconception about {topic}",
                f"Something unrelated to {topic}",
                f"The opposite of what {topic} actually is",
            ]
            options = [correct] + wrong_options[:3]
            random.shuffle(options)
            correct_idx = options.index(correct)
            correct_letter = chr(65 + correct_idx)

            q = MCQData(
                question=question_text,
                options=options,
                correct=correct_letter,
                explanation=f"The correct answer is {correct_letter}: {correct}",
                topic=topic,
                chapter=self.subject_name,
                is_authored=False,  # template-generated, not from vault
            )

            # G4: validate against the answer TEXT (not the letter) and wrong options only
            _apply_format_check(q, subject_key, correct, wrong_options)
            questions.append(q)

        random.shuffle(questions)
        return questions[:max(n, len(questions))]

    def generate_frqs(self, n: int = 10) -> List[FRQData]:
        """Generate FRQ questions from topics with format validation."""
        subject_key = self._subject_key()
        questions = []
        topic_names = [t.name for t in self.topics if t.name]

        for topic in topic_names:
            if len(questions) >= n:
                break

            q = FRQData(
                question=f"Explain the concept of {topic} in detail.",
                model_answer=(
                    f"To explain {topic}:\n"
                    f"1. Define {topic} and its core principles\n"
                    f"2. Describe its relationship to other concepts\n"
                    f"3. Provide real-world applications\n"
                    f"4. Discuss common misconceptions\n"
                    f"5. Connect to advanced topics\n\n"
                    f"{topic} is a fundamental concept that builds upon foundational knowledge."
                ),
                rubric=[
                    "Clear definition of the concept (1 point)",
                    "Explanation of core principles (1 point)",
                    "Real-world applications (1 point)",
                    "Connection to other topics (1 point)",
                    "Discussion of misconceptions (1 point)",
                ],
                topic=topic,
                chapter=self.subject_name,
                is_authored=False,  # template-generated, not from vault
            )

            # G4: format validation (FRQs have no distractors)
            _apply_format_check(q, subject_key, q.model_answer)
            questions.append(q)

        random.shuffle(questions)
        return questions[:max(n, len(questions))]

    def get_all_topics(self) -> list:
        """Get list of unique topics from the subject."""
        return [{'title': t.name, 'chapter': self.subject_name} for t in self.topics]


class PhysicsContentGenerator:
    """Extracts study content from physics lecture slides (legacy — reads from RW/Physics/Calc)."""

    def __init__(self, vault_path: str = ""):
        self.vault_path = vault_path or ""
        self.week_files = []
        if self.vault_path and os.path.isdir(self.vault_path):
            self._load_week_files()

    def _load_week_files(self):
        if not os.path.isdir(self.vault_path):
            return
        for fname in sorted(os.listdir(self.vault_path)):
            if fname.endswith('.md') and 'Week' in fname:
                fpath = os.path.join(self.vault_path, fname)
                with open(fpath, 'r', encoding='utf-8') as f:
                    content = f.read()
                self.week_files.append({
                    'filename': fname,
                    'content': content,
                    'title': self._extract_title(content),
                    'chapter': self._extract_chapter(fname, content),
                })

    def _extract_title(self, content: str) -> str:
        fm_start = content.find('---')
        fm_end = content.find('---', fm_start + 3)
        if fm_start != -1 and fm_end != -1:
            fm = content[fm_start + 3:fm_end].strip()
            for line in fm.split('\n'):
                if line.strip().startswith('title:'):
                    return line.split(':', 1)[1].strip()
        m = re.search(r'#\s+(.+)', content)
        return m.group(1).strip() if m else ""

    def _extract_chapter(self, filename: str, content: str) -> str:
        fm_start = content.find('---')
        fm_end = content.find('---', fm_start + 3)
        if fm_start != -1 and fm_end != -1:
            fm = content[fm_start + 3:fm_end].strip()
            for line in fm.split('\n'):
                if line.strip().startswith('chapter:'):
                    c = line.split(':', 1)[1].strip()
                    if c:
                        return c
        wm = re.search(r'Week\s*(\d+)', filename)
        wk = f"Chapter {int(wm.group(1)):01d}" if wm else ""
        tm = re.search(r'Week\s*\d+[-_\s]+(.+)', filename)
        if tm:
            topic = tm.group(1).strip().replace('-', ' ').replace('_', ' ')
            if topic.endswith('.md'):
                topic = topic[:-3].strip()
            return f"{wk}: {topic}" if wk else topic
        return wk

    def generate_flashcards(self, n: int = 20) -> List[FlashcardData]:
        cards = []
        for wf in self.week_files:
            content = wf['content']
            chapter = wf['chapter']
            # Extract bullet-point definitions
            for m in re.finditer(r'[\u2022\u25aa\u25b7\u25b9]\s+([A-Za-z][\w\s\(\)\'\-]+?)\s*[:\u2014\u2013]\s*([^\n]+)', content):
                term = m.group(1).strip()
                definition = m.group(2).strip()
                term = re.sub(r'^\d+\s+', '', term)
                if len(term) > 2 and len(term) < 60 and len(definition) > 5:
                    cards.append(FlashcardData(
                        question=f"Define and explain: {term}",
                        answer=definition, topic=term, chapter=chapter,
                    ))
            # Extract section headers as topics
            for m in re.finditer(r'##\s+(.+)', content):
                topic = m.group(1).strip()
                if len(topic) > 3 and 'Source' not in topic:
                    cards.append(FlashcardData(
                        question=f"Explain the concept of {topic}.",
                        answer=f"Topic: {topic}\nChapter: {chapter}\nKey ideas: fundamental principles, formulas, and applications.",
                        topic=topic, chapter=chapter,
                    ))
        # Deduplicate
        seen = set()
        unique = [c for c in cards if not (c.question in seen or seen.add(c.question))]
        random.shuffle(unique)
        return unique[:max(n, len(unique))]

    def generate_mcqs(self, n: int = 10) -> List[MCQData]:
        questions = []
        for wf in self.week_files:
            content = wf['content']
            chapter = wf['chapter']
            # Extract practice questions with A-D options
            sections = re.split(r'\n\n+', content)
            for section in sections:
                if 'Practice' in section or 'Question:' in section:
                    options = re.findall(r'([A-D])\)\s+([^\n]+)', section)
                    if len(options) >= 2:
                        lines = section.strip().split('\n')
                        q_lines = [l.strip() for l in lines if not re.match(r'[A-D]\)', l.strip()) and l.strip() and 'Source' not in l]
                        q_text = ' '.join(q_lines[:2]).strip()
                        if q_text and len(q_text) < 300:
                            option_list = [o[1].strip() for o in options[:4]]
                            while len(option_list) < 4:
                                option_list.append(f"Option {chr(65 + len(option_list))}")
                            q = MCQData(
                                question=q_text, options=option_list,
                                correct=options[0][0],
                                explanation=f"From practice questions in {wf.get('title', chapter)}.",
                                topic=wf.get('title', ''), chapter=chapter,
                                is_authored=True,  # parsed from vault week file
                            )
                            # G4: authored -> passes through check
                            _apply_format_check(q, "PHY", option_list[0], option_list[1:])
                            questions.append(q)
        random.shuffle(questions)
        return questions[:max(n, len(questions))]

    def generate_frqs(self, n: int = 10) -> List[FRQData]:
        questions = []
        for wf in self.week_files:
            content = wf['content']
            chapter = wf['chapter']
            for m in re.finditer(r'##\s+(.+)', content):
                topic = m.group(1).strip()
                if len(topic) > 3 and 'Source' not in topic:
                    questions.append(FRQData(
                        question=f"Explain the concept of {topic} in detail.",
                        model_answer=f"Key points: {topic}\n- Core definitions\n- Formulas\n- Applications\n- Examples from lecture.",
                        rubric=["Definition (1pt)", "Principles (1pt)", "Applications (1pt)", "Examples (1pt)", "Connections (1pt)"],
                        topic=topic, chapter=chapter,
                    ))
        random.shuffle(questions)
        return questions[:max(n, len(questions))]

    def get_all_topics(self) -> list:
        return [{'title': wf['title'], 'chapter': wf['chapter']} for wf in self.week_files]
