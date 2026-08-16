from __future__ import annotations

import re

from hunt.llm import structured_extract

_HEADING = re.compile(
    r"(?im)^\s*(?:roles?\s*(?:&|and)?\s*responsibilit(?:y|ies)|must[- ]haves?(?:\s+skills?)?|"
    r"nice[- ]to[- ]haves?|required\s+skills?|professional\s*(?:&|and)?\s*technical\s+skills|"
    r"additional\s+information|qualifications|requirements|about\s+the\s+(?:job|role|company)|"
    r"what\s+you.?ll\s+do|education|experience|preferred\s+skills?)\s*:?\s*$"
)

_INLINE_HEADING = re.compile(
    r"(Roles?\s*(?:&|and)?\s*Responsibilit(?:y|ies)|Must[- ]Have(?:\s+Skills?)?|"
    r"Nice[- ]to[- ]Have|Professional\s*(?:&|and)?\s*Technical\s+Skills|"
    r"Additional\s+Information|About\s+the\s+(?:job|role|company)|Qualifications|"
    r"Required\s+Skills?|Preferred\s+Skills?)\s*:?",
    re.I,
)


def extract_requirements(title: str, description: str) -> dict:
    schema = (
        '{"must_haves":[],"nice_to_haves":[],"years":null,"seniority":"","education":"",'
        '"location":"","work_auth":""}'
    )
    parsed = structured_extract(
        "Extract hiring requirements from this job description. JSON only. "
        "must_haves are concrete skills or tools, not soft-skill fluff.",
        f"{title}\n{description}",
        schema,
    )
    fallback = heuristic_requirements(title, description)
    if not parsed:
        return fallback
    return {
        "must_haves": _as_list(parsed.get("must_haves")) or fallback["must_haves"],
        "nice_to_haves": _as_list(parsed.get("nice_to_haves")) or fallback["nice_to_haves"],
        "years": parsed.get("years") if parsed.get("years") is not None else fallback["years"],
        "seniority": (parsed.get("seniority") or fallback["seniority"] or "")[:80],
        "education": (parsed.get("education") or fallback["education"] or "")[:120],
        "location": (parsed.get("location") or fallback["location"] or "")[:200],
        "work_auth": (parsed.get("work_auth") or "")[:80],
    }


def heuristic_requirements(title: str, description: str) -> dict:
    text = description or ""
    sections = split_job_sections(text)
    must = _bullets(_section(sections, "must have", "required skill"))
    if not must:
        must = _bullets(_section(sections, "professional technical", "qualification"))
    nice = _bullets(_section(sections, "nice to have", "preferred"))
    extra = _section(sections, "additional")
    blob = f"{title}\n{text}"
    years = None
    ym = re.search(r"(?:at least|minimum|min\.?)?\s*(\d+)\+?\s*(?:years?|yrs)\b", blob, re.I)
    if ym:
        years = int(ym.group(1))
    education = ""
    if re.search(r"b\.?\s*tech|bachelor|b\.e\.|be\b|undergraduate", blob, re.I):
        education = "Bachelor's (B.Tech or equivalent)"
    elif re.search(r"master|m\.?\s*tech|mba", blob, re.I):
        education = "Master's"
    location = ""
    loc = re.search(r"location\s*[:\-]\s*([^\n.]{3,80})", extra or blob, re.I)
    if loc:
        location = loc.group(1).strip()
    return {
        "must_haves": must[:12],
        "nice_to_haves": nice[:8],
        "years": years,
        "seniority": "",
        "education": education,
        "location": location[:200],
        "work_auth": "",
    }


def split_job_sections(text: str) -> dict[str, str]:
    raw = (text or "").replace("\r\n", "\n").strip()
    if not raw:
        return {}
    if _HEADING.search(raw):
        heads = [re.sub(r"[^a-z0-9]+", " ", h.lower()).strip() for h in _HEADING.findall(raw)]
        out: dict[str, str] = {}
        chunks = _HEADING.split(raw)
        body0 = chunks[0]
        if body0.strip():
            out["about"] = body0.strip()
        for i, head in enumerate(heads):
            key = re.sub(r"[^a-z0-9]+", " ", head).strip()
            if i + 1 < len(chunks):
                out[key] = chunks[i + 1].strip()
        return out
    matches = list(_INLINE_HEADING.finditer(raw))
    if not matches:
        return {"about": raw}
    out = {}
    if matches[0].start() > 0:
        out["about"] = raw[: matches[0].start()].strip()
    for i, m in enumerate(matches):
        key = re.sub(r"[^a-z0-9]+", " ", m.group(1).lower()).strip()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(raw)
        out[key] = raw[m.end() : end].strip()
    return out


def _section(sections: dict[str, str], *needles: str) -> str:
    for key, val in sections.items():
        if any(n in key for n in needles):
            return val
    return ""


def has_requirements(reqs: dict | None) -> bool:
    if not reqs or not isinstance(reqs, dict):
        return False
    return bool(reqs.get("must_haves") or reqs.get("nice_to_haves") or reqs.get("years") or reqs.get("education"))


def _bullets(block: str) -> list[str]:
    if not block:
        return []
    items: list[str] = []
    for line in block.splitlines():
        t = re.sub(r"^[-•*●]\s*", "", line.strip())
        t = re.sub(r"^\d+[.)]\s*", "", t)
        if 2 < len(t) < 160 and not _HEADING.match(t):
            items.append(t)
    if items:
        return items
    bits = [b.strip(" .;") for b in re.split(r"[•●]|,|;", block) if 2 < len(b.strip()) < 80]
    return bits[:12]


def _as_list(value) -> list[str]:
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()][:12]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []
