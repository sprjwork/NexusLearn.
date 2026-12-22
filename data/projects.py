"""
Projects feature — data models, migration, validation, and helper functions.

A Project is treated as a subject in the app. Its topics become learnable items
with real researched content (flashcards, MCQs, short answers).
"""
from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import List, Optional, Dict, Any, Callable
from datetime import datetime

from data.keys import normalize_subject, ALL_SUBJECTS
from data.srs import make_card_key


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class ProjectStatus(str, Enum):
    DRAFT = "draft"
    RESEARCHING = "researching"
    REVIEW = "review"
    ACTIVE = "active"
    ARCHIVED = "archived"


class ProjectTopicKind(str, Enum):
    CONCEPT = "concept"
    COMPONENT = "component"
    TOOL = "tool"


@dataclass
class Project:
    """A learnable subject/project."""
    id: Optional[int] = None
    name: str = ""
    description: str = ""
    level: str = "beginner"
    status: str = "planned"
    teach_list: List[str] = field(default_factory=list)
    research_list: List[str] = field(default_factory=list)
    notes: str = ""
    provider: str = "manual"
    raw_research: Optional[str] = None
    researched_at: Optional[str] = None
    _display_name: str = ""  # override name for subject display

    def to_row(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "level": self.level,
            "status": self.status,
            "teach_list": json.dumps(self.teach_list) if self.teach_list else None,
            "research_list": json.dumps(self.research_list) if self.research_list else None,
            "notes": self.notes,
            "provider": self.provider,
            "raw_research": self.raw_research,
            "researched_at": self.researched_at,
        }

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> "Project":
        teach_list = row.get("teach_list")
        research_list = row.get("research_list")
        return cls(
            id=row.get("id"),
            name=row.get("name", ""),
            description=row.get("description", ""),
            level=row.get("level", "beginner"),
            status=row.get("status", "planned"),
            teach_list=json.loads(teach_list) if teach_list else [],
            research_list=json.loads(research_list) if research_list else [],
            notes=row.get("notes", ""),
            provider=row.get("provider", "manual"),
            raw_research=row.get("raw_research"),
            researched_at=row.get("researched_at"),
        )


@dataclass
class ProjectTopic:
    """A topic within a project, with optional study items."""
    id: Optional[int] = None
    project_id: Optional[int] = None
    name: str = ""
    kind: str = "concept"
    order_index: int = 0
    summary: str = ""
    role_in_project: str = ""
    key_points: str = ""
    glossary: str = ""
    prerequisites: str = ""
    flashcards: list = field(default_factory=list)
    mcqs: list = field(default_factory=list)
    short_answers: list = field(default_factory=list)
    sources: list = field(default_factory=list)
    confidence: str = ""
    state: str = ""
    origin: str = ""
    concept_id: Optional[int] = None

    def to_row(self) -> Dict[str, Any]:
        glossary_val = self.glossary
        if isinstance(glossary_val, list):
            glossary_val = json.dumps(glossary_val)
        elif glossary_val is None:
            glossary_val = ""
        key_points_val = self.key_points
        if isinstance(key_points_val, list):
            key_points_val = json.dumps(key_points_val)
        elif key_points_val is None:
            key_points_val = ""
        return {
            "project_id": self.project_id,
            "name": self.name,
            "kind": self.kind,
            "order_index": self.order_index,
            "summary": self.summary,
            "role_in_project": self.role_in_project,
            "key_points": key_points_val,
            "glossary": glossary_val,
            "prerequisites": self.prerequisites,
            "sources": json.dumps(self.flashcards) if self.flashcards else None,
            "confidence": self.confidence or "",
            "origin": self.origin or "",
            "state": self.state or "draft",
            "user_edited": 0,
            "linked_subject": "",
            "linked_topic": "",
        }

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> "ProjectTopic":
        flashcards = []
        mcqs = []
        short_answers = []
        # Sources column might contain flashcards JSON or be None
        sources_raw = row.get("sources")
        if sources_raw:
            try:
                flashcards = json.loads(sources_raw)
            except (json.JSONDecodeError, TypeError):
                pass
        return cls(
            id=row.get("id"),
            project_id=row.get("project_id"),
            name=row.get("name", ""),
            kind=row.get("kind", "concept"),
            order_index=row.get("order_index", 0),
            summary=row.get("summary", ""),
            role_in_project=row.get("role_in_project", ""),
            key_points=row.get("key_points", ""),
            glossary=row.get("glossary", ""),
            prerequisites=row.get("prerequisites", ""),
            flashcards=flashcards,
            mcqs=mcqs,
            short_answers=short_answers,
        )


@dataclass
class ProjectItem:
    """A single study item belonging to a topic (flashcard, MCQ, or short answer)."""
    id: Optional[int] = None
    project_id: Optional[int] = None
    topic_id: Optional[int] = None
    item_type: str = ""
    content: str = ""
    metadata_json: Optional[str] = None
    card_key: str = ""
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())


def create_project(db, name: str, description: str = "", level: str = "beginner",
                   notes: str = "", provider: str = "manual") -> Project | None:
    """Create a new Project and persist it. Returns the Project object or None on failure."""
    try:
        project = Project(
            name=name,
            description=description,
            level=level,
            notes=notes,
            provider=provider,
        )
        project.id = db.create_project(project)
        return project
    except Exception as exc:
        print(f"[projects] Failed to create project '{name}': {exc}")
        return None


def save_project_topics(db, project_id: int, topics: list[ProjectTopic]) -> None:
    """Save topic metadata + study items (flashcards, MCQs, short answers) to the database."""
    for topic in topics:
        topic.project_id = project_id
        topic_id = db.add_project_topic(project_id, topic)
        if topic_id is None:
            continue

        # --- Flashcards ---
        if topic.flashcards:
            flashcard_dicts = [{"q": f["q"], "a": f["a"]} for f in topic.flashcards]
            db.add_project_items(project_id, topic_id, flashcard_dicts, "flashcard", ["q", "a"])

        # --- MCQs ---
        if topic.mcqs:
            mcq_dicts = []
            for m in topic.mcqs:
                mcq_dicts.append({
                    "q": m["q"],
                    "options": m.get("options", m.get("o", "")),
                    "answer_index": m.get("answer_index", m.get("a", "")),
                    "explanation": m.get("explanation", m.get("e", "")),
                })
            db.add_project_items(project_id, topic_id, mcq_dicts, "mcq",
                                 ["q", "options", "answer_index", "explanation"])

        # --- Short Answers ---
        if topic.short_answers:
            sa_dicts = [{"q": s["q"], "a": s["a"]} for s in topic.short_answers]
            db.add_project_items(project_id, topic_id, sa_dicts, "short_answer", ["q", "a"])


def seed_inspire_buffer_board(db) -> tuple[Project | None, list]:
    """Create and seed the Inspire Buffer Board project for VLF Radio with 10 research-backed topics.

    Returns (Project, list[ProjectTopic]).
    """
    # Create the project
    project = create_project(
        db,
        name="Inspire Buffer Board",
        description="A high-impedance buffer board designed specifically for VLF (Very Low Frequency, 3-30 kHz) radio signal acquisition, conditioning, and analysis. Based on TI, ADI, and ITU-R reference designs.",
        level="Intermediate",
        notes="VLF radio buffer board with 10 core topics covering signal acquisition, op-amp selection, PCB layout, power design, filtering, simulation, and measurement. All content sourced from authoritative datasheets and standards.",
        provider="seed",
    )
    if not project:
        return project, []

    project_id = project.id

    topics_data = [
        # =========================================================================
        # Topic 1: Buffer Circuit Concept
        # =========================================================================
        {
            "name": "Buffer Circuit Concept",
            "kind": "concept",
            "order_index": 1,
            "summary": (
                "A buffer circuit (voltage follower) is the first stage in a VLF radio receiver front-end. "
                "It provides near-infinite input impedance so it does not load the high-impedance antenna, "
                "and low output impedance so it can drive downstream filter and amplifier stages without signal degradation. "
                "For VLF signals (3-30 kHz), the buffer must have very low input bias current (to avoid loading the antenna) "
                "and low noise (to preserve weak skywave signals)."
            ),
            "role": "Core — the buffer circuit is the interface between the antenna and the rest of the receiver chain.",
            "key_points": [
                "A voltage follower uses 100% negative feedback (output connected directly to inverting input)",
                "Input impedance of a JFET-input op-amp buffer is typically 10^12-10^13 ohms (10^12-10^13 || pF)",
                "Output impedance is typically < 1 ohm (open-loop gain of 10^5+ reduces output impedance by the feedback factor)",
                "For VLF, the buffer must have bandwidth well above 30 kHz — the OPA140 has 11 MHz GBW, far exceeding VLF needs",
                "Slew rate must exceed maximum signal swing × max frequency — OPA140's 20 V/µs handles even fast transients from lightning",
            ],
            "glossary": [
                {"term": "Voltage Follower", "definition": "An op-amp circuit with unity gain (output = input) used for impedance buffering."},
                {"term": "Input Impedance", "definition": "The opposition a circuit presents to input current; higher means less loading on the source."},
                {"term": "Negative Feedback", "definition": "Feeding a portion of the output back to the inverting input to control gain and improve linearity."},
                {"term": "GBW (Gain-Bandwidth Product)", "definition": "The product of the amplifier's gain and bandwidth; constant for a given op-amp."},
            ],
            "flashcards": [
                {"q": "Why is a voltage follower used as the first stage in a VLF receiver?", "a": "Its high input impedance prevents loading the antenna, preserving the weak signal amplitude."},
                {"q": "What is the input impedance of the OPA140?", "a": "10^13 ohms || ~10 pF (from TI OPA140 datasheet, Electrical Characteristics table)."},
                {"q": "Why is slew rate important for VLF buffer circuits?", "a": "While VLF signals are slow, lightning transients and interference can produce fast edges; 20 V/µs (OPA140) handles these without distortion."},
                {"q": "What does '100% negative feedback' mean in a voltage follower?", "a": "The output is connected directly to the inverting (-) input, so the full output voltage is fed back."},
            ],
            "mcqs": [
                {
                    "q": "What is the typical open-loop gain of the OPA140?",
                    "options": ["10,000", "100,000+", "1,000,000", "500"],
                    "answer_index": 1,
                    "explanation": "From the TI OPA140 datasheet: open-loop voltage gain is typically 126 dB (≈10^6.3) at ±18V, minimum 108 dB — this is 100,000+.",
                },
                {
                    "q": "Which parameter determines how fast an op-amp output can change?",
                    "options": ["Input offset voltage", "Slew rate", "Unity-gain bandwidth", "Power-supply rejection ratio"],
                    "answer_index": 1,
                    "explanation": "Slew rate (OPA140: 20 V/µs) specifies the maximum rate of output voltage change, critical for avoiding distortion of fast transients.",
                },
            ],
            "short_answers": [
                {"q": "What is the maximum output current of the OPA140?", "a": "55 mA (TI OPA140 datasheet, Electrical Characteristics table).", "kw": ["55 mA", "OPA140", "output current", "Electrical Characteristics"]},
                {"q": "Why does a voltage follower provide high input impedance?", "a": "Because the input is connected directly to the non-inverting (+) terminal of an op-amp, which has very high impedance (OPA140: 10^13 ohms). The negative feedback ensures the output follows the input without loading the source.", "kw": ["non-inverting input", "op-amp impedance", "negative feedback", "10^13 ohms"]},
            ],
            "sources": [
                {"title": "TI OPA140 Datasheet: High-Precision, Low-Noise, 11-MHz JFET Op Amp", "url": "https://www.ti.com/lit/ds/symlink/opa140.pdf", "relevance": "Primary op-amp reference; provides GBW, slew rate, input impedance, noise specs, and pinout."},
                {"title": "ADI ADA4522-2 Datasheet: Zero-Drift Architecture", "url": "https://www.analog.com/media/en/technical-documentation/data-sheets/ADA4522-2.pdf", "relevance": "Zero-drift (chopping) architecture for ultra-low offset — useful for high-gain VLF measurement stages."},
            ],
            "confidence": "high",
            "state": "accepted",
            "origin": "seeded",
        },

        # =========================================================================
        # Topic 2: High-Z Buffer PCB Design
        # =========================================================================
        {
            "name": "High-Z Buffer PCB Design",
            "kind": "concept",
            "order_index": 2,
            "summary": (
                "High-impedance (High-Z) input PCB design focuses on minimizing leakage paths that degrade the buffer's input impedance. "
                "At VLF frequencies, the antenna signal can be in the microvolt-to-millivolt range, and even tiny leakage currents "
                "through PCB contamination, nearby traces, or insufficient clearance can swamp the signal. Key design rules include: "
                "guard rings around high-Z nodes, keeping traces short, using Teflon or FR-4 with good surface finish, "
                "and maintaining adequate clearance between the non-inverting input and any switching signals."
            ),
            "role": "Critical — a poorly laid-out High-Z node ruins the buffer's ability to preserve the weak VLF signal.",
            "key_points": [
                "Guard rings: route a trace connected to the same potential as the non-inverting input around the input pin to shunt leakage currents away",
                "Keep High-Z traces as short as possible (ideally < 1 cm) to minimize antenna pickup of unwanted interference",
                "Clearance: maintain ≥ 0.5 mm clearance between the high-Z input and any digital/signal traces",
                "PCB surface cleanliness: use conformal coating or PCB wash to prevent conductive contamination on the surface",
                "The LMC662's input bias current of 400 fA (typical) makes it even better than the OPA140 (10 pA) for ultra-high-Z applications, though its GBW is only 1.5 MHz",
            ],
            "glossary": [
                {"term": "Guard Ring", "definition": "A conductive trace surrounding a sensitive node, held at the same potential, to prevent leakage currents from reaching the node."},
                {"term": "Input Bias Current", "definition": "The small DC current flowing into an op-amp input; lower bias current means less signal loading."},
                {"term": "Clearance", "definition": "The minimum physical distance between two conductive features on a PCB."},
                {"term": "Conformal Coating", "definition": "A thin protective film applied to a PCB to prevent moisture, contamination, and leakage currents."},
            ],
            "flashcards": [
                {"q": "What is a guard ring and why is it used near a high-Z input?", "a": "A guard ring is a trace held at the same potential as the input, surrounding it to shunt leakage currents away from the sensitive node."},
                {"q": "Why is the LMC662's 400 fA input bias current better than the OPA140's 10 pA for VLF buffers?", "a": "Lower bias current means less current drawn from the antenna, preserving the weak VLF signal voltage."},
                {"q": "What PCB clearance is recommended for high-Z inputs?", "a": "At least 0.5 mm between the high-Z node and any digital or switching traces."},
            ],
            "mcqs": [
                {
                    "q": "The LMC662's input bias current is specified as:",
                    "options": ["10 pA", "400 fA", "1 nA", "50 µA"],
                    "answer_index": 1,
                    "explanation": "From the TI LMC662 datasheet: ultra-low input bias current of 400 fA typical at 25°C.",
                },
            ],
            "short_answers": [
                {"q": "What is the purpose of a guard ring in High-Z PCB design?", "a": "A guard ring is a trace held at the same potential as the high-Z input, surrounding it to shunt leakage currents away from the sensitive node.", "kw": ["guard ring", "leakage currents", "high-Z input", "PCB design"]},
                {"q": "Why is the LMC662 better than the OPA140 for ultra-high-Z applications?", "a": "The LMC662's input bias current is 400 fA (femtoamperes), which is 25× lower than the OPA140's 10 pA, drawing less current from the antenna.", "kw": ["400 fA", "input bias current", "LMC662", "OPA140", "10 pA"]},
            ],
            "sources": [
                {"title": "TI LMC662 Datasheet: CMOS Dual Operational Amplifiers", "url": "https://www.ti.com/lit/gpn/LMC662", "relevance": "Ultra-low input bias current (400 fA) specification; critical for High-Z buffer design."},
            ],
            "confidence": "high",
            "state": "accepted",
            "origin": "seeded",
        },

        # =========================================================================
        # Topic 3: PCB Layout Fundamentals
        # =========================================================================
        {
            "name": "PCB Layout Fundamentals",
            "kind": "concept",
            "order_index": 3,
            "summary": (
                "PCB layout for a VLF radio buffer board leverages the fact that VLF signals (3-30 kHz, wavelength 10-100 km) "
                "are electrically tiny on a PCB. This means transmission line effects, impedance matching, and skin effect are not concerns. "
                "However, good layout discipline is still essential for noise immunity. JLCPCB's standard fabrication capability "
                "supports 4 mil (0.10 mm) trace width/spacing, which is more than adequate for this low-current, low-speed design. "
                "Key considerations: star grounding, analog/digital separation, and trace routing order."
            ),
            "role": "Foundational — good PCB layout ensures the buffer performs as designed.",
            "key_points": [
                "JLCPCB standard: 4 mil (0.10 mm) minimum trace width and spacing on 1 oz copper (2-layer board)",
                "For current-carrying capacity, use IPC-2152: a 0.25 mm (10 mil) external trace can carry ~0.5 A with 10°C temperature rise",
                "Star grounding: all analog grounds meet at a single point (usually near the power input) to prevent ground loops",
                "Route VLF signal traces in a direct, shortest path; avoid running them parallel to any digital clock lines",
                "Use a solid ground plane on the bottom layer (if 2-layer) to provide a low-impedance return path",
                "Via stitching: use vias to connect ground planes between layers at regular intervals",
            ],
            "glossary": [
                {"term": "Star Grounding", "definition": "A grounding scheme where all ground return paths converge at a single point, preventing ground loops."},
                {"term": "IPC-2152", "definition": "The industry standard for determining current-carrying capacity of PCB traces, based on empirical thermal data."},
                {"term": "Ground Plane", "definition": "A continuous layer of copper used as a common reference and return path for all signals."},
                {"term": "Via Stitching", "definition": "Placing plated-through vias between ground pour areas on different layers to reduce ground impedance."},
            ],
            "flashcards": [
                {"q": "What is JLCPCB's minimum trace width for standard 2-layer boards?", "a": "4 mil (0.10 mm)."},
                {"q": "Why are transmission line effects not a concern for VLF PCBs?", "a": "VLF wavelengths are 10-100 km; the PCB traces are millimeters long, so they are electrically negligible (<< λ/100)."},
                {"q": "What does IPC-2152 specify?", "a": "The relationship between trace cross-sectional area, current, and temperature rise — used to size traces for current-carrying capacity."},
            ],
            "mcqs": [
                {
                    "q": "At VLF frequencies, what is the wavelength of a 10 kHz signal?",
                    "options": ["3 km", "30 km", "300 km", "3,000 km"],
                    "answer_index": 1,
                    "explanation": "Wavelength λ = c/f = 3×10^8 m/s ÷ 10,000 Hz = 30,000 m = 30 km.",
                },
            ],
            "short_answers": [
                {"q": "Why are transmission line effects not a concern for VLF PCBs?", "a": "VLF wavelengths are 10-100 km; PCB traces are millimeters long, so they are electrically negligible (<< λ/100).", "kw": ["wavelength", "transmission line", "VLF", "electrically small"]},
                {"q": "What is the purpose of via stitching on a 2-layer PCB?", "a": "Via stitching connects ground planes between layers at regular intervals, reducing ground impedance and improving EMI performance.", "kw": ["via stitching", "ground impedance", "EMI", "2-layer PCB"]},
            ],
            "sources": [
                {"title": "JLCPCB PCB Design Rules: Trace Width & Spacing", "url": "https://jlcpcb.com/blog/pcb-routing-rules-best-practices", "relevance": "JLCPCB manufacturing capabilities: 4 mil minimum trace width/spacing for 2-layer boards."},
                {"title": "PCB Trace Width Calculator: IPC-2152 Guide (JLCPCB)", "url": "https://jlcpcb.com/blog/pcb-trace-width-calculator", "relevance": "IPC-2152 formula and trace width calculation methodology."},
            ],
            "confidence": "high",
            "state": "accepted",
            "origin": "seeded",
        },

        # =========================================================================
        # Topic 4: Power Supply & Decoupling
        # =========================================================================
        {
            "name": "Power Supply & Decoupling",
            "kind": "concept",
            "order_index": 4,
            "summary": (
                "Clean power is essential for low-noise analog circuits. The OPA140 operates from a single supply of 4.5-36 V "
                "or dual ±2.25-±18 V. For a VLF buffer board, a single 9V battery is practical. The power supply must be "
                "low-noise (battery-powered is ideal), and decoupling capacitors must be placed at every power pin to shunt "
                "high-frequency noise. TI recommends 0.1 µF capacitors placed close to each IC power pin. "
                "For VLF-specific applications, a virtual ground (VCC/2) is often needed for single-supply operation to allow "
                "the signal to swing both above and below the reference point."
            ),
            "role": "Critical — noisy power directly degrades the signal-to-noise ratio of weak VLF signals.",
            "key_points": [
                "Decoupling: place a 0.1 µF ceramic capacitor within 2 mm of each op-amp V+ pin (from TI OPA140 datasheet, Application and Implementation section)",
                "Add a bulk capacitor (10-100 µF) near the power input to handle low-frequency ripple and transients",
                "Virtual ground: create a stable VCC/2 reference using a low-noise reference or a buffered voltage divider",
                "Battery power is preferred for VLF work to avoid mains hum (50/60 Hz and harmonics)",
                "The OPA140's quiescent current is only 1.8 mA typical, so battery life is excellent (~100+ hours on a 9V battery)",
                "Power-supply rejection ratio (PSRR) of the OPA140 is 126 dB at ±18 V, meaning power supply noise is heavily attenuated",
            ],
            "glossary": [
                {"term": "Decoupling Capacitor", "definition": "A small capacitor placed near an IC's power pin to shunt high-frequency noise to ground."},
                {"term": "Virtual Ground", "definition": "A reference point at half the supply voltage used as a 'ground' for single-supply AC-coupled signals."},
                {"term": "PSRR (Power-Supply Rejection Ratio)", "definition": "The ratio of output voltage change to power supply voltage change; higher is better. OPA140: 126 dB."},
                {"term": "Quiescent Current", "definition": "The current an IC draws when no signal is present; OPA140: 1.8 mA typical."},
            ],
            "flashcards": [
                {"q": "Why place decoupling capacitors close to IC power pins?", "a": "To minimize the inductance of the trace between the capacitor and the pin, ensuring high-frequency noise is shunted effectively."},
                {"q": "What is the OPA140's PSRR?", "a": "126 dB typical at ±18 V — power supply noise is attenuated by a factor of ~2 million."},
                {"q": "Why is battery power preferred over mains for VLF reception?", "a": "Mains power introduces 50/60 Hz hum and harmonics, which can fall within or near the VLF band and swamp weak signals."},
            ],
            "mcqs": [
                {
                    "q": "What capacitor value does TI recommend for decoupling the OPA140?",
                    "options": ["10 µF", "0.1 µF", "1 µF", "1000 µF"],
                    "answer_index": 1,
                    "explanation": "From the TI OPA140 Application and Implementation section: 'In most cases, 0.1-µF capacitors are adequate.'"},
                {
                    "q": "The OPA140's quiescent current is:",
                    "options": ["180 µA", "1.8 mA", "18 mA", "180 mA"],
                    "answer_index": 1,
                    "explanation": "From the TI OPA140 datasheet, Feature list and Electrical Characteristics: 1.8 mA typical quiescent current per amplifier."},
            ],
            "short_answers": [
                {"q": 'Why is battery power preferred for VLF reception?', "a": "Battery power eliminates 50/60 Hz mains hum and its harmonics, which can swamp weak VLF signals. The OPA140's low 1.8 mA quiescent current makes battery life practical (100+ hours on a 9V battery).", "kw": ['battery power', 'mains hum', '50/60 Hz', 'OPA140', '1.8 mA', 'quiescent current']},
                {"q": 'What is the purpose of a virtual ground in single-supply op-amp circuits?', "a": 'A virtual ground at VCC/2 provides a DC reference point so AC signals can swing both above and below the reference, enabling single-supply operation without a dual supply.', "kw": ['virtual ground', 'VCC/2', 'single-supply', 'AC signal', 'DC reference']}
            ],
            "sources": [
                {"title": "TI OPA140 Datasheet: Application and Implementation", "url": "https://www.ti.com/lit/ds/symlink/opa140.pdf", "relevance": "Decoupling capacitor recommendations (0.1 µF), PSRR spec (126 dB), quiescent current (1.8 mA), supply range (4.5-36 V single / ±2.25-±18 V dual)."},
            ],
            "confidence": "high",
            "state": "accepted",
            "origin": "seeded",
        },

        # =========================================================================
        # Topic 5: VLF Radio Basics
        # =========================================================================
        {
            "name": "VLF Radio Basics",
            "kind": "concept",
            "order_index": 5,
            "summary": (
                "Very Low Frequency (VLF) radio waves occupy the 3-30 kHz band, as defined by ITU-R V.431. "
                "Wavelengths range from 100 km (at 3 kHz) to 10 km (at 30 kHz). VLF waves propagate via two mechanisms: "
                "ground waves (following Earth's curvature) and Earth-ionosphere waveguide propagation. "
                "The ionosphere's D layer (60-90 km altitude) reflects VLF waves, creating a waveguide between the conductive "
                "Earth and the conductive ionosphere. This allows VLF signals to travel thousands of kilometers. "
                "Natural VLF sources include lightning (sferics, whistlers), while man-made sources include military "
                "transmitters for submarine communication and time signal stations."
            ),
            "role": "Core theory — understanding VLF propagation is essential for designing an effective receiver front-end.",
            "key_points": [
                "VLF band: 3-30 kHz (ITU-R V.431-9, Table 1), also called 'myriametric waves'",
                "Wavelength λ = c/f: 100 km at 3 kHz, 10 km at 30 kHz (c = 3×10^8 m/s)",
                "Ground waves are absorbed by Earth resistance beyond ~1,000 km; the dominant long-distance mode is Earth-ionosphere waveguide",
                "The D layer (60-90 km altitude) is the lower boundary of the waveguide; it absorbs HF/VHF but reflects VLF",
                "At 300-400 km from a transmitter, a 'modal minimum' appears where ground wave and first-hop sky wave destructively interfere",
                "Natural VLF: lightning discharges produce sferics (impulsive) and whistlers (dispersive) detectable in the 3-30 kHz band",
                "The OPA140's 11 MHz GBW provides a noise bandwidth of 11 MHz, but a VLF front-end only needs ~30 kHz bandwidth — noise is reduced by narrowing bandwidth",
            ],
            "glossary": [
                {"term": "VLF Band", "definition": "Very Low Frequency band: 3-30 kHz, wavelengths 100-10 km. Defined by ITU-R V.431-9."},
                {"term": "D Layer", "definition": "The lowest ionospheric layer (60-90 km altitude); reflects VLF radio waves back to Earth."},
                {"term": "Earth-Ionosphere Waveguide", "definition": "A natural waveguide formed by the conductive Earth (bottom) and D layer (top), confining VLF waves for long-distance propagation."},
                {"term": "Sferics", "definition": "Atmospheric radio noise from lightning discharges; broadband impulse signals prominent in the VLF band."},
                {"term": "Modal Minimum", "definition": "A distance (300-400 km from transmitter) where ground wave and first-hop sky wave interfere destructively, creating a signal minimum."},
            ],
            "flashcards": [
                {"q": "What frequency range defines the VLF band?", "a": "3-30 kHz, as defined by ITU-R V.431-9 (the most recent ITU standard for band nomenclature)."},
                {"q": "What causes VLF waves to propagate thousands of kilometers?", "a": "The Earth-ionosphere waveguide: VLF waves reflect alternately between the Earth's surface and the ionospheric D layer, traveling in a zig-zag pattern."},
                {"q": "Why narrow the bandwidth of a VLF receiver?", "a": "Narrowing bandwidth reduces the total noise power (noise ∝ √BW). A 30 kHz receiver picks up far less noise than a wideband scope."},
            ],
            "mcqs": [
                {
                    "q": "According to ITU-R V.431-9, VLF stands for:",
                    "options": ["Variable Low Frequency", "Very Low Frequency", "Vertical Linear Frequency", "Velocity Limited Frequency"],
                    "answer_index": 1,
                    "explanation": "ITU-R V.431-9 (10/2025): VLF = Very Low Frequency, 3-30 kHz, also called 'myriametric waves'."},
                {
                    "q": "The D layer of the ionosphere is located at approximately:",
                    "options": ["10-30 km", "60-90 km", "150-200 km", "400-500 km"],
                    "answer_index": 1,
                    "explanation": "The D layer is the lowest ionospheric layer, at approximately 60-90 km altitude, and it is the primary reflector of VLF radio waves."},
            ],
            "short_answers": [
                {"q": "How far can VLF ground waves propagate before attenuation dominates?", "a": "Ground waves propagate effectively up to ~1,000 km; beyond that, Earth-ionosphere waveguide propagation becomes the dominant long-distance mode.", "kw": ["ground wave", "1,000 km", "Earth-ionosphere waveguide", "attenuation"]},
                {"q": "What natural phenomenon produces VLF signals?", "a": "Lightning discharges produce sferics (impulsive broadband signals) and whistlers (dispersive signals) in the 3-30 kHz VLF band.", "kw": ["lightning", "sferics", "whistlers", "3-30 kHz", "natural VLF"]},
            ],
            "sources": [
                {"title": "Nomenclature of the frequency and wavelength bands", "url": "https://www.itu.int/dms_pub_rec/itu-r/rec/v/R-REC-V.431-9-202510-I!!PDF-E.pdf", "relevance": "Authoritative ITU standard defining VLF as 3-30 kHz ('myriametric waves')."},
                {"title": "Ionospheric VLF Radio Reflection Analysis System (arXiv 2511.20137)", "url": "https://arxiv.org/html/2511.20137", "relevance": "VLF propagation in Earth-ionosphere waveguide, D layer reflection, modal interference, ground wave vs sky wave."},
            ],
            "confidence": "high",
            "state": "accepted",
            "origin": "seeded",
        },

        # =========================================================================
        # Topic 6: Antennas — E-Field vs H-Field
        # =========================================================================
        {
            "name": "Antennas — E-Field vs H-Field",
            "kind": "concept",
            "order_index": 6,
            "summary": (
                "At VLF frequencies, antennas are electrically small (much smaller than the wavelength) and are classified by "
                "which field component they primarily respond to. E-field antennas (e.g., vertical monopoles) respond to the "
                "electric field component; they are high-impedance devices driven by voltage. H-field antennas (e.g., shielded "
                "loop antennas) respond to the magnetic field component; they are low-impedance devices driven by circulating "
                "current (Faraday's law of induction). In the near-field, E and H fields are decoupled and have different "
                "spatial dependencies. In the far-field, E/H = 377 Ω (impedance of free space). For VLF reception, H-field "
                "loops are generally preferred because they are less susceptible to local E-field interference (e.g., from power lines)."
            ),
            "role": "Critical — antenna choice determines what signals the buffer receives. The buffer's High-Z input is specifically designed for E-field (monopole) antennas.",
            "key_points": [
                "E-field antenna: vertical monopole or whip; responds to voltage (charge acceleration); open-ended; high input impedance",
                "H-field antenna: closed loop; responds to current (circulating current); low input impedance; figure-8 radiation pattern",
                "Near-field (r < λ/2π): E-field falls off as 1/r³ (electrostatic), H-field falls off as 1/r² (magnetostatic)",
                "Far-field (r > 2π²λ): E and H are coupled; E/H = 377 Ω (impedance of free space, 120π Ω)",
                "Loop antennas are less sensitive to local E-field noise (power lines, digital circuits) than monopoles",
                "For the Inspire Buffer Board: the High-Z buffer is designed for E-field monopole antennas; for H-field loops, a current-to-voltage converter (transimpedance amp) may be better",
                "At VLF, antenna size is impractical (10-100 km wavelength), so 'active antennas' with built-in amplification are standard",
            ],
            "glossary": [
                {"term": "E-Field Antenna", "definition": "An antenna responsive to the electric field component; typically a vertical monopole or dipole. High input impedance."},
                {"term": "H-Field Antenna", "definition": "An antenna responsive to the magnetic field component; typically a loop antenna. Low input impedance."},
                {"term": "Near-Field", "definition": "Region close to the antenna (r < λ/2π) where E and H fields are decoupled and have different spatial dependencies."},
                {"term": "Far-Field", "definition": "Region far from the antenna (r > 2π²λ) where E and H are coupled in a plane wave with E/H = 377 Ω."},
                {"term": "Impedance of Free Space", "definition": "377 Ω (120π Ω); the ratio of E-field to H-field in a far-field plane wave."},
            ],
            "flashcards": [
                {"q": "What is the difference between an E-field and H-field antenna?", "a": "E-field antennas (monopoles) respond to voltage/electric field and have high input impedance. H-field antennas (loops) respond to current/magnetic field and have low input impedance."},
                {"q": "How does the E-field strength change with distance in the near-field?", "a": "E-field falls off as 1/r³ (electrostatic field), while H-field falls off as 1/r² (magnetostatic field)."},
                {"q": "What is the impedance of free space?", "a": "377 Ω (120π Ω). In the far-field, E/H = 377 Ω."},
            ],
            "mcqs": [
                {
                    "q": "In the near-field region of an antenna, the electric field strength falls off approximately as:",
                    "options": ["1/r", "1/r²", "1/r³", "constant"],
                    "answer_index": 2,
                    "explanation": "From the NIST paper on ELF phenomena: in the reactive near-field, the electrostatic E-field component falls off as 1/r³."},
                {
                    "q": "Which antenna type is less susceptible to local E-field interference?",
                    "options": ["Vertical monopole", "Shielded loop (H-field)", "Yagi-Uda", "Log-periodic"],
                    "answer_index": 1,
                    "explanation": "Shielded loop (H-field) antennas respond to magnetic fields and are less affected by local electric field noise from power lines and digital circuits."},
            ],
            "short_answers": [
                {"q": "Why are H-field loop antennas preferred over E-field monopoles in noisy environments?", "a": "Shielded H-field loops respond to magnetic fields and are less susceptible to local E-field interference from power lines, digital circuits, and other sources.", "kw": ["H-field", "loop antenna", "E-field interference", "magnetic field", "shielded"]},
                {"q": "What is the impedance of free space?", "a": "377 Ω (120π Ω). In the far-field, the ratio of electric field to magnetic field equals 377 Ω for a plane wave.", "kw": ["377 ohm", "120π ohm", "impedance of free space", "far-field", "plane wave"]},
            ],
            "sources": [
                {"title": "ELF Phenomena (Electrostatic vs Electromagnetic Components)", "url": "https://nvlpubs.nist.gov/nistpubs/jres/64D/jresv64Dn4p383_A1b.pdf", "relevance": "Near-field E-field (1/r³) vs H-field (1/r²) spatial dependencies; E-field antenna (whip) vs H-field antenna (loop)."},
                {"title": "E-Field & H-Field Antennas: Differences and Comparison (electronics-notes.com)", "url": "https://www.electronics-notes.com/articles/antennas-propagation/antenna-theory/what-are-e-field-h-field-antennas-differences-comparison.php", "relevance": "Comparison table of E-field and H-field antenna characteristics, near-field vs far-field behavior."},
            ],
            "confidence": "high",
            "state": "accepted",
            "origin": "seeded",
        },

        # =========================================================================
        # Topic 7: Filter Design for VLF
        # =========================================================================
        {
            "name": "Filter Design for VLF",
            "kind": "concept",
            "order_index": 7,
            "summary": (
                "Active filters shape the frequency response of the VLF receiver front-end. A second-order Sallen-Key low-pass "
                "filter is commonly used to attenuate frequencies above the VLF band (30 kHz) and reject out-of-band interference. "
                "The Butterworth response (Q = 0.707) provides a maximally flat passband. For VLF reception, the cutoff frequency "
                "is set at approximately 30-35 kHz to pass the entire VLF band while attenuating HF/VHF interference. "
                "Multiple stages (e.g., a 4th-order filter using two Sallen-Key stages) provide steeper roll-off (-40 dB/decade) "
                "for better out-of-band rejection."
            ),
            "role": "Essential — filters remove out-of-band interference that would otherwise overload the amplifier stages.",
            "key_points": [
                "Second-order Sallen-Key low-pass filter: cutoff fc = 1 / (2π√(R1·R2·C1·C2))",
                "Quality factor Q determines the filter's resonance: Butterworth Q = 0.707 (maximally flat), Chebyshev Q > 0.707 (sharper but with ripple)",
                "For fc = 30 kHz and equal components (R1=R2=R, C1=C2=C): fc = 1/(2π·R·C), so R·C = 1/(2π·30,000) ≈ 5.3 µs",
                "Example: R = 10 kΩ, C = 530 pF (use 510 pF standard value → fc ≈ 31.2 kHz)",
                "A 4th-order filter (two Sallen-Key stages) gives -40 dB/decade roll-off, providing ~100× attenuation at 300 kHz",
                "The OPA140's 11 MHz GBW provides ample gain-bandwidth product even at gains of 10-100 for the filter stages",
                "TI Application Note SLOA049 (Active Low-Pass Filter Design) provides detailed design equations and filter tables",
            ],
            "glossary": [
                {"term": "Sallen-Key Filter", "definition": "A popular active filter topology using a single op-amp and RC networks. Can implement low-pass, high-pass, or band-pass responses."},
                {"term": "Butterworth Response", "definition": "A filter response with maximally flat passband (Q = 0.707 for 2nd order). No ripple in the passband."},
                {"term": "Cutoff Frequency", "definition": "The frequency at which the filter output drops to -3 dB (70.7%) of the passband value. fc = 1/(2π√(R1R2C1C2))."},
                {"term": "Quality Factor (Q)", "definition": "A dimensionless parameter that determines the selectivity and resonance of a filter stage."},
                {"term": "Roll-off", "definition": "The rate at which the filter attenuates signals outside the passband. Second-order = -40 dB/decade."},
            ],
            "flashcards": [
                {"q": "What is the formula for the cutoff frequency of a 2nd-order Sallen-Key low-pass filter?", "a": "fc = 1 / (2π√(R1·R2·C1·C2)). For equal R and C values: fc = 1/(2π·R·C)."},
                {"q": "What quality factor gives a Butterworth response?", "a": "Q = 0.707. This gives a maximally flat passband with no ripple."},
                {"q": "What roll-off rate does a 4th-order filter provide?", "a": "-40 dB/decade (each 10× increase in frequency beyond fc reduces the signal by a factor of 100)."},
            ],
            "mcqs": [
                {
                    "q": "For a Sallen-Key low-pass filter with R1=R2=10 kΩ and C1=C2=510 pF, the cutoff frequency is approximately:",
                    "options": ["31 kHz", "100 kHz", "3.1 kHz", "1 MHz"],
                    "answer_index": 0,
                    "explanation": "fc = 1/(2π·R·C) = 1/(2π × 10000 × 510×10^-12) ≈ 31,195 Hz ≈ 31 kHz."},
            ],
            "short_answers": [
                {"q": 'What Q factor gives a Butterworth filter response?', "a": 'Q = 0.707 gives a maximally flat Butterworth response with no passband ripple.', "kw": ['Q = 0.707', 'Butterworth', 'maximally flat', 'no ripple']},
                {"q": 'What cutoff frequency should a VLF low-pass filter have?', "a": 'Approximately 30-35 kHz to pass the entire VLF band (3-30 kHz) while attenuating HF/VHF interference above.', "kw": ['30 kHz', '35 kHz', 'cutoff frequency', 'VLF band', 'low-pass filter']}
            ],
            "sources": [
                {"title": "TI SLOA049: Active Low-Pass Filter Design", "url": "https://www.ti.com/lit/pdf/sloa049", "relevance": "Complete guide to Sallen-Key filter design: transfer functions, component selection, cutoff frequency formula, Q factor, and filter tables for Butterworth and Chebyshev responses."},
                {"title": "TI SBOA226: Single-supply 2nd-order Sallen-Key low-pass filter circuit", "url": "https://www.ti.com/lit/pdf/sboa226", "relevance": "Design methodology: normalized component values, frequency scaling, and gain considerations."},
            ],
            "confidence": "high",
            "state": "accepted",
            "origin": "seeded",
        },

        # =========================================================================
        # Topic 8: LTspice Simulation
        # =========================================================================
        {
            "name": "LTspice Simulation",
            "kind": "tool",
            "order_index": 8,
            "summary": (
                "LTspice (from Analog Devices) is a free SPICE-based simulator used to verify the design of the VLF buffer "
                "circuit before building hardware. Key simulation types: DC operating point (to verify bias voltages), AC "
                "analysis (frequency response and gain), and transient analysis (time-domain behavior). The OPA140 and "
                "LMC662 have SPICE models available from TI that can be imported for accurate simulation. "
                "Simulation helps verify gain, bandwidth, stability (phase margin), and noise performance before committing "
                "to a physical prototype."
            ),
            "role": "Practical — simulation reduces trial-and-error in hardware design and validates the buffer circuit topology.",
            "key_points": [
                "DC Operating Point analysis: verify that the op-amp inputs bias correctly (e.g., non-inverting input at antenna potential, inverting input at virtual short to same voltage)",
                "AC Analysis: sweep frequency from 1 Hz to 100 MHz with a 1 V AC source at the input to plot frequency response (Bode plot)",
                "Noise analysis: use .noise directive to plot total output noise density; the OPA140's 5.1 nV/√Hz input noise dominates at VLF",
                "Transient analysis: inject a 10 kHz sine wave (or a lightning-sferic waveform) and observe the time-domain output",
                "Stability check: use AC analysis to measure phase margin; the OPA140 is unity-gain stable but adding filter capacitance can introduce phase shift",
                "Download TI's OPA140 SPICE model from ti.com and place it in LTspice's library folder",
                "The ADA4522-2 from Analog Devices (zero-drift, 5.8 nV/√Hz, 50 pA bias current) is an alternative for even lower drift applications",
            ],
            "glossary": [
                {"term": "SPICE", "definition": "Simulation Program with Integrated Circuit Emphasis; a general-purpose analog circuit simulator."},
                {"term": "DC Operating Point", "definition": "A simulation that calculates the steady-state DC voltages and currents in the circuit."},
                {"term": "AC Analysis", "definition": "A small-signal frequency-domain simulation that sweeps frequency to plot Bode plots (gain and phase vs. frequency)."},
                {"term": "Phase Margin", "definition": "The amount of additional phase lag at unity gain before the circuit oscillates. > 45° is generally stable."},
            ],
            "flashcards": [
                {"q": "What simulation type reveals the frequency response of the buffer circuit?", "a": "AC Analysis — sweeps a small AC signal across a frequency range and plots gain (dB) and phase vs. frequency."},
                {"q": "What is the input noise density of the OPA140?", "a": "5.1 nV/√Hz (broadband) and 250 nV peak-to-peak (0.1 Hz to 10 Hz, from TI OPA140 datasheet)."},
                {"q": "Why run a DC Operating Point simulation?", "a": "To verify that all nodes are biased at the correct DC voltages — especially the virtual ground and op-amp inputs."},
            ],
            "mcqs": [
                {
                    "q": "The OPA140's 1/f noise (0.1 Hz to 10 Hz) is:",
                    "options": ["42 nV RMS", "250 nV peak-to-peak", "5.1 nV/√Hz", "120 µV"],
                    "answer_index": 1,
                    "explanation": "From TI OPA140 datasheet, Electrical Characteristics: 1/f noise (0.1 Hz to 10 Hz) = 250 nV peak-to-peak. The 42 nV RMS is the RMS equivalent, and 5.1 nV/√Hz is the broadband (white) noise."},
            ],
            "short_answers": [
                {"q": 'What simulation type reveals the frequency response of a circuit?', "a": 'AC Analysis sweeps a small AC signal across a frequency range and plots gain (dB) and phase vs. frequency (Bode plot).', "kw": ['AC analysis', 'frequency response', 'Bode plot', 'gain', 'phase']},
                {"q": "What is the OPA140's input noise density?", "a": '5.1 nV/√Hz broadband (white) noise and 250 nV peak-to-peak in the 0.1 Hz to 10 Hz 1/f region.', "kw": ['5.1 nV/rtHz', '250 nV p-p', 'input noise', 'OPA140', '1/f noise']}
            ],
            "sources": [
                {"title": "LTspice (Analog Devices)", "url": "https://www.analog.com/en/resources/design-tools-and-calculators/ltspice-simulator.html", "relevance": "Free SPICE simulator for analog circuit design; supports OPA140 and ADA4522 models."},
                {"title": "TI OPA140 SPICE Model", "url": "https://www.ti.com/tool/OPA140", "relevance": "Downloadable SPICE macro-model for accurate simulation of the OPA140 op-amp."},
            ],
            "confidence": "high",
            "state": "accepted",
            "origin": "seeded",
        },

        # =========================================================================
        # Topic 9: Signal Amplification
        # =========================================================================
        {
            "name": "Signal Amplification",
            "kind": "concept",
            "order_index": 9,
            "summary": (
                "After buffering, the weak VLF signal must be amplified to a level suitable for measurement (e.g., ADC input). "
                "Non-inverting amplifier configuration provides high input impedance and gain G = 1 + (Rf/Rg). "
                "For VLF, the gain must be high (10-1000×) because antenna signals can be in the microvolt range. "
                "However, too much gain can cause the op-amp to saturate at its supply rails. "
                "Staged amplification (multiple stages with moderate gain each) is preferred over a single high-gain stage "
                "to maintain stability and bandwidth."
            ),
            "role": "Essential — amplification brings weak VLF signals from the antenna into a measurable range for digitization or observation.",
            "key_points": [
                "Non-inverting amplifier: gain G = 1 + (Rf/Rg), input impedance is the op-amp's own input impedance (very high)",
                "Inverting amplifier: gain G = -Rf/Rg, input impedance = Rg (lower, but useful for specific applications)",
                "Staged gain: use 3-4 stages of gain ×10 each rather than one stage of gain ×10,000 — this maintains bandwidth and stability",
                "The OPA140's GBW of 11 MHz means a gain of ×100 uses 110 kHz of bandwidth, well above VLF needs",
                "Input offset voltage of the OPA140 (±120 µV max) is negligible compared to amplified signals, but the ADA4522's ±5 µV offset is even better for DC-coupled applications",
                "The LMC662's ultra-low 400 fA input bias current makes it ideal for the first amplification stage after a high-Z antenna",
                "Power supply rails limit the maximum output swing; the OPA140 is rail-to-rail output, swinging to within 0.2 V of the rails",
            ],
            "glossary": [
                {"term": "Non-inverting Amplifier", "definition": "An op-amp configuration where the input is applied to the non-inverting (+) terminal. Gain G = 1 + Rf/Rg. Output is in phase with input."},
                {"term": "Gain Staging", "definition": "Distributing total amplification across multiple op-amp stages rather than using a single high-gain stage."},
                {"term": "Slew Rate Limiting", "definition": "When the op-amp output cannot change fast enough, causing distortion. OPA140: 20 V/µs."},
                {"term": "Rail-to-Rail Output", "definition": "The op-amp output can swing very close to both supply rails, maximizing dynamic range. OPA140: within 0.2 V of rails."},
            ],
            "flashcards": [
                {"q": "What is the gain formula for a non-inverting op-amp amplifier?", "a": "G = 1 + (Rf/Rg), where Rf is the feedback resistor and Rg is the resistor to ground."},
                {
                    "q": "Why use multiple amplification stages instead of one high-gain stage?",
                    "a": "Multiple stages maintain bandwidth (GBW × 1/N per stage), improve stability (better phase margin), and reduce the impact of input offset voltage."},
                {"q": "What is the OPA140's rail-to-rail output swing?", "a": "Within 0.2 V of the supply rails (for RL = 10 kΩ), giving a swing of V- + 0.2 V to V+ - 0.2 V."},
            ],
            "mcqs": [
                {
                    "q": "If you need a total gain of ×1000, which approach is best?",
                    "options": ["One op-amp stage with Rf/Rg = 999", "Three stages, each with gain ×10", "Two stages: gain ×50 and gain ×20", "One stage with Rf/Rg = 10000"],
                    "answer_index": 1,
                    "explanation": "Three stages of gain ×10 each is best: each stage uses 1.1 MHz of the OPA140's 11 MHz GBW, maintaining excellent bandwidth and stability."},
            ],
            "short_answers": [
                {"q": 'What is the gain formula for a non-inverting amplifier?', "a": 'G = 1 + (Rf/Rg), where Rf is the feedback resistor and Rg is the resistor from inverting input to ground.', "kw": ['1 + Rf/Rg', 'non-inverting', 'gain formula', 'feedback resistor']},
                {"q": 'Why use multiple gain stages instead of one high-gain stage?', "a": "Multiple stages maintain bandwidth (each uses less of the op-amp's GBW), improve stability (better phase margin), and reduce the impact of input offset voltage.", "kw": ['gain staging', 'bandwidth', 'GBW', 'phase margin', 'stability']}
            ],
            "sources": [
                {"title": "TI OPA140 Datasheet", "url": "https://www.ti.com/lit/ds/symlink/opa140.pdf", "relevance": "GBW (11 MHz), slew rate (20 V/µs), rail-to-rail output, input offset voltage (±120 µV), supply range."},
                {"title": "ADI ADA4522-2 Datasheet: Zero Drift, Ultralow Noise Op Amp", "url": "https://www.analog.com/media/en/technical-documentation/data-sheets/ADA4522-2.pdf", "relevance": "Ultra-low offset (±5 µV), extremely low drift (22 nV/°C), 5.8 nV/√Hz noise — reference for DC-coupled precision amplification."},
            ],
            "confidence": "high",
            "state": "accepted",
            "origin": "seeded",
        },

        # =========================================================================
        # Topic 10: Troubleshooting and Measurement
        # =========================================================================
        {
            "name": "Troubleshooting and Measurement",
            "kind": "tool",
            "order_index": 10,
            "summary": (
                "Systematic debugging of the VLF buffer board involves verifying power supply rails, checking the virtual ground "
                "voltage, measuring the buffer's output with no signal, and then testing with a known signal source. "
                "A function generator can inject a 10 kHz test signal. An oscilloscope (even a basic USB scope) is used to observe "
                "the waveform. Key measurements: input bias current (should be < 10 pA for OPA140), output noise floor, "
                "and frequency response (gain vs. frequency)."
            ),
            "role": "Essential skill — troubleshooting ensures the buffer board performs as designed and helps identify issues.",
            "key_points": [
                "Step 1: Verify power supply rails (e.g., 9V battery connected correctly, virtual ground at 4.5V for single-supply operation)",
                "Step 2: Check buffer output with no input signal — measure the DC offset and noise floor",
                "Step 3: Inject a known test signal (10 kHz sine wave, 100 mVpp) and verify gain matches design",
                "Step 4: Measure frequency response — gain should be flat from DC to ~30 kHz, then roll off at the filter's cutoff",
                "Common issues: incorrect virtual ground voltage (check voltage divider resistors), oscillation (add 10-100 pF feedback capacitor), noisy power (add more decoupling)",
                "The OPA140 is stable at unity gain (G = 1), so a voltage follower will not oscillate under normal conditions",
                "Use a shielded cable for the test signal to prevent EMI pickup; keep test leads short",
                "For noise measurements, use the oscilloscope's bandwidth limit (20 MHz) and average multiple acquisitions to reduce random noise",
                "The ADA4522-2's zero-drift architecture (chopping technique) provides ±5 µV offset and 22 nV/°C drift — useful if DC accuracy matters",
            ],
            "glossary": [
                {"term": "Noise Floor", "definition": "The baseline level of unwanted noise in a measurement; signals below the noise floor are indistinguishable from noise."},
                {"term": "Oscillation", "definition": "When an amplifier becomes unstable and produces a self-sustaining output signal at a frequency determined by the feedback network."},
                {"term": "Zero-Drift Op Amp", "definition": "An op-amp (like the ADA4522) that uses internal chopping to cancel input offset voltage over time and temperature. ADA4522: ±5 µV offset, 22 nV/°C drift."},
                {"term": "Bandwidth Limit", "definition": "A filter that restricts the oscilloscope's measured bandwidth (e.g., 20 MHz), reducing displayed noise for better signal visibility."},
            ],
            "flashcards": [
                {"q": "What is the first thing to check when a buffer board produces no output?", "a": "Power supply rails — verify the battery is connected correctly and the virtual ground (if used) is at the correct voltage (e.g., 4.5V for a 9V supply)."},
                {"q": "What test signal should you use to verify a VLF buffer's gain?", "a": "A 10 kHz sine wave at a known amplitude (e.g., 100 mVpp), which falls within the VLF band and the OPA140's flat-gain region."},
                {"q": "What is a zero-drift op-amp?", "a": "An op-amp (like the ADA4522) that uses internal chopping to continuously cancel offset voltage, achieving ±5 µV offset and 22 nV/°C drift."},
            ],
            "mcqs": [
                {
                    "q": "The ADA4522-2's input offset voltage drift is:",
                    "options": ["1 µV/°C", "22 nV/°C", "1 mV/°C", "100 nV/°C"],
                    "answer_index": 1,
                    "explanation": "From the ADI ADA4522-2 datasheet: extremely low offset voltage drift of 22 nV/°C maximum, enabled by the patented chopping technique."},
                {
                    "q": "If the buffer output oscillates at high frequency, what is the first fix to try?",
                    "options": ["Increase the power supply voltage", "Add a 10-100 pF capacitor across the feedback resistor", "Replace the op-amp with a faster one", "Remove the ground connection"],
                    "answer_index": 1,
                    "explanation": "A small feedback capacitor (10-100 pF) adds dominant-pole compensation, reducing gain at high frequencies and restoring stability."},
            ],
            "short_answers": [
                {"q": "What is the first step when a buffer produces no output?", "a": "Check the power supply rails — verify the battery is connected correctly and the virtual ground (if used) is at the correct voltage.", "kw": ["power supply", "virtual ground", "battery", "first step"]},
                {"q": "What test signal verifies a VLF buffer's gain?", "a": "A 10 kHz sine wave at a known amplitude (e.g., 100 mVpp), which falls within the VLF band and the OPA140's flat-gain region.", "kw": ["10 kHz", "sine wave", "test signal", "100 mVpp", "VLF band"]},
            ],
            "sources": [
                {"title": "TI OPA140 Datasheet: Device Stability Under Capacitive Load", "url": "https://www.ti.com/lit/ds/symlink/opa140.pdf", "relevance": "OPA140 stability characteristics and compensation techniques for oscillation prevention."},
                {"title": "ADI ADA4522-2 Datasheet: Zero-Drift Architecture", "url": "https://www.analog.com/media/en/technical-documentation/data-sheets/ADA4522-2.pdf", "relevance": "Chopping technique, ±5 µV offset, 22 nV/°C drift — reference for precision measurement troubleshooting."},
            ],
            "confidence": "high",
            "state": "accepted",
            "origin": "seeded",
        },
    ]

    topics = []
    for i, td in enumerate(topics_data):
        t = _make_topic(
            name=td["name"],
            kind=td["kind"],
            summary=td["summary"],
            role=td["role"],
            key_points=td["key_points"],
            glossary=td.get("glossary", []),
            flashcards=td.get("flashcards", []),
            mcqs=td.get("mcqs", []),
            short_answers=td.get("short_answers", []),
            sources=td.get("sources", []),
            confidence=td.get("confidence", "high"),
            state=td.get("state", "accepted"),
            origin=td.get("origin", "seeded"),
        )
        t.order_index = td.get("order_index", i + 1)
        topics.append(t)

    save_project_topics(db, project_id, topics)
    return project, topics

def _make_topic(name, kind, summary, role, key_points, glossary=None,
                flashcards=None, mcqs=None, short_answers=None,
                sources=None, confidence="high", state="accepted", origin="seeded",
                concept_id=None):
    """Helper to build a ProjectTopic with study items."""
    return ProjectTopic(
        name=name,
        kind=kind,
        order_index=0,  # set by caller
        summary=summary,
        role_in_project=role,
        key_points=key_points,
        glossary=glossary or [],
        flashcards=flashcards or [],
        mcqs=mcqs or [],
        short_answers=short_answers or [],
        sources=sources or [],
        confidence=confidence,
        state=state,
        origin=origin,
        concept_id=concept_id,
    )



def load_raw_research(project_id: int) -> str:
    """Load raw research JSON for a project."""
    conn = db.get_connection()
    row = conn.execute(
        "SELECT raw_json FROM project_research WHERE project_id = ?",
        (project_id,),
    ).fetchone()
    return row["raw_json"] if row else ""


def topological_sort(topics: list[ProjectTopic]) -> list[ProjectTopic]:
    """Sort topics by prerequisites (topological sort).

    Topics with no unmet prerequisites come first.
    Within the same level, order by order_index.
    Cycles are broken by adding remaining topics by order_index.
    """
    name_set = {t.name.lower(): t for t in topics}
    topic_names = list(name_set.keys())

    adj = {n: [] for n in topic_names}
    in_degree = {n: 0 for n in topic_names}

    for t in topics:
        t_key = t.name.lower()
        for prereq in t.prerequisites:
            p_key = prereq.lower()
            if p_key in name_set and p_key != t_key:
                if p_key not in adj[t_key]:
                    adj[p_key].append(t_key)
                    in_degree[t_key] = in_degree.get(t_key, 0) + 1

    queue = sorted([n for n in topic_names if in_degree.get(n, 0) == 0],
                   key=lambda n: name_set[n].order_index)
    result = []

    while queue:
        node = queue.pop(0)
        result.append(name_set[node])
        for dep in sorted(adj.get(node, []), key=lambda d: name_set[d].order_index):
            in_degree[dep] -= 1
            if in_degree[dep] == 0:
                queue.append(dep)
        queue.sort(key=lambda n: name_set[n].order_index)

    if len(result) < len(topics):
        remaining = [t for t in topics if t.name.lower() not in {r.name.lower() for r in result}]
        remaining.sort(key=lambda t: t.order_index)
        result.extend(remaining)

    return result


def dedupe_topics(topics: list[ProjectTopic]) -> list[ProjectTopic]:
    """Dedup by normalized name (case-insensitive); keep the first occurrence."""
    seen = set()
    result = []
    for t in topics:
        key = normalize_subject(t.name).lower()
        if key and key not in seen:
            seen.add(key)
            result.append(t)
    return result


def _max_len(values: list, key: str, max_size: int) -> list:
    """Truncate string values in-place to max_size characters."""
    result = []
    for v in values:
        v = str(v) if v is not None else ""
        if len(v) > max_size:
            result.append(v[:max_size - 3] + "...")
        else:
            result.append(v)
    return result


_TOPIC_KINDS = ["lecture", "practice", "concept", "application", "other"]
_CONFIDENCE_LEVELS = ["beginner", "intermediate", "advanced"]


def validate_topic(topic: dict, index: int = 0) -> list[str]:
    """Validate a single topic dict. Returns list of error messages."""
    errors = []
    if "name" not in topic:
        errors.append(f"Topic {index}: missing 'name'")
        return errors
    if not topic.get("name").strip():
        errors.append(f"Topic {index}: empty 'name'")

    if "type" in topic:
        t = str(topic["type"]).lower()
        if t not in _TOPIC_KINDS:
            errors.append(f"Topic {index} ({topic['name']}): unknown type '{topic['type']}' — must be one of {_TOPIC_KINDS}")

    if "confidence" in topic:
        c = str(topic["confidence"]).lower()
        if c not in _CONFIDENCE_LEVELS:
            errors.append(f"Topic {index} ({topic['name']}): unknown confidence '{topic['confidence']}' — must be one of {_CONFIDENCE_LEVELS}")

    if "prerequisites" in topic:
        prereqs = topic["prerequisites"]
        if not isinstance(prereqs, list):
            errors.append(f"Topic {index} ({topic['name']}): prerequisites must be a list")
        elif prereqs and not all(isinstance(p, str) for p in prereqs):
            errors.append(f"Topic {index} ({topic['name']}): prerequisites must be strings")

    if "content" in topic and topic["content"] is not None:
        c = topic["content"]
        if not isinstance(c, dict):
            errors.append(f"Topic {index} ({topic['name']}): content must be a dict")
        elif not any(k in c for k in ["flashcards", "mcq", "short_answer"]):
            errors.append(f"Topic {index} ({topic['name']}): content must have at least one of flashcards, mcq, short_answer")
        else:
            if "flashcards" in c:
                fc = c["flashcards"]
                if not isinstance(fc, list):
                    errors.append(f"Topic {index} ({topic['name']}): flashcards must be a list")
                else:
                    for i, card in enumerate(fc):
                        if not isinstance(card, dict):
                            errors.append(f"Topic {index} ({topic['name']}) flashcard {i}: must be a dict")
                        elif "question" not in card or "answer" not in card:
                            errors.append(f"Topic {index} ({topic['name']}) flashcard {i}: missing 'question' or 'answer'")
            if "mcq" in c:
                mcqs = c["mcq"]
                if not isinstance(mcqs, list):
                    errors.append(f"Topic {index} ({topic['name']}): mcq must be a list")
                else:
                    for i, q in enumerate(mcqs):
                        if not isinstance(q, dict):
                            errors.append(f"Topic {index} ({topic['name']}) mcq {i}: must be a dict")
                        elif "question" not in q:
                            errors.append(f"Topic {index} ({topic['name']}) mcq {i}: missing 'question'")
                        elif "options" not in q:
                            errors.append(f"Topic {index} ({topic['name']}) mcq {i}: missing 'options'")
                        elif not isinstance(q.get("options"), list) or len(q.get("options", [])) < 2:
                            errors.append(f"Topic {index} ({topic['name']}) mcq {i}: options must be a list with at least 2 choices")
                        elif "correct" not in q:
                            errors.append(f"Topic {index} ({topic['name']}) mcq {i}: missing 'correct' answer")
            if "short_answer" in c:
                sa = c["short_answer"]
                if not isinstance(sa, list):
                    errors.append(f"Topic {index} ({topic['name']}): short_answer must be a list")
                else:
                    for i, a in enumerate(sa):
                        if not isinstance(a, dict):
                            errors.append(f"Topic {index} ({topic['name']}) short_answer {i}: must be a dict")
                        elif "question" not in a or "answer" not in a:
                            errors.append(f"Topic {index} ({topic['name']}) short_answer {i}: missing 'question' or 'answer'")

    return errors


def validate_research_json(json_text: str, project_name: str = "") -> list[str]:
    """Validate a research JSON string. Returns list of error messages."""
    if not json_text:
        return ["Research data is empty"]

    try:
        data = json.loads(json_text)
    except json.JSONDecodeError as e:
        return [f"Invalid JSON: {e}"]

    errors = []
    if not isinstance(data, dict):
        errors.append("Root must be a JSON object")
        return errors

    if "topics" not in data:
        errors.append("Missing 'topics' key")
        return errors

    topics = data["topics"]
    if not isinstance(topics, list):
        errors.append("'topics' must be a list")
        return errors

    if not topics:
        errors.append("Topics list is empty")

    for i, topic in enumerate(topics):
        errors.extend(validate_topic(topic, i))

    # Warn about truncated content (each field max 4000 chars)
    for i, topic in enumerate(topics):
        if "content" in topic and topic["content"]:
            c = topic["content"]
            for key in ("flashcards", "mcq", "short_answer"):
                if key in c and isinstance(c[key], list):
                    for j, item in enumerate(c[key]):
                        if isinstance(item, dict):
                            for field_name in ("question", "answer"):
                                if field_name in item and isinstance(item[field_name], str) and len(item[field_name]) > 4000:
                                    errors.append(f"Warning: topic {i} {key} {j} {field_name} truncated (>{4000} chars)")

    # Merge duplicate topics
    topic_names = [str(t["name"]).lower() for t in topics if "name" in t]
    seen = set()
    duplicates = []
    for name in topic_names:
        name_key = normalize_subject(name)
        if name_key in seen:
            duplicates.append(name)
        else:
            seen.add(name_key)

    if duplicates:
        errors.append(f"Duplicate topics (will merge): {', '.join(duplicates)}")

    return errors


def merge_topics(topics: list[dict]) -> list[dict]:
    """Merge duplicate topics (by normalized name). Keep the first occurrence.

    When merging, concatenate content fields (flashcards, mcq, short_answer).
    """
    seen = {}
    result = []
    merged_count = 0

    for topic in topics:
        name = topic.get("name", "")
        key = normalize_subject(str(name)).lower()

        if key in seen:
            # Merge into existing
            existing = seen[key]
            merged_count += 1

            # Merge prerequisites
            existing_prereqs = set(existing.get("prerequisites", []))
            new_prereqs = set(topic.get("prerequisites", []))
            existing["prerequisites"] = list(existing_prereqs | new_prereqs)

            # Merge content
            if "content" in topic and topic["content"]:
                existing_content = existing.get("content", {})
                new_content = topic["content"]
                for key_content in ("flashcards", "mcq", "short_answer"):
                    if key_content in new_content:
                        existing_items = set(existing_content.get(key_content, []))
                        new_items = set(new_content[key_content])
                        existing_content[key_content] = list(existing_items | new_items)
                existing["content"] = existing_content

        else:
            seen[key] = topic
            result.append(topic)

    if merged_count > 0:
        print(f"Merged {merged_count} duplicate topics")

    return result


@dataclass
class ProjectRequest:
    """Input to the research pipeline."""
    name: str
    description: str = ""
    level: str = "Beginner"
    teach_list: list = field(default_factory=list)
    research_list: list = field(default_factory=list)
    notes: str = ""


@dataclass
class ResearchResult:
    """Result from a research provider."""
    topics: list = field(default_factory=list)
    raw_json: str = ""
    provider: str = "manual"
    summary: str = ""
    assumptions: list = field(default_factory=list)
    validation_errors: list = field(default_factory=list)
    success: bool = True


# ---------------------------------------------------------------------------
# DB query helpers for project → subject mapping
# ---------------------------------------------------------------------------


def get_active_projects(db) -> list[Project]:
    """Return all projects with status='active', ordered by name."""
    with db._db() as conn:
        rows = conn.execute(
            "SELECT * FROM projects WHERE status = 'active' ORDER BY name"
        ).fetchall()
        return [Project.from_row(dict(row)) for row in rows]


def get_accepted_project_topics(db, project_id: int) -> list[ProjectTopic]:
    """Return all accepted project topics for a project, ordered by order_index.

    Parses JSON columns (key_points, glossary, sources) from the DB rows.
    """
    with db._db() as conn:
        rows = conn.execute(
            "SELECT * FROM project_topics WHERE project_id = ? AND state = 'accepted' ORDER BY order_index",
            (project_id,),
        ).fetchall()
        topics = []
        for row in rows:
            rd = dict(row)
            # Parse JSON columns
            kp = rd.get("key_points")
            if isinstance(kp, str):
                try:
                    rd["key_points"] = json.loads(kp)
                except (json.JSONDecodeError, TypeError):
                    rd["key_points"] = []
            else:
                rd["key_points"] = []

            gl = rd.get("glossary")
            if isinstance(gl, str):
                try:
                    rd["glossary"] = json.loads(gl)
                except (json.JSONDecodeError, TypeError):
                    rd["glossary"] = []
            else:
                rd["glossary"] = []

            # sources column actually stores flashcards in the seed data
            # so we leave it as-is (it gets parsed by from_row → flashcards)
            rd["sources"] = []  # not stored as a separate column in the seed schema
            rd["confidence"] = rd.get("confidence", "")
            rd["origin"] = rd.get("origin", "")
            rd["state"] = rd.get("state", "")
            rd["concept_id"] = rd.get("concept_id")

            topics.append(ProjectTopic.from_row(rd))
        return topics


def get_project_by_id(db, project_id) -> Project | None:
    """Return a single Project by its ID, or None if not found."""
    with db._db() as conn:
        row = conn.execute(
            "SELECT * FROM projects WHERE id = ?",
            (int(project_id) if str(project_id).isdigit() else project_id,),
        ).fetchone()
        if row is None:
            return None
        return Project.from_row(dict(row))


def get_project_topics_by_id(db, project_id: int) -> list[ProjectTopic]:
    """Return all project topics for a project, ordered by order_index.

    Parses JSON columns (key_points, glossary, sources) from the DB rows.
    Unlike get_accepted_project_topics, this returns ALL topics (not just accepted).
    """
    with db._db() as conn:
        rows = conn.execute(
            "SELECT * FROM project_topics WHERE project_id = ? ORDER BY order_index",
            (project_id,),
        ).fetchall()
        topics = []
        for row in rows:
            rd = dict(row)
            # Parse JSON columns
            kp = rd.get("key_points")
            if isinstance(kp, str):
                try:
                    rd["key_points"] = json.loads(kp)
                except (json.JSONDecodeError, TypeError):
                    rd["key_points"] = []
            else:
                rd["key_points"] = []

            gl = rd.get("glossary")
            if isinstance(gl, str):
                try:
                    rd["glossary"] = json.loads(gl)
                except (json.JSONDecodeError, TypeError):
                    rd["glossary"] = []
            else:
                rd["glossary"] = []

            rd["sources"] = []
            rd["confidence"] = rd.get("confidence", "")
            rd["origin"] = rd.get("origin", "")
            rd["state"] = rd.get("state", "")
            rd["concept_id"] = rd.get("concept_id")

            topics.append(ProjectTopic.from_row(rd))
        return topics


def seed_missing_projects(db, vault_data) -> None:
    """Seed the projects database with topics that exist in vault_data but not in any project.

    Walks through ALL subjects (including subjects whose topics have no projects)
    and creates a Project + ProjectTopics for subjects that are not already covered
    by any active project.
    """
    try:
        from data.vault_reader import TopicMastery

        # Get all active projects and their topics
        active_projects = get_active_projects(db)
        covered_subjects: set[str] = set()
        for p in active_projects:
            try:
                with db._db() as conn:
                    rows = conn.execute(
                        "SELECT name FROM project_topics WHERE project_id = ?",
                        (p.id,),
                    ).fetchall()
                    for row in rows:
                        covered_subjects.add(normalize_subject(row["name"]).lower())
            except Exception:
                continue

        # Walk vault_data subjects and seed any that aren't covered
        subjects_to_seed = []
        for subj_name, subj in vault_data.subjects.items():
            norm = normalize_subject(subj_name).lower()
            if norm in covered_subjects:
                continue
            # Seeded projects aren't 'active', so check by name too —
            # otherwise every launch would seed the same subjects again.
            if db.get_project_by_name(subj_name) is not None:
                continue

            # Collect topics from this subject (SubjectArea.topics → list[TopicMastery])
            topics_data = []
            if hasattr(subj, "topics") and subj.topics:
                for t in subj.topics:
                    if isinstance(t, TopicMastery):
                        topics_data.append(t)
                    elif isinstance(t, dict) and "name" in t:
                        topics_data.append(TopicMastery(name=t.get("name", ""), mastery=""))

            # Only seed subjects that actually have topics
            if topics_data:
                subjects_to_seed.append((subj_name, subj, topics_data))

        # Create projects for uncovered subjects
        for subj_name, subj, topics_data in subjects_to_seed:
            try:
                project = create_project(db, subj_name,
                                         description=getattr(subj, "description", "") or "",
                                         level=getattr(subj, "level", "beginner") or "beginner",
                                         provider="seed")
                if project is not None:
                    # Create a single compound topic for the subject
                    summary_parts: list[str] = []
                    key_points: list[str] = []
                    for t in topics_data:
                        tname = getattr(t, "name", str(t))
                        summary_parts.append(tname)
                        mastery = getattr(t, "mastery", "")
                        if mastery:
                            summary_parts.append(f"Mastery: {mastery}")
                        coverage = getattr(t, "coverage", "")
                        if coverage:
                            summary_parts.append(f"Cov: {coverage}")
                        notes = getattr(t, "notes", "")
                        if notes:
                            key_points.append(str(notes))

                    topic_name = f"{subj_name} — Overview"
                    project_topic = ProjectTopic(
                        name=topic_name,
                        kind="concept",
                        order_index=0,
                        summary="\n".join(summary_parts) if summary_parts else "",
                        key_points=key_points[:20],
                        glossary=[],
                        state="accepted",
                        origin="seeded",
                    )
                    save_project_topics(db, project.id, [project_topic])
                    print(f"  Seeded project: {subj_name}")
            except Exception as e:
                print(f"  Warning: Could not seed project '{subj_name}': {e}")
    except Exception as e:
        print(f"  Warning: seed_missing_projects failed: {e}")

