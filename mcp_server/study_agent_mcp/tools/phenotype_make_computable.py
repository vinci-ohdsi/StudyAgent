from __future__ import annotations

import json
import os
from typing import Any, Dict

from ._common import with_meta

_CACHE: Dict[str, Dict[str, Any]] = {}


def _prompt_dir() -> str:
    return os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "prompts", "phenotype_make_computable")
    )


def _load_text(path: str) -> str:
    with open(path, encoding="utf-8") as handle:
        return handle.read().strip()


def _load_json(path: str) -> Dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _load_knowledge() -> Dict[str, Any]:
    data = _load_json(os.path.join(_prompt_dir(), "offline_knowledge.json"))
    topics = data.get("topics")
    if not isinstance(topics, list) or not topics or len(topics) > 8:
        raise ValueError("invalid_offline_knowledge_catalog")
    ids = [item.get("id") for item in topics if isinstance(item, dict)]
    if len(ids) != len(topics) or len(set(ids)) != len(ids) or any(not isinstance(x, str) or not x for x in ids):
        raise ValueError("invalid_offline_knowledge_ids")
    for item in topics:
        if any(not isinstance(item.get(key), str) or not item[key] for key in ("version", "summary", "essential", "detail")):
            raise ValueError("invalid_offline_knowledge_topic")
        if len(item["essential"]) > 600 or len(item["detail"]) > 2000:
            raise ValueError("offline_knowledge_topic_too_large")
        sources = item.get("sources")
        if not isinstance(sources, list) or not 1 <= len(sources) <= 5 or any(not isinstance(s, str) or not 0 < len(s) <= 500 for s in sources):
            raise ValueError("offline_knowledge_sources_invalid")
    return data


def _knowledge_catalog() -> Dict[str, Any]:
    data = _load_knowledge()
    return {"version": data["version"], "topics": [{"id": x["id"], "version": x["version"], "summary": x["summary"]} for x in data["topics"]],
            "essentials": [{"id": x["id"], "version": x["version"], "text": x["essential"]} for x in data["topics"] if x["id"] in {"observation_and_drug_free_window", "entry_event_order"}]}


def _fetch_knowledge(topic_ids: list[str]) -> Dict[str, Any]:
    data = _load_knowledge()
    by_id = {x["id"]: x for x in data["topics"]}
    if not isinstance(topic_ids, list) or not topic_ids or len(topic_ids) > 2 or any(not isinstance(x, str) for x in topic_ids) or len(set(topic_ids)) != len(topic_ids) or any(x not in by_id for x in topic_ids):
        return {"error": "invalid_knowledge_request"}
    return {"catalog_version": data["version"], "topics": [{"id": x, "version": by_id[x]["version"], "text": by_id[x]["detail"], "sources": by_id[x].get("sources", [])} for x in topic_ids]}


def _load_capr_knowledge() -> Dict[str, Any]:
    data = _load_json(os.path.join(_prompt_dir(), "capr_knowledge.json"))
    docs = data.get("documents")
    if not isinstance(data.get("version"), str) or not data["version"] or not isinstance(docs, list):
        raise ValueError("invalid_capr_knowledge")
    if {d.get("id") for d in docs if isinstance(d, dict)} != {"reference", "skill"} or len(docs) != 2:
        raise ValueError("invalid_capr_knowledge_documents")
    seen = set()
    for doc in docs:
        if not isinstance(doc.get("version"), str) or not doc["version"] or not isinstance(doc.get("sections"), list) or not doc["sections"]:
            raise ValueError("invalid_capr_knowledge_document")
        for section in doc["sections"]:
            if not isinstance(section, dict) or not isinstance(section.get("id"), str) or not section["id"] or section["id"] in seen:
                raise ValueError("invalid_capr_knowledge_section")
            if not isinstance(section.get("content"), str) or not section["content"] or not isinstance(section.get("scope_fields"), list) or any(not isinstance(x, str) for x in section["scope_fields"]):
                raise ValueError("invalid_capr_knowledge_content")
            if section.get("kind") not in {"api_reference", "workflow_instruction", "worked_example", "safety_guidance"}:
                raise ValueError("invalid_capr_knowledge_kind")
            if not isinstance(section.get("heading"), str):
                raise ValueError("invalid_capr_knowledge_heading")
            seen.add(section["id"])
    return data


def _capr_knowledge_catalog() -> Dict[str, Any]:
    data = _load_capr_knowledge()
    return {"version": data["version"], "documents": [{"id": d["id"], "version": d["version"], "sections": [{k: s[k] for k in ("id", "heading", "kind", "scope_fields")} for s in d["sections"]]} for d in data["documents"]]}


def _fetch_capr_knowledge(section_ids: list[str]) -> Dict[str, Any]:
    data = _load_capr_knowledge()
    by_id = {s["id"]: s for d in data["documents"] for s in d["sections"]}
    if not isinstance(section_ids, list) or not 1 <= len(section_ids) <= 2 or any(not isinstance(x, str) for x in section_ids) or len(set(section_ids)) != len(section_ids) or any(x not in by_id for x in section_ids):
        return {"error": "invalid_capr_knowledge_request"}
    selected = [by_id[x] for x in section_ids]
    if sum(len(x["content"].encode("utf-8")) for x in selected) > 12000:
        return {"error": "capr_knowledge_request_too_large"}
    return {"version": data["version"], "sections": selected}


def _load_bundle() -> Dict[str, Any]:
    cached = _CACHE.get("bundle")
    if cached is not None:
        return cached
    base = _prompt_dir()
    payload = {
        "task": "phenotype_make_computable",
        "overview": _load_text(os.path.join(base, "overview_phenotype_make_computable.md")),
        "spec": _load_text(os.path.join(base, "spec_phenotype_make_computable.md")),
        "output_schema": _load_json(os.path.join(base, "output_schema_phenotype_make_computable.json")),
        "scope_draft_overview": _load_text(os.path.join(base, "overview_scope_draft.md")),
        "scope_draft_spec": _load_text(os.path.join(base, "spec_scope_draft.md")),
        "scope_draft_schema": _load_json(os.path.join(base, "output_schema_scope_draft.json")),
        "scope_dispositions": _load_json(os.path.join(base, "scope_dispositions.json")),
        "scope_coverage_profile": _load_json(os.path.join(base, "scope_coverage_profile.json")),
        "concept_terms_overview": _load_text(os.path.join(base, "overview_concept_terms.md")),
        "concept_terms_spec": _load_text(os.path.join(base, "spec_concept_terms.md")),
        "concept_terms_schema": _load_json(os.path.join(base, "output_schema_concept_terms.json")),
        "offline_knowledge": _knowledge_catalog(),
    }
    constraint_properties = payload["scope_draft_schema"]["properties"]["proposed_constraints"]["items"]["properties"]
    constraint_properties["kind"]["enum"] = list(payload["scope_coverage_profile"]["constraint_kinds"])
    constraint_properties["disposition"]["enum"] = list(payload["scope_dispositions"]["dispositions"])
    _CACHE["bundle"] = payload
    return payload


def register(mcp: object) -> None:
    @mcp.tool(name="phenotype_make_computable_prompt_bundle")
    def phenotype_make_computable_prompt_bundle_tool() -> Dict[str, Any]:
        return with_meta(_load_bundle(), "phenotype_make_computable_prompt_bundle")

    @mcp.tool(name="capr_knowledge_catalog")
    def capr_knowledge_catalog_tool() -> Dict[str, Any]:
        return with_meta(_capr_knowledge_catalog(), "capr_knowledge_catalog")

    @mcp.tool(name="capr_knowledge_fetch")
    def capr_knowledge_fetch_tool(section_ids: list[str]) -> Dict[str, Any]:
        return with_meta(_fetch_capr_knowledge(section_ids), "capr_knowledge_fetch")

    @mcp.tool(name="phenotype_knowledge_fetch")
    def phenotype_knowledge_fetch_tool(topic_ids: list[str]) -> Dict[str, Any]:
        return with_meta(_fetch_knowledge(topic_ids), "phenotype_knowledge_fetch")
