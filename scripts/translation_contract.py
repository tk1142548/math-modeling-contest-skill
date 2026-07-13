from __future__ import annotations

from collections import Counter
import csv
import hashlib
import io
import re
from typing import Any


NUMBER_RE = re.compile(r"(?<![A-Za-z])[-+]?\d+(?:[.,]\d+)*(?:[eE][-+]?\d+)?%?")
COMMAND_RE = re.compile(r"\\[A-Za-z@]+\*?")
ENVIRONMENT_RE = re.compile(r"\\(begin|end)\s*\{([^{}]+)\}")
SI_UNIT_RE = re.compile(r"\\(?:SI|si)\s*(?:\{[^{}]*\}\s*)?\{([^{}]+)\}")
PLAIN_UNIT_RE = re.compile(
    r"(?<![A-Za-z])(?:kg|mg|g|tonnes?|tons?|kt|Mt|mm|cm|km|m|s|min|h|d|days?|yr|years?|"
    r"W|kW|MW|GW|Wh|kWh|MWh|J|kJ|MJ|GJ|N|Pa|kPa|MPa|USD|CNY|RMB)(?![A-Za-z])"
)
LABEL_RE = re.compile(r"\\label\s*\{([^{}]+)\}")
REFERENCE_RE = re.compile(r"\\(?:ref|eqref|autoref|cref|Cref)\s*\{([^{}]+)\}")
CITATION_RE = re.compile(r"\\cite[A-Za-z*]*\s*\{([^{}]+)\}")
LATEX_PATH_RE = re.compile(r"\\(?:includegraphics|input|include|bibliography|addbibresource)(?:\[[^\]]*\])?\s*\{([^{}]+)\}")
GENERIC_PATH_RE = re.compile(r"(?<![A-Za-z0-9_.-])(?:[A-Za-z0-9_.-]+[/\\])+[A-Za-z0-9_.-]+\.[A-Za-z0-9]+")
CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")


def ordered_comparison(source: list[str], translated: list[str]) -> dict[str, Any]:
    first_mismatch = None
    for index, (left, right) in enumerate(zip(source, translated)):
        if left != right:
            first_mismatch = {"index": index, "source": left, "translated": right}
            break
    if first_mismatch is None and len(source) != len(translated):
        first_mismatch = {
            "index": min(len(source), len(translated)),
            "source": source[min(len(source), len(translated))] if len(source) > len(translated) else None,
            "translated": translated[min(len(source), len(translated))] if len(translated) > len(source) else None,
        }
    return {
        "passed": source == translated,
        "source_count": len(source),
        "translated_count": len(translated),
        "first_mismatch": first_mismatch,
        "source": source,
        "translated": translated,
    }


def extract_math(text: str) -> list[str]:
    patterns = [
        re.compile(r"\\begin\{(equation\*?|align\*?|gather\*?|multline\*?|alignat\*?)\}(.*?)\\end\{\1\}", re.DOTALL),
        re.compile(r"\\\[(.*?)\\\]", re.DOTALL),
        re.compile(r"\\\((.*?)\\\)", re.DOTALL),
        re.compile(r"(?<!\\)\$\$(.*?)(?<!\\)\$\$", re.DOTALL),
        re.compile(r"(?<![\\$])\$(?!\$)(.*?)(?<!\\)\$(?!\$)", re.DOTALL),
    ]
    matches: list[tuple[int, str]] = []
    for pattern in patterns:
        for match in pattern.finditer(text):
            content = match.group(2) if match.lastindex and match.lastindex >= 2 else match.group(1)
            normalized = re.sub(r"\s+", "", content)
            matches.append((match.start(), hashlib.sha256(normalized.encode("utf-8")).hexdigest()))
    return [digest for _, digest in sorted(matches)]


def extract_citation_keys(text: str) -> list[str]:
    keys: list[str] = []
    for group in CITATION_RE.findall(text):
        keys.extend(item.strip() for item in group.split(",") if item.strip())
    return keys


def extract_units(text: str) -> list[str]:
    matches: list[tuple[int, str]] = []
    for pattern in (SI_UNIT_RE, PLAIN_UNIT_RE):
        for match in pattern.finditer(text):
            matches.append((match.start(), match.group(1) if match.lastindex else match.group(0)))
    return [value for _, value in sorted(matches)]


def extract_paths(text: str) -> list[str]:
    matches: list[tuple[int, str]] = []
    occupied: list[tuple[int, int]] = []
    for match in LATEX_PATH_RE.finditer(text):
        matches.append((match.start(), match.group(1)))
        occupied.append(match.span())
    for match in GENERIC_PATH_RE.finditer(text):
        if not any(start <= match.start() < end for start, end in occupied):
            matches.append((match.start(), match.group(0).replace("\\", "/")))
    return [value for _, value in sorted(matches)]


def source_token_snapshot(text: str) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "numbers_ordered": NUMBER_RE.findall(text),
        "units_ordered": extract_units(text),
        "commands_ordered": COMMAND_RE.findall(text),
        "environments_ordered": [f"{kind}:{name}" for kind, name in ENVIRONMENT_RE.findall(text)],
        "labels_ordered": LABEL_RE.findall(text),
        "references_ordered": REFERENCE_RE.findall(text),
        "citation_keys_ordered": extract_citation_keys(text),
        "formula_hashes_ordered": extract_math(text),
        "file_paths_ordered": extract_paths(text),
    }


def glossary_pairs(csv_text: str) -> list[tuple[str, str]]:
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    pairs: list[tuple[str, str]] = []
    for row in rows:
        source = (row.get("chinese") or row.get("source_term") or row.get("canonical_term") or "").strip()
        target = (row.get("english") or row.get("target_term") or row.get("preferred_english") or "").strip()
        if source and target:
            pairs.append((source, target))
    return pairs


def glossary_check(source_text: str, translated_text: str, glossary_text: str) -> dict[str, Any]:
    def prose(text: str) -> str:
        value = re.sub(r"\\begin\{(?:equation\*?|align\*?|gather\*?|multline\*?|alignat\*?)\}.*?\\end\{[^{}]+\}", " ", text, flags=re.DOTALL)
        value = re.sub(r"(?<!\\)\$\$.*?(?<!\\)\$\$|(?<![\\$])\$(?!\$).*?(?<!\\)\$(?!\$)", " ", value, flags=re.DOTALL)
        value = re.sub(r"\\(?:label|ref|eqref|autoref|cref|Cref|cite[A-Za-z*]*|includegraphics|input|include|bibliography|addbibresource)(?:\[[^\]]*\])?\s*\{[^{}]*\}", " ", value)
        value = re.sub(r"\\(?:begin|end)\s*\{[^{}]+\}", " ", value)
        value = COMMAND_RE.sub(" ", value)
        return value.replace("{", " ").replace("}", " ")

    source_prose = prose(source_text)
    translated_prose = prose(translated_text)
    drift: list[dict[str, Any]] = []
    relevant = 0
    for source_term, target_term in glossary_pairs(glossary_text):
        source_count = source_prose.count(source_term)
        if source_count:
            relevant += 1
            target_count = translated_prose.count(target_term)
            if target_count != source_count:
                drift.append(
                    {
                        "source_term": source_term,
                        "target_term": target_term,
                        "source_count": source_count,
                        "target_count": target_count,
                    }
                )
    return {"passed": not drift, "relevant_terms": relevant, "drift": drift}


def section_fidelity(source_text: str, translated_text: str, glossary_text: str) -> dict[str, Any]:
    source = source_token_snapshot(source_text)
    translated = source_token_snapshot(translated_text)
    checks = {
        "residual_chinese": {
            "passed": not bool(CJK_RE.search(translated_text)),
            "count": len(CJK_RE.findall(translated_text)),
        },
        "numbers_and_significant_digits_ordered": ordered_comparison(source["numbers_ordered"], translated["numbers_ordered"]),
        "units_ordered": ordered_comparison(source["units_ordered"], translated["units_ordered"]),
        "latex_commands_ordered": ordered_comparison(source["commands_ordered"], translated["commands_ordered"]),
        "latex_environments_ordered": ordered_comparison(source["environments_ordered"], translated["environments_ordered"]),
        "labels_ordered": ordered_comparison(source["labels_ordered"], translated["labels_ordered"]),
        "references_ordered": ordered_comparison(source["references_ordered"], translated["references_ordered"]),
        "citation_keys_ordered": ordered_comparison(source["citation_keys_ordered"], translated["citation_keys_ordered"]),
        "formula_structure_ordered": ordered_comparison(source["formula_hashes_ordered"], translated["formula_hashes_ordered"]),
        "file_paths_ordered": ordered_comparison(source["file_paths_ordered"], translated["file_paths_ordered"]),
        "glossary": glossary_check(source_text, translated_text, glossary_text),
    }
    return {"passed": all(item["passed"] for item in checks.values()), "checks": checks, "source_tokens": source}
