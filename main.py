"""
SARANSHI: Multilingual Text-to-Knowledge-Graph Demo

Default extraction:
- Rule-based multilingual NER
- Entity and relationship extraction
- Evidence-based knowledge graph generation

Optional:
- Hugging Face token-classification model
- Configure using SARANSH_NER_MODEL environment variable
"""

import csv
import io
import os
import re
import sqlite3
import unicodedata

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel


# ============================================================
# CONFIGURATION
# ============================================================

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "saranshi.db")

app = FastAPI(
    title="SARANSHI - Multilingual Knowledge Graph",
    version="2.0"
)


def normalize(text):
    return unicodedata.normalize("NFC", text)


def db():
    connection = sqlite3.connect(DB)
    connection.row_factory = sqlite3.Row
    return connection


# ============================================================
# DATABASE INITIALIZATION
# ============================================================

with db() as connection:
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS docs (
            id INTEGER PRIMARY KEY,
            title TEXT,
            text TEXT,
            lang TEXT
        );

        CREATE TABLE IF NOT EXISTS entities (
            id INTEGER PRIMARY KEY,
            name TEXT,
            type TEXT,
            UNIQUE(name, type)
        );

        CREATE TABLE IF NOT EXISTS relations (
            id INTEGER PRIMARY KEY,
            s INT,
            p TEXT,
            o INT,
            evidence TEXT,
            doc INT,
            conf REAL,
            status TEXT DEFAULT 'pending',
            UNIQUE(s, p, o, evidence)
        );
    """)


# ============================================================
# LANGUAGE AND SCRIPT DETECTION
# ============================================================

SCRIPT_RANGES = {
    "Bengali": (0x0980, 0x09FF),
    "Devanagari": (0x0900, 0x097F),
    "Tamil": (0x0B80, 0x0BFF),
    "Telugu": (0x0C00, 0x0C7F),
    "Gujarati": (0x0A80, 0x0AFF),
    "Gurmukhi": (0x0A00, 0x0A7F),
    "Kannada": (0x0C80, 0x0CFF),
    "Malayalam": (0x0D00, 0x0D7F),
    "Odia": (0x0B00, 0x0B7F),
}


def detect(text):
    chars = [ch for ch in text if ch.isalpha()]

    if not chars:
        return "unknown"

    for name, (low, high) in SCRIPT_RANGES.items():
        count = sum(low <= ord(ch) <= high for ch in chars)

        if count / len(chars) > 0.45:
            return name

    latin_count = sum(ord(ch) < 0x0250 for ch in chars)

    if latin_count / len(chars) > 0.65:
        return "English/Latin"

    return "Mixed/Other"


def preprocess(text):
    text = normalize(text)

    text = re.sub(
        r"[ \t\u200b\u200c\u200d]+",
        " ",
        text
    ).strip()

    sentences = re.split(
        r"(?<=[.!?।॥])\s+|\n+",
        text
    )

    return [
        sentence.strip()
        for sentence in sentences
        if sentence.strip()
    ]


# ============================================================
# ENTITY GAZETTEER
# ============================================================

GAZ = {
    "PERSON": [
        "রবীন্দ্রনাথ ঠাকুর",
        "কাজী নজরুল ইসলাম",
        "শেখ মুজিবুর রহমান",
        "সত্যজিৎ রায়",
        "জগদীশচন্দ্র বসু",
        "অমর্ত্য সেন",
        "সুভাষচন্দ্র বসু",
        "Bill Gates",
        "Paul Allen",
        "Sundar Pichai",
        "Narendra Modi",
        "Mahatma Gandhi",
        "Jawaharlal Nehru",
        "Ratan Tata",
        "Satya Nadella",
        "Steve Jobs",
        "Elon Musk",
        "Marie Curie",
        "Albert Einstein",
    ],

    "LOCATION": [
        "ঢাকা",
        "কলকাতা",
        "চট্টগ্রাম",
        "সিলেট",
        "রাজশাহী",
        "খুলনা",
        "দিল্লি",
        "মুম্বাই",
        "ভারত",
        "বাংলাদেশ",
        "পশ্চিমবঙ্গ",
        "শান্তিনিকেতন",
        "ত্রিপুরা",
        "আসাম",
        "ওড়িশা",
        "New Delhi",
        "Delhi",
        "Mumbai",
        "Kolkata",
        "Chennai",
        "Bengaluru",
        "Bangalore",
        "Hyderabad",
        "Redmond",
        "Washington",
        "United States",
        "USA",
        "India",
        "Bangladesh",
        "London",
        "Paris",
        "California",
        "Pune",
        "Chandigarh",
        "Himachal Pradesh",
        "Seattle",
        "South Asia",
        "Asia",
        "Europe",
        "Africa",
        "North America",
        "Middle East",
    ],

    "ORGANIZATION": [
        "বিশ্বভারতী",
        "ঢাকা বিশ্ববিদ্যালয়",
        "কলকাতা বিশ্ববিদ্যালয়",
        "বাংলাদেশ ব্যাংক",
        "প্রেসিডেন্সি কলেজ",
        "বাংলা একাডেমি",
        "Microsoft",
        "Google",
        "Apple",
        "OpenAI",
        "NASA",
        "ISRO",
        "Indian Space Research Organisation",
        "IIT Bombay",
        "IIT Delhi",
        "University of Oxford",
        "Harvard University",
        "United Nations",
        "World Bank",
    ],
}


# ============================================================
# BENGALI PATTERNS
# ============================================================

B = r"[\u0980-\u09FF]+"

BN_ORG = (
    r"(?:বিশ্ববিদ্যালয়|ব্যাংক|কলেজ|মন্ত্রণালয়|"
    r"কোম্পানি|হাসপাতাল|সংস্থা|একাডেমি)"
)

BN_TITLES = (
    r"(?:ডক্টর|ড\.|প্রফেসর|অধ্যাপক|মিস্টার|শ্রী|কবি)"
)

BN_MONTHS = (
    "জানুয়ারি|ফেব্রুয়ারি|মার্চ|এপ্রিল|মে|জুন|জুলাই|"
    "আগস্ট|সেপ্টেম্বর|অক্টোবর|নভেম্বর|ডিসেম্বর"
)


# ============================================================
# OPTIONAL HUGGING FACE MODEL
# ============================================================

HF = None
HF_ERROR = None

MODEL_NAME = os.getenv("SARANSH_NER_MODEL")

if MODEL_NAME:

    try:
        from transformers import pipeline

        HF = pipeline(
            "token-classification",
            model=MODEL_NAME,
            aggregation_strategy="simple"
        )

    except Exception as error:
        HF_ERROR = str(error)

        print(
            "Optional NER model could not be loaded:",
            HF_ERROR
        )


# ============================================================
# NAMED ENTITY RECOGNITION
# ============================================================

def ner(sentence):

    candidates = []

    # --------------------------------------------------------
    # 1. Gazetteer-based entity extraction
    # --------------------------------------------------------

    for entity_type, terms in GAZ.items():

        for term in sorted(terms, key=len, reverse=True):

            flags = re.I if all(ord(char) < 128 for char in term) else 0

            pattern = (
                r"(?<![\w])"
                + re.escape(term)
                + r"(?![\w])"
            )

            for match in re.finditer(pattern, sentence, flags):

                candidates.append(
                    (
                        match.start(),
                        match.end(),
                        match.group(),
                        entity_type,
                        0.88
                    )
                )

    # --------------------------------------------------------
    # 2. Bengali organization patterns
    # --------------------------------------------------------

    patterns = [

        (
            re.compile(
                rf"(?P<x>{B}\s+{BN_ORG})"
            ),
            "ORGANIZATION",
            0.72
        ),

        (
            re.compile(
                rf"(?P<x>{BN_TITLES}\s+{B}(?:\s+{B})?)"
            ),
            "PERSON",
            0.68
        ),

        (
            re.compile(
                rf"(?P<x>[০-৯0-9]{{4}}\s*"
                rf"(?:সাল|AD|খ্রিস্টাব্দ)?)"
            ),
            "DATE",
            0.75
        ),

        (
            re.compile(
                rf"(?P<x>[০-৯0-9]{{1,2}}\s+"
                rf"(?:{BN_MONTHS})"
                rf"(?:\s+[০-৯0-9]{{4}})?)"
            ),
            "DATE",
            0.75
        ),

        (
            re.compile(
                r"(?P<x>\b(?:19|20)\d{2}\b|"
                r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|"
                r"Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
                r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|"
                r"Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
                r"\s+\d{1,2}(?:,?\s+(?:19|20)\d{2})?)",
                re.I
            ),
            "DATE",
            0.78
        ),

        (
            re.compile(
                r"(?:\b(?:is|was|are|were)\s+"
                r"(?:a|an|the)\s+)"
                r"(?P<x>[a-z]+(?:\s+[a-z]+){0,2})\b",
                re.I
            ),
            "ENTITY",
            0.45
        ),
    ]

    for pattern, entity_type, confidence in patterns:

        for match in pattern.finditer(sentence):

            name = match.group("x")

            if entity_type == "ENTITY":

                # Only use generic descriptions when a person
                # was detected earlier in the sentence.

                has_person = any(
                    candidate[3] == "PERSON"
                    and candidate[0] < match.start("x")
                    for candidate in candidates
                )

                if not has_person:
                    continue

                words = name.split()

                stop_words = {
                    "in", "of", "at", "to", "for",
                    "by", "with", "on", "from",
                    "and", "or"
                }

                stop_index = next(
                    (
                        index
                        for index, word in enumerate(words)
                        if word.lower() in stop_words
                    ),
                    len(words)
                )

                name = " ".join(words[:stop_index][:2])

                if not name:
                    continue

            candidates.append(
                (
                    match.start("x"),
                    match.start("x") + len(name),
                    name,
                    entity_type,
                    confidence
                )
            )

    # --------------------------------------------------------
    # 3. Latin-script proper-name extraction
    # --------------------------------------------------------

    latin_pattern = re.compile(
        r"(?<![\w])"
        r"(?:[A-Z][a-zA-Z.'’-]*|[A-Z]{2,})"
        r"(?:\s+(?:[A-Z][a-zA-Z.'’-]*|[A-Z]{2,})){0,4}"
        r"(?![\w])"
    )

    for match in latin_pattern.finditer(sentence):

        raw = match.group()

        name = raw.strip(
            " .,;:!?()[]{}"
        )

        left_trim = len(raw) - len(
            raw.lstrip(" .,;:!?()[]{}")
        )

        start = match.start() + left_trim
        end = start + len(name)

        # Don't create duplicate or overlapping entities.

        overlaps = any(
            start < old_end and end > old_start
            for old_start, old_end, *_ in candidates
        )

        if overlaps:
            continue

        words = name.split()

        # Avoid sentence-start generic words.

        if (
            len(words) == 1
            and match.start() == 0
            and name not in (
                GAZ["PERSON"]
                + GAZ["LOCATION"]
                + GAZ["ORGANIZATION"]
            )
        ):
            continue

        if (
            len(words) == 1
            and name.lower() in {
                "the", "this", "that", "a", "an",
                "he", "she", "it", "they", "we", "i"
            }
        ):
            continue

        organization_keywords = re.search(
            r"\b(?:Inc|Ltd|Limited|Corporation|Company|"
            r"University|Institute|Bank|Foundation|"
            r"Organisation|Organization)\b",
            name,
            re.I
        )

        if organization_keywords or name in {"NASA", "ISRO", "IIT"}:
            entity_type = "ORGANIZATION"

        elif len(words) >= 2:
            entity_type = "PERSON"

        else:
            entity_type = "ENTITY"

        confidence = (
            0.62 if entity_type != "ENTITY" else 0.52
        )

        candidates.append(
            (
                start,
                end,
                name,
                entity_type,
                confidence
            )
        )

    # --------------------------------------------------------
    # 4. Optional machine-learning NER model
    # --------------------------------------------------------

    if HF:

        try:

            type_mapping = {
                "PER": "PERSON",
                "PERSON": "PERSON",
                "ORG": "ORGANIZATION",
                "ORGANIZATION": "ORGANIZATION",
                "LOC": "LOCATION",
                "LOCATION": "LOCATION",
                "GPE": "LOCATION",
            }

            predictions = HF(sentence)

            for item in predictions:

                entity_type = type_mapping.get(
                    item.get("entity_group", "").upper()
                )

                if entity_type:

                    candidates.append(
                        (
                            item["start"],
                            item["end"],
                            sentence[
                                item["start"]:item["end"]
                            ],
                            entity_type,
                            float(item.get("score", 0.7))
                        )
                    )

        except Exception as error:

            print("NER model prediction failed:", error)

    # --------------------------------------------------------
    # 5. Remove overlapping entities
    # --------------------------------------------------------

    candidates.sort(
        key=lambda entity: (
            -(entity[1] - entity[0]),
            entity[0]
        )
    )

    keep = []

    for entity in candidates:

        start, end = entity[0], entity[1]

        if all(
            end <= kept[0] or start >= kept[1]
            for kept in keep
        ):
            keep.append(entity)

    keep.sort()

    return [
        {
            "start": start,
            "end": end,
            "name": name,
            "type": entity_type,
            "conf": confidence
        }
        for start, end, name, entity_type, confidence in keep
    ]


# ============================================================
# RELATIONSHIP EXTRACTION
# ============================================================

REL_RULES = [

    (
        "PERSON",
        "LOCATION",
        "BORN_IN",
        [
            r"\b(?:born\s+in|birthplace\s+(?:is|was))\b",
            "জন্মগ্রহণ",
            "জন্ম"
        ]
    ),

    (
        "PERSON",
        "LOCATION",
        "LIVES_IN",
        [
            r"\b(?:lives?\s+in|resides?\s+in|living\s+in)\b",
            "বসবাস",
            "বাস করেন",
            "থাকেন"
        ]
    ),

    (
        "PERSON",
        "ORGANIZATION",
        "WORKS_FOR",
        [
            r"\b(?:works?\s+(?:at|for)|employee\s+of|employed\s+by)\b",
            "কাজ করেন",
            "চাকরি"
        ]
    ),

    (
        "PERSON",
        "ORGANIZATION",
        "STUDIED_AT",
        [
            r"\b(?:studied\s+at|graduated\s+from|student\s+at)\b",
            "পড়াশোনা",
            "পড়েন",
            "শিক্ষার্থী"
        ]
    ),

    (
        "PERSON",
        "ORGANIZATION",
        "FOUNDED",
        [
            r"\b(?:founded|co-?founded|established)\b",
            "প্রতিষ্ঠা"
        ]
    ),

    (
        "ORGANIZATION",
        "DATE",
        "FOUNDED_IN_YEAR",
        [
            r"\b(?:founded|established|started)\b",
            "প্রতিষ্ঠা"
        ]
    ),

    (
        "PERSON",
        "ENTITY",
        "IS_A",
        [
            r"\b(?:is|was|are|were)\s+(?:a|an|the)\b"
        ]
    ),

    (
        "ORGANIZATION",
        "LOCATION",
        "HEADQUARTERED_IN",
        [
            r"\b(?:headquartered\s+in|"
            r"headquarters\s+(?:is|are)\s+in)\b"
        ]
    ),

    (
        "ORGANIZATION",
        "LOCATION",
        "LOCATED_IN",
        [
            r"\b(?:located\s+in|based\s+in)\b",
            "অবস্থিত"
        ]
    ),

    (
        "LOCATION",
        "LOCATION",
        "CAPITAL_OF",
        [
            r"\b(?:is\s+the\s+capital\s+of|capital\s+of)\b",
            "রাজধানী"
        ]
    ),

    (
        "LOCATION",
        "LOCATION",
        "PART_OF",
        [
            r"\b(?:part\s+of|belongs\s+to|within|in)\b",
            "অন্তর্গত",
            "অংশ"
        ]
    ),
]


def relate(sentence, entities):

    output = []

    for index, first in enumerate(entities):

        for second in entities[index + 1:]:

            if first["name"] == second["name"]:
                continue

            if first["end"] <= second["start"]:

                between = sentence[
                    first["end"]:second["start"]
                ]

            else:

                between = sentence[
                    second["end"]:first["start"]
                ]

            for type_a, type_b, predicate, words in REL_RULES:

                if (
                    first["type"],
                    second["type"]
                ) == (type_a, type_b):

                    subject = first
                    object_entity = second

                elif (
                    second["type"],
                    first["type"]
                ) == (type_a, type_b):

                    subject = second
                    object_entity = first

                else:
                    continue

                found = False

                for word in words:

                    if word.startswith(r"\b"):

                        if re.search(word, between, re.I):
                            found = True
                            break

                    elif word in between:

                        found = True
                        break

                if found:

                    output.append(
                        {
                            "s": subject,
                            "p": predicate,
                            "o": object_entity,
                            "evidence": sentence,
                            "conf": min(
                                subject["conf"],
                                object_entity["conf"],
                                0.78
                            )
                        }
                    )

                    break

    # --------------------------------------------------------
    # Reduce duplicate relations
    # --------------------------------------------------------

    grouped = {}

    for edge in output:

        key = (
            edge["s"]["name"],
            edge["p"]
        )

        gap = abs(
            edge["o"]["start"] - edge["s"]["end"]
        )

        if (
            key not in grouped
            or gap < grouped[key][0]
        ):
            grouped[key] = (gap, edge)

    output = [
        value[1]
        for value in grouped.values()
    ]

    # --------------------------------------------------------
    # Weak co-occurrence relation fallback
    # --------------------------------------------------------

    if not output and len(entities) >= 2:

        pairs = [
            (
                abs(second["start"] - first["end"]),
                first,
                second
            )
            for index, first in enumerate(entities)
            for second in entities[index + 1:]
            if first["name"] != second["name"]
        ]

        if pairs:

            _, first, second = min(
                pairs,
                key=lambda pair: pair[0]
            )

            output.append(
                {
                    "s": first,
                    "p": "MENTIONED_WITH",
                    "o": second,
                    "evidence": sentence,
                    "conf": 0.35
                }
            )

    return output


# ============================================================
# API MODELS
# ============================================================

class Req(BaseModel):

    text: str

    title: str = "Pasted text"

    append: bool = False


# ============================================================
# DATABASE HELPERS
# ============================================================

def eid(connection, name, entity_type):

    connection.execute(
        "INSERT OR IGNORE INTO entities(name,type) VALUES(?,?)",
        (name, entity_type)
    )

    result = connection.execute(
        "SELECT id FROM entities WHERE name=? AND type=?",
        (name, entity_type)
    ).fetchone()

    return result[0]


def clear_graph(connection):

    connection.execute("DELETE FROM relations")
    connection.execute("DELETE FROM entities")
    connection.execute("DELETE FROM docs")


# ============================================================
# PROCESS TEXT AND CREATE KNOWLEDGE GRAPH
# ============================================================

@app.post("/api/process")
def process(request: Req):

    text = request.text.strip()

    if not text:

        return JSONResponse(
            {"error": "Please paste some text first."},
            status_code=422
        )

    language = detect(text)

    mentions = []
    triples = []

    with db() as connection:

        if not request.append:
            clear_graph(connection)

        document_id = connection.execute(
            "INSERT INTO docs(title,text,lang) VALUES(?,?,?)",
            (
                request.title,
                text,
                language
            )
        ).lastrowid

        for sentence in preprocess(text):

            entities = ner(sentence)

            mentions.extend(
                dict(entity, sentence=sentence)
                for entity in entities
            )

            relations = relate(sentence, entities)

            for relation in relations:

                subject_id = eid(
                    connection,
                    relation["s"]["name"],
                    relation["s"]["type"]
                )

                object_id = eid(
                    connection,
                    relation["o"]["name"],
                    relation["o"]["type"]
                )

                connection.execute(
                    """
                    INSERT OR IGNORE INTO relations
                    (s,p,o,evidence,doc,conf)
                    VALUES(?,?,?,?,?,?)
                    """,
                    (
                        subject_id,
                        relation["p"],
                        object_id,
                        sentence,
                        document_id,
                        relation["conf"]
                    )
                )

                triples.append(
                    [
                        relation["s"]["name"],
                        relation["p"],
                        relation["o"]["name"]
                    ]
                )

            # Save entities even if no relation is found.

            for entity in entities:

                eid(
                    connection,
                    entity["name"],
                    entity["type"]
                )

    return {
        "lang": language,
        "mentions": mentions,
        "triples": triples,
        "extractor": (
            "optional Indic NER model + rules"
            if HF
            else "multilingual rules/heuristics"
        ),
        "model": MODEL_NAME or None
    }


# ============================================================
# NER-ONLY API
# ============================================================

@app.post("/api/ner")
def ner_only(request: Req):

    if not request.text.strip():

        return JSONResponse(
            {"error": "Please paste some text first."},
            status_code=422
        )

    sentences = preprocess(request.text)

    return {
        "lang": detect(request.text),

        "sentences": [
            {
                "text": sentence,
                "entities": ner(sentence)
            }
            for sentence in sentences
        ]
    }


# ============================================================
# KNOWLEDGE GRAPH API
# ============================================================

@app.get("/api/graph")
def graph():

    with db() as connection:

        nodes = [
            dict(row)
            for row in connection.execute(
                "SELECT * FROM entities"
            )
        ]

        edges = [
            dict(row)
            for row in connection.execute(
                """
                SELECT
                    r.id,
                    r.s,
                    r.p,
                    r.o,
                    r.evidence,
                    r.conf,
                    r.status,
                    a.name AS sn,
                    b.name AS tn

                FROM relations r

                JOIN entities a ON a.id = r.s
                JOIN entities b ON b.id = r.o

                WHERE r.status != 'rejected'
                """
            )
        ]

    return {
        "nodes": nodes,
        "edges": edges
    }


# ============================================================
# RELATION REVIEW API
# ============================================================

@app.post("/api/relation/{rid}/{status}")
def review(rid: int, status: str):

    if status not in ("accepted", "rejected"):

        raise HTTPException(
            status_code=400,
            detail="status must be accepted or rejected"
        )

    with db() as connection:

        result = connection.execute(
            "UPDATE relations SET status=? WHERE id=?",
            (status, rid)
        )

        if result.rowcount == 0:

            raise HTTPException(
                status_code=404,
                detail="Relation not found"
            )

    return {
        "ok": True,
        "id": rid,
        "status": status
    }


# ============================================================
# RESET GRAPH
# ============================================================

@app.delete("/api/reset")
def reset():

    with db() as connection:
        clear_graph(connection)

    return {
        "ok": True,
        "message": "Knowledge graph cleared successfully"
    }


# ============================================================
# EXPORT GRAPH
# ============================================================

@app.get("/api/export")
def export(fmt: str = "json"):

    graph_data = graph()

    if fmt.lower() == "csv":

        buffer = io.StringIO()

        writer = csv.writer(buffer)

        writer.writerow(
            [
                "subject",
                "predicate",
                "object",
                "confidence",
                "status",
                "evidence"
            ]
        )

        for edge in graph_data["edges"]:

            writer.writerow(
                [
                    edge["sn"],
                    edge["p"],
                    edge["tn"],
                    edge["conf"],
                    edge["status"],
                    edge["evidence"]
                ]
            )

        return Response(
            "\ufeff" + buffer.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition":
                "attachment; filename=saranshi_triples.csv"
            }
        )

    return JSONResponse(
        graph_data,
        headers={
            "Content-Disposition":
            "attachment; filename=saranshi_graph.json"
        }
    )


# ============================================================
# WEBSITE
# ============================================================

@app.get("/")
def index():

    return FileResponse(
        os.path.join(HERE, "static", "index.html")
    )


app.mount(
    "/static",
    StaticFiles(
        directory=os.path.join(HERE, "static")
    ),
    name="static"
)