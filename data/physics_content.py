"""
Content generator — unified generator for all subjects.

Works with:
  1. VaultReader SubjectInfo/TopicInfo for ANY subject (generic generation from topic names)
  2. Physics week files from RW/Physics/Calc (detailed physics content from slides)
"""
import os
import re
import random
from dataclasses import dataclass
from typing import List, Optional
from data.config import resolve_physics_dir, _guess_vault
from data.keys import normalize_subject, ALL_SUBJECTS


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


@dataclass
class FRQData:
    """Free response question with model answer."""
    question: str
    model_answer: str
    rubric: list  # scoring criteria
    topic: str
    chapter: str = ""
    points: int = 5


# ============================================================
# Generic subject content generator (works for ANY subject)
# ============================================================

class SubjectContentGenerator:
    """Generates study content from any subject topic list (from VaultReader)."""

    def __init__(self, topics: list, subject_name: str = ""):
        self.topics = topics
        self.subject_name = subject_name

    def generate_flashcards(self, n: int = 20) -> List[FlashcardData]:
        cards = []
        topic_names = [t.name for t in self.topics if t.name]
        if not topic_names:
            return []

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
            "{topic} builds on foundational knowledge and is essential for understanding advanced topics.",
        ]
        formula_templates = [
            ("What is the formula for {topic}?",
             "The standard formula for {topic} is derived from first principles and applied in problem-solving."),
            ("How do you calculate {topic}?",
             "To calculate {topic}, apply the relevant formulas and principles from this topic framework."),
        ]

        for topic in topic_names:
            q = random.choice(templates_q).format(topic=topic)
            a = random.choice(templates_a).format(topic=topic)
            cards.append(FlashcardData(question=q, answer=a, topic=topic, chapter=self.subject_name))

            f_tmpl = random.choice(formula_templates)
            cards.append(FlashcardData(
                question=f_tmpl[0].format(topic=topic),
                answer=f_tmpl[1].format(topic=topic),
                topic=f"Formula: {topic}", chapter=self.subject_name))

            cards.append(FlashcardData(
                question=f"Give an example of how {topic} is used in practice.",
                answer=f"Application of {topic}: used in real-world scenarios and problem-solving related to this subject framework.",
                topic=topic, chapter=self.subject_name))

        seen = set()
        unique = [c for c in cards if not (c.question in seen or seen.add(c.question))]
        random.shuffle(unique)
        return unique[:max(n, len(unique))]

    def generate_mcqs(self, n: int = 10) -> List[MCQData]:
        questions = []
        topic_names = [t.name for t in self.topics if t.name]
        if not topic_names:
            return []
        for topic in topic_names:
            if len(questions) >= n:
                break
            correct = f"The correct description of {topic}"
            wrong = [
                f"A common misconception about {topic}",
                f"Something unrelated to {topic}",
                f"The opposite of what {topic} actually is",
            ]
            options = [correct] + wrong[:3]
            random.shuffle(options)
            ci = options.index(correct)
            questions.append(MCQData(
                question=f"Which of the following best describes {topic}?",
                options=options, correct=chr(65 + ci),
                explanation=f"The correct answer is {chr(65 + ci)}: {correct}",
                topic=topic, chapter=self.subject_name))
        random.shuffle(questions)
        return questions[:max(n, len(questions))]

    def generate_frqs(self, n: int = 10) -> List[FRQData]:
        questions = []
        topic_names = [t.name for t in self.topics if t.name]
        if not topic_names:
            return []
        for topic in topic_names:
            if len(questions) >= n:
                break
            questions.append(FRQData(
                question=f"Explain the concept of {topic} in detail.",
                model_answer=(
                    f"To explain {topic}:\n"
                    f"1. Define {topic} and its core principles\n"
                    f"2. Describe its relationship to other concepts\n"
                    f"3. Provide real-world applications\n"
                    f"4. Discuss common misconceptions\n"
                    f"5. Connect to advanced topics\n\n"
                    f"{topic} is a fundamental concept that builds upon foundational knowledge."),
                rubric=[
                    "Clear definition of the concept (1 point)",
                    "Explanation of core principles (1 point)",
                    "Real-world applications (1 point)",
                    "Connection to other topics (1 point)",
                    "Discussion of misconceptions (1 point)",
                ],
                topic=topic, chapter=self.subject_name))
        random.shuffle(questions)
        return questions[:max(n, len(questions))]

    def get_all_topics(self) -> list:
        return [{'title': t.name, 'chapter': self.subject_name} for t in self.topics]


# ============================================================
# Physics week file parser — reads from RW/Physics/Calc
# ============================================================

class PhysicsContentGenerator:
    """Unified generator — works with any subject or physics week files."""

    def __init__(self, vault_path: str = "", topics: list = None, subject_name: str = ""):
        self.vault_path = vault_path or ""
        self.topics = topics or []
        self.subject_name = subject_name or ""

        self.week_files = []
        if self.topics:
            self._gen = SubjectContentGenerator(self.topics, self.subject_name)
        else:
            if self.vault_path and os.path.isdir(self.vault_path):
                self._load_week_files()
            self._gen = None

    def _load_week_files(self):
        if not os.path.isdir(self.vault_path):
            return
        for fname in sorted(os.listdir(self.vault_path)):
            if fname.endswith('.md') and 'Week' in fname:
                fpath = os.path.join(self.vault_path, fname)
                try:
                    with open(fpath, 'r', encoding='utf-8') as f:
                        content = f.read()
                except (OSError, UnicodeDecodeError):
                    continue
                self.week_files.append({
                    'filename': fname, 'content': content,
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
        if self._gen:
            return self._gen.generate_flashcards(n)
        cards = []
        for wf in self.week_files:
            content = wf['content']
            chapter = wf['chapter']
            for m in re.finditer(r'[\u2022\u25aa\u25b7\u25b9]\s+([A-Za-z][\w\s\(\)\x27\-]+?)\s*[:\u2014\u2013]\s*([^\n]+)', content):
                term = m.group(1).strip()
                definition = m.group(2).strip()
                term = re.sub(r'^\d+\s+', '', term)
                if len(term) > 2 and len(term) < 60 and len(definition) > 5:
                    cards.append(FlashcardData(
                        question=f"Define and explain: {term}", answer=definition,
                        topic=term, chapter=chapter))
            for m in re.finditer(r'##\s+(.+)', content):
                topic = m.group(1).strip()
                if len(topic) > 3 and 'Source' not in topic:
                    cards.append(FlashcardData(
                        question=f"Explain the concept of {topic}.",
                        answer=f"Topic: {topic}\nChapter: {chapter}\nKey ideas: fundamental principles, formulas, and applications.",
                        topic=topic, chapter=chapter))
        seen = set()
        unique = [c for c in cards if not (c.question in seen or seen.add(c.question))]
        random.shuffle(unique)
        return unique[:max(n, len(unique))]

    def generate_mcqs(self, n: int = 10) -> List[MCQData]:
        if self._gen:
            return self._gen.generate_mcqs(n)
        questions = []
        for wf in self.week_files:
            content = wf['content']
            chapter = wf['chapter']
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
                            questions.append(MCQData(
                                question=q_text, options=option_list,
                                correct=options[0][0],
                                explanation=f"From practice questions in {wf.get('title', chapter)}.",
                                topic=wf.get('title', ''), chapter=chapter))
        random.shuffle(questions)
        return questions[:max(n, len(questions))]

    def generate_frqs(self, n: int = 10) -> List[FRQData]:
        if self._gen:
            return self._gen.generate_frqs(n)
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
                        topic=topic, chapter=chapter))
        random.shuffle(questions)
        return questions[:max(n, len(questions))]

    def get_all_topics(self) -> list:
        if self._gen:
            return self._gen.get_all_topics()
        return [{'title': wf['title'], 'chapter': wf['chapter']} for wf in self.week_files]


class MultiSubjectGenerator:
    """One SubjectContentGenerator per subject, so every item's .chapter is its real subject."""

    def __init__(self, subjects: dict):
        self._gens = [SubjectContentGenerator(s.topics, name)
                      for name, s in subjects.items() if s.topics]

    def _merge(self, method: str, n: int) -> list:
        items = []
        for g in self._gens:
            items.extend(getattr(g, method)(n))
        random.shuffle(items)
        return items[:n]

    def generate_flashcards(self, n: int = 20): return self._merge("generate_flashcards", n)
    def generate_mcqs(self, n: int = 10):       return self._merge("generate_mcqs", n)
    def generate_frqs(self, n: int = 10):       return self._merge("generate_frqs", n)
    def get_all_topics(self):
        return [t for g in self._gens for t in g.get_all_topics()]


def make_generator(vault_data, subject_name: str):
    """Single factory used by every view."""
    if normalize_subject(subject_name) == ALL_SUBJECTS:
        return MultiSubjectGenerator(vault_data.subjects)
    subj = vault_data.subjects.get(subject_name)
    return PhysicsContentGenerator(topics=subj.topics if subj else [],
                                   subject_name=subject_name)
