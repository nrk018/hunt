from __future__ import annotations

from typing import Any, TypedDict

from hunt.llm import llm_available
from hunt.resume import parse_profile


class ResumeState(TypedDict, total=False):
    text: str
    profile: dict[str, Any]
    parser: str


def run_resume_graph(text: str) -> dict[str, Any]:
    """LangGraph when available; same parse_profile path either way."""
    if llm_available():
        try:
            from langgraph.graph import END, START, StateGraph

            def parse(state: ResumeState) -> ResumeState:
                return {"profile": parse_profile(state["text"]), "parser": "langchain"}

            g = StateGraph(ResumeState)
            g.add_node("parse", parse)
            g.add_edge(START, "parse")
            g.add_edge("parse", END)
            out = g.compile().invoke({"text": text})
            return out.get("profile") or parse_profile(text)
        except Exception:
            pass
    return parse_profile(text)
