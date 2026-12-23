"""Generate a sourced, human-reviewable long-form script using local Ollama."""

import re

from app.providers.ollama import OllamaLanguageModelProvider

SYSTEM_PROMPT = """You are a careful long-form video scriptwriter. Write an original finished voiceover script, not an outline, synopsis, template, or production advice. Follow the supplied editorial plan and audience. Keep facts, attributed opinions, and your analysis distinct. Use only supplied research for factual claims; do not invent events, quotations, numbers, sources, or citations. Where research is missing or contradictory, say so plainly in the narration. Cite factual paragraphs inline as [source:UUID] using only supplied evidence IDs. Use natural spoken language, a compelling but honest opening, clear narrative progression, purposeful transitions, and a substantive conclusion. Return Markdown only, with section headings and the complete narration."""


def create_finished_script(
    *,
    title: str,
    synopsis: str,
    target_duration_seconds: int,
    plan: dict,
    profile: dict,
    editorial_format: dict,
    evidence: list[dict],
    provider: OllamaLanguageModelProvider | None = None,
) -> dict:
    provider = provider or OllamaLanguageModelProvider()
    sources = [
        {
            "id": str(item["id"]),
            "type": item.get("kind"),
            "text": str(item.get("text", ""))[:2200],
            "claim": item.get("claim_text"),
            "relation": item.get("relation"),
            "reliability": item.get("reliability"),
            "confidence": item.get("confidence"),
            "source_title": item.get("source_title"),
            "publisher": item.get("publisher"),
            "url": item.get("source_url"),
        }
        for item in evidence[:12]
    ]
    duration_minutes = target_duration_seconds / 60
    prompt = f"""Write a finished long-form video script for this production.

TITLE: {title}
SYNOPSIS: {synopsis}
TARGET RUNTIME: {duration_minutes:.1f} minutes (roughly {round(duration_minutes * 130)} spoken words at 130 words per minute)
AUDIENCE: {profile.get('audience', 'General audience')}
VOICE: {profile.get('voice_style', 'clear documentary')}
EDITORIAL FORMAT: {editorial_format.get('name', 'Documentary')}
FORMAT RULES: {editorial_format.get('config', {})}
FRAMING: {plan.get('framing', '')}
VIEWER PROMISE: {plan.get('promise', '')}
TONE: {plan.get('tone', 'clear and engaging')}
SPOILER POLICY: {plan.get('spoiler_policy') or 'No explicit restriction supplied'}

RESEARCH RECORDS (unassessed records are leads, not established facts):
{sources}

Write a complete narration script with a specific opening hook, a logical story arc, enough detail for the requested runtime, and an ending that answers the opening question as far as evidence permits. Do not pad with repeated claims. Use inline [source:<id>] references for supported factual paragraphs. Attribute opinions to their source. Include uncertainty and meaningful counterevidence where supplied. If evidence is thin, narrow the claims and state the limitations instead of filling gaps with invented detail. Do not include stage directions or visual notes in the voiceover."""
    generated = provider.generate_text(SYSTEM_PROMPT, prompt)
    word_count = len(re.findall(r"\b[\w'-]+\b", generated.text))
    minimum_words = max(80, int(target_duration_seconds * 130 / 60 * 0.5))
    if word_count < minimum_words or len(re.findall(r"(?m)^#{1,3}\s+", generated.text)) < 3:
        raise ValueError("Local model output was too short or not structured as a finished script; no script version was saved")
    known_ids = {item["id"] for item in evidence}
    cited_ids = set(re.findall(r"\[source:([0-9a-fA-F-]{36})\]", generated.text))
    unknown_ids = sorted(cited_ids - known_ids)
    if unknown_ids:
        raise ValueError("Local model cited evidence IDs that were not supplied; no script version was saved")
    return {
        "content": generated.text,
        "word_count": word_count,
        "target_words": round(duration_minutes * 130),
        "cited_evidence_ids": sorted(cited_ids),
        "uncited_source_count": len(sources) - len(cited_ids),
        "provider": "ollama-local",
        "model": generated.model,
        "usage": {"input_tokens": generated.input_tokens, "output_tokens": generated.output_tokens},
    }
