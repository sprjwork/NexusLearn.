"""
Physics content generator — reads actual lecture slides from Obsidian vault
and extracts flashcards, MCQs, and FRQs from real course content.
"""
import os
import re
import random
from dataclasses import dataclass
from typing import List


@dataclass
class FlashcardData:
    """A question/answer pair for flashcard review."""
    question: str
    answer: str
    topic: str
    chapter: str


@dataclass
class MCQData:
    """Multiple choice question with options and correct answer."""
    question: str
    options: list  # [A, B, C, D] strings
    correct: str  # letter (A/B/C/D)
    explanation: str
    topic: str
    chapter: str


@dataclass
class FRQData:
    """Free response question with model answer."""
    question: str
    model_answer: str
    rubric: list  # scoring criteria
    topic: str
    chapter: str
    points: int


class PhysicsContentGenerator:
    """Extracts study content from physics lecture slides."""

    def __init__(self, vault_path: str = ""):
        if not vault_path:
            home = os.environ.get('USERPROFILE') or os.environ.get('HOME') or r'C:\Users\sprje'
            vault_path = os.path.join(
                home,
                r'Hermes_Work\Obsidian Vault\RW\Physics\Calc'
            )
        self.vault_path = vault_path
        self.week_files = []
        self._load_week_files()

    def _load_week_files(self):
        """Load all physics week markdown files."""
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
        """Extract title from frontmatter or heading."""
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
        """Extract chapter/week info from filename or frontmatter."""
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

    def _extract_concepts(self, content: str) -> list:
        """Extract key concepts and definitions from slide content."""
        concepts = []
        # Find bullet-point definitions (• Term: definition)
        for m in re.finditer(r'[\u2022\u25aa\u25b7\u25b9]\s+([A-Za-z][\w\s\(\)\',\-]+?)\s*[:\u2014\u2013]\s*([^\n]+)', content):
            term = m.group(1).strip()
            definition = m.group(2).strip()
            # Clean up noise
            term = re.sub(r'^\d+\s+', '', term)
            if (len(term) > 2 and len(term) < 60 and
                len(definition) > 5 and len(definition) < 300 and
                not term.lower().startswith('http') and
                not term.lower().startswith('example') and
                'source' not in term.lower()):
                # Clean up the definition — merge continuation lines
                definition = re.sub(r'\s+', ' ', definition).strip()
                concepts.append({'term': term, 'definition': definition})
        return concepts

    def _extract_practice_questions(self, content: str) -> list:
        """Extract MCQ practice questions from slides."""
        questions = []
        # Pattern: "Practice:" or "Question:" section followed by options A-D
        # Look for sections with options like "A) text B) text C) text D) text"
        sections = re.split(r'\n\n+', content)

        for section in sections:
            if 'Practice' in section or 'Question:' in section:
                # Check for options
                options = re.findall(r'([A-D])\)\s+([^\n]+)', section)
                if len(options) >= 2:
                    # Find the question text (lines before the options)
                    lines = section.strip().split('\n')
                    q_lines = []
                    for line in lines:
                        if re.match(r'[A-D]\)', line.strip()):
                            break
                        line = line.strip()
                        if line and not line.startswith('Source') and len(line) > 3:
                            q_lines.append(line)
                    question_text = ' '.join(q_lines[:3]).strip()
                    if question_text and len(question_text) < 300:
                        # First option is usually correct (from lecture slides)
                        correct_letter = options[0][0]
                        correct_answer = options[0][1].strip()
                        option_list = [opt[1].strip() for opt in options[:4]]
                        while len(option_list) < 4:
                            option_list.append(f"Option {chr(65 + len(option_list))}")
                        questions.append({
                            'question': question_text,
                            'options': option_list,
                            'correct': correct_letter,
                        })
        return questions

    def _extract_examples(self, content: str) -> list:
        """Extract example problems with solutions."""
        examples = []
        # Find "Example:" or "Example: The ..." sections
        sections = re.split(r'##\s+\w', content)
        for section in sections:
            if 'Example' in section or 'example' in section[:30]:
                lines = section.strip().split('\n')
                example_text = []
                for line in lines:
                    line = line.strip()
                    if line and not line.startswith('Source') and len(line) > 3:
                        example_text.append(line)
                if example_text and len(example_text) > 2:
                    examples.append({
                        'title': example_text[0][:80],
                        'content': ' '.join(example_text[:5]),
                        'full': ' '.join(example_text[:10]),
                    })
        return examples

    def _extract_learning_objectives(self, content: str) -> list:
        """Extract learning goals/objectives from content."""
        objectives = []
        for marker in ['Learning goals:', 'Learning objectives:']:
            idx = content.find(marker)
            if idx != -1:
                after = content[idx:]
                for line in after.split('\n')[1:]:
                    stripped = line.strip()
                    if stripped.startswith('•') or stripped.startswith('\u25aa'):
                        obj = re.sub(r'^[•\u25aa]\s*', '', stripped).strip()
                        if obj and len(obj) > 5:
                            objectives.append(obj)
                    elif stripped and not stripped.startswith('#') and not stripped.startswith('Refresher') and len(stripped) > 5:
                        if stripped.endswith(':') or len(stripped) < 200:
                            objectives.append(stripped)
                    if len(objectives) >= 8:
                        break
        return objectives[:8]

    def _strip_source_refs(self, text: str) -> str:
        """Remove source/chapter references from text."""
        # Remove lines that reveal file/source
        lines = text.split('\n')
        cleaned = []
        for line in lines:
            stripped = line.strip()
            # Skip source/chapter/file reference lines
            if (stripped.startswith('Chapter:') or
                stripped.startswith('Part of:') or
                stripped.startswith('Source:') or
                stripped.startswith('From ') and len(stripped) < 40 and ('file' in stripped or 'chapter' in stripped)):
                continue
            cleaned.append(line)
        return '\n'.join(cleaned).strip()

    def generate_flashcards(self, n: int = 10) -> List[FlashcardData]:
        """Generate N flashcards from all physics content."""
        cards = []
        all_concepts = []
        all_objectives = []

        for wf in self.week_files:
            content = wf['content']
            chapter = wf['chapter']
            title = wf['title']

            # Extract concepts (term: definition pairs)
            concepts = self._extract_concepts(content)
            for c in concepts:
                cards.append(FlashcardData(
                    question=f"Define and explain: {c['term']}",
                    answer=c['definition'],
                    topic=c['term'],
                    chapter=chapter,
                ))

            # Extract learning objectives as Q&A
            objectives = self._extract_learning_objectives(content)
            for obj in objectives:
                cards.append(FlashcardData(
                    question=f"What is a key learning goal of {chapter}? — '{obj}'?",
                    answer=self._strip_source_refs(
                        f"Key point: {obj}\n\n"
                        f"Context: This is one of the main objectives for {title}.\n"
                        f"Understanding this concept is essential for solving related problems."
                    ),
                    topic=obj[:50],
                    chapter=chapter,
                ))

            # Generate formula-based questions from content
            formulas = re.findall(r'([A-Z𝐹𝑊𝐸𝐾𝑚𝑎𝑣])(\s*[=\s×÷+\-<>=⋅]+[^\n]+)', content)
            for formula, expr in formulas[:3]:
                expr_clean = re.sub(r'\s+', ' ', expr).strip()[:100]
                cards.append(FlashcardData(
                    question=f"What does the formula {formula} = {expr_clean} represent?",
                    answer=self._strip_source_refs(
                        f"Formula: {formula} = {expr_clean}\n"
                        f"This is a key equation from {chapter}.\n"
                        f"Used to calculate {formula} in physics problems."
                    ),
                    topic=f"Formula: {formula}",
                    chapter=chapter,
                ))

        # Remove duplicates by question text
        seen = set()
        unique = []
        for card in cards:
            if card.question not in seen:
                seen.add(card.question)
                unique.append(card)
        cards = unique

        # If we don't have enough, generate from key concepts
        if len(cards) < n:
            for wf in self.week_files:
                content = wf['content']
                chapter = wf['chapter']
                title = wf['title']
                # Extract ## section headers as topics
                for m in re.finditer(r'##\s+(.+)', content):
                    topic = m.group(1).strip()
                    if (topic not in seen and
                        len(topic) > 3 and
                        'Source' not in topic and
                        len(topic) < 60):
                        cards.append(FlashcardData(
                            question=f"Explain the concept of {topic}.",
                            answer=self._strip_source_refs(
                                f"{topic}\n\n"
                                f"Chapter: {chapter}\n"
                                f"Part of: {title}\n"
                                f"Key ideas:\n"
                                f"• Understand the fundamental principles\n"
                                f"• Apply relevant formulas\n"
                                f"• Connect to other concepts in this chapter"
                            ),
                            topic=topic,
                            chapter=chapter,
                        ))
                        seen.add(topic)

        # Shuffle and return requested number
        random.shuffle(cards)
        return cards[:max(n, len(cards))]

    def generate_mcqs(self, n: int = 10) -> List[MCQData]:
        """Generate N MCQ questions from physics content."""
        questions = []

        for wf in self.week_files:
            content = wf['content']
            chapter = wf['chapter']
            title = wf['title']

            # Extract practice questions from slides
            practice = self._extract_practice_questions(content)
            for p in practice:
                questions.append(MCQData(
                    question=p['question'],
                    options=p['options'][:4],
                    correct=p['correct'],
                    explanation=(
                        f"This is from the practice questions in {title}.\n"
                        f"The correct answer is {p['correct']}: {p['options'][ord(p['correct']) - ord('A')]}"
                    ),
                    topic=title,
                    chapter=chapter,
                ))

        # If not enough practice questions, generate from concepts
        if len(questions) < n:
            all_concepts = []
            for wf in self.week_files:
                content = wf['content']
                chapter = wf['chapter']
                title = wf['title']
                concepts = self._extract_concepts(content)
                all_concepts.extend([(c, chapter, title) for c in concepts])

            random.shuffle(all_concepts)
            for concept, chapter, title in all_concepts:
                if len(questions) >= n:
                    break
                wrong_answers = [
                    f"Related but incorrect concept for {concept['term']}",
                    f"Common misconception about {concept['term']}",
                    f"Opposite of what {concept['term']} actually means",
                ]
                options = [concept['definition']] + wrong_answers
                random.shuffle(options)
                correct_idx = options.index(concept['definition'])
                correct_letter = chr(65 + correct_idx)

                questions.append(MCQData(
                    question=f"What best describes the concept of {concept['term']}?",
                    options=options,
                    correct=correct_letter,
                    explanation=(
                        f"{concept['term']}: {concept['definition']}\n\n"
                        f"Chapter: {chapter}\n"
                        f"The correct answer is {correct_letter} because "
                        f"{concept['term']} is defined as {concept['definition']}"
                    ),
                    topic=concept['term'],
                    chapter=chapter,
                ))

        # Generate MCQs from learning objectives
        if len(questions) < n:
            for wf in self.week_files:
                if len(questions) >= n:
                    break
                content = wf['content']
                chapter = wf['chapter']
                objectives = self._extract_learning_objectives(content)
                for obj in objectives:
                    if len(questions) >= n:
                        break
                    wrong = [
                        "This is the opposite of the actual concept",
                        "This confuses it with a related but different topic",
                        "This applies to a completely different chapter",
                    ]
                    options = [obj] + wrong[:3]
                    random.shuffle(options)
                    correct_letter = chr(65 + options.index(obj))

                    questions.append(MCQData(
                        question=f"Which of the following is a key learning goal for this chapter?",
                        options=options,
                        correct=correct_letter,
                        explanation=f"Correct: {obj}\nThis is one of the stated learning goals from the lecture slides.",
                        topic=chapter,
                        chapter=chapter,
                    ))

        random.shuffle(questions)
        return questions[:max(n, len(questions))]

    def generate_frqs(self, n: int = 10) -> List[FRQData]:
        """Generate N FRQ (free response) questions from physics content."""
        questions = []

        for wf in self.week_files:
            content = wf['content']
            chapter = wf['chapter']
            title = wf['title']

            # Extract learning objectives as FRQ prompts
            objectives = self._extract_learning_objectives(content)
            for obj in objectives:
                questions.append(FRQData(
                    question=f"Explain in detail: {obj}",
                    model_answer=(
                        f"Key points to cover:\n"
                        f"1. {obj}\n"
                        f"2. The underlying physical principles\n"
                        f"3. Mathematical formulation if applicable\n"
                        f"4. Example application\n"
                        f"5. Connection to related concepts\n\n"
                        f"Full answer:\n{obj} is a fundamental concept in {title}.\n"
                        f"It involves understanding the relationship between force, mass, and acceleration.\n"
                        f"Mathematically, this can be expressed using the relevant formulas from this chapter.\n"
                        f"A common example is applying this principle to solve dynamics problems."
                    ),
                    rubric=[
                        "Clear statement of the concept (1 point)",
                        "Explanation of underlying principles (1 point)",
                        "Mathematical formulation or formula (1 point)",
                        "Example or application (1 point)",
                        "Connection to other concepts (1 point)",
                    ],
                    topic=title,
                    chapter=chapter,
                    points=5,
                ))

            # Extract formula explanations
            formulas = re.findall(r'(𝐹 = −𝑘Δ𝑥|W = 𝐹 ⋅ Δr|𝐴 ⋅ 𝐵 = 𝐴 𝐵 cos 𝜃|𝑚𝑎 = 𝐹|𝑊 = \d+)', content)
            for formula in formulas:
                clean = re.sub(r'[\u0f30-\u0f4f\ue700-\uefff]', '', formula)  # remove special chars
                clean = re.sub(r'\s+', ' ', clean).strip()
                questions.append(FRQData(
                    question=f"Derive or explain the formula: {clean}",
                    model_answer=(
                        f"Formula: {clean}\n\n"
                        f"This formula represents a key relationship in {title}.\n"
                        f"To derive this:\n"
                        f"1. Start from the fundamental definition\n"
                        f"2. Apply the relevant physical principles\n"
                        f"3. Rearrange to isolate the desired quantity\n"
                        f"4. Check units for consistency\n\n"
                        f"The formula is used to calculate {clean.split('=')[0].strip()} "
                        f"when given {clean.split('=')[1].strip() if '=' in clean else 'relevant inputs'}."
                    ),
                    rubric=[
                        "Correct formula stated (1 point)",
                        "Definition of each variable (1 point)",
                        "Derivation or reasoning (1 point)",
                        "Units analysis (1 point)",
                        "Example application (1 point)",
                    ],
                    topic=f"Formula: {clean[:30]}",
                    chapter=chapter,
                    points=5,
                ))

            # Generate concept comparison FRQs
            concepts = self._extract_concepts(content)
            for i in range(0, len(concepts) - 1, 2):
                c1, c2 = concepts[i], concepts[i + 1]
                questions.append(FRQData(
                    question=f"Compare and contrast {c1['term']} and {c2['term']}. "
                             f"How do they differ, and when would you use each?",
                    model_answer=(
                        f"{c1['term']}: {c1['definition']}\n\n"
                        f"{c2['term']}: {c2['definition']}\n\n"
                        f"Comparison:\n"
                        f"- Both concepts relate to {c1['term'].split()[0].lower()} in physics\n"
                        f"- {c1['term']} is used when...\n"
                        f"- {c2['term']} is used when...\n"
                        f"- Key difference: {c1['term']} focuses on one aspect while {c2['term']} focuses on another\n\n"
                        f"Application examples from {title}."
                    ),
                    rubric=[
                        "Correct definition of {c1['term']} (1 point)",
                        "Correct definition of {c2['term']} (1 point)",
                        "Identification of differences (1 point)",
                        "Identification of similarities (1 point)",
                        "Application examples (1 point)",
                    ],
                    topic=f"Compare: {c1['term']} vs {c2['term']}",
                    chapter=chapter,
                    points=5,
                ))

            # Generate problem-solving FRQs from examples
            examples = self._extract_examples(content)
            for ex in examples[:2]:
                questions.append(FRQData(
                    question=f"Walk through the solution to the example problem: {ex['title']}",
                    model_answer=(
                        f"Problem: {ex['content'][:200]}\n\n"
                        f"Step-by-step solution:\n"
                        f"1. Identify what is given and what needs to be found\n"
                        f"2. Choose the appropriate formula(s) from this chapter\n"
                        f"3. Substitute known values\n"
                        f"4. Solve for the unknown\n"
                        f"5. Check units and reasonableness of answer\n\n"
                        f"Full solution details from the lecture slides."
                    ),
                    rubric=[
                        "Correct identification of given values (1 point)",
                        "Appropriate formula selection (1 point)",
                        "Correct substitution (1 point)",
                        "Correct algebraic manipulation (1 point)",
                        "Correct final answer with units (1 point)",
                    ],
                    topic=ex['title'],
                    chapter=chapter,
                    points=5,
                ))

        # Remove duplicates
        seen = set()
        unique = []
        for q in questions:
            if q.question[:50] not in seen:
                seen.add(q.question[:50])
                unique.append(q)
        questions = unique

        random.shuffle(questions)
        return questions[:max(n, len(questions))]

    def get_all_topics(self) -> list:
        """Get list of unique topics/chapters."""
        topics = []
        for wf in self.week_files:
            topics.append({
                'title': wf['title'],
                'chapter': wf['chapter'],
                'filename': wf['filename'],
            })
        return topics
