"""The LangGraph graph that handles ONE claim.

    START -> agent <-> tools
             ^   |
    try again|   v
             check -> rules -> END

A claim with cached facts goes straight from START to rules.
"""

from pathlib import Path
from typing import Annotated, TypedDict

from langchain_core.messages import HumanMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode

from . import config
from .facts import Facts, FactsError, read_facts
from .inputs import Inputs
from .llm import ModelClient
from .prompt import build_messages
from .rules import apply_rules
from .tools import make_lookup_tools


class NoAnswerError(Exception):
    """The model did not report usable facts."""


class ClaimState(TypedDict):
    claim_id: int
    messages: Annotated[list, add_messages]  # new messages are added to the conversation
    turns: int                               # how many times the model has replied
    facts: Facts | None                      # what the model reported
    row: dict | None                         # the final results.csv row


def build_graph(inputs: Inputs, client: ModelClient):
    def agent(state: ClaimState) -> dict:
        """Ask the model for its next step."""
        if state["turns"] >= config.MAX_TURNS:
            raise NoAnswerError(f"the model reported no usable facts in {config.MAX_TURNS} turns")
        reply = client.ask(state["messages"])
        new_messages = [reply]
        if not reply.tool_calls:
            new_messages.append(HumanMessage(content="Continue by calling one of the tools."))
        return {"messages": new_messages, "turns": state["turns"] + 1}

    def after_agent(state: ClaimState) -> str:
        calls = getattr(state["messages"][-1], "tool_calls", [])
        if not calls:
            return "agent"
        return "check" if any(call["name"] == "submit_facts" for call in calls) else "tools"

    def check(state: ClaimState) -> dict:
        """Accept the submitted facts, or tell the model what is wrong with them."""
        claim = inputs.claims[state["claim_id"]]
        calls = state["messages"][-1].tool_calls
        submitted = next(call["args"] for call in calls if call["name"] == "submit_facts")
        try:
            if not has_read(claim.document, state["messages"]):
                raise FactsError(f"You have not read {claim.document} yet.")
            return {"facts": read_facts(submitted, claim, inputs.documents[claim.document])}
        except FactsError as error:
            print(f"    asking the model again: {error}", flush=True)
            answer = f"Not accepted. {error} Correct this and call submit_facts again."
            return {"messages": [ToolMessage(content=answer, tool_call_id=call["id"]) for call in calls]}

    def rules(state: ClaimState) -> dict:
        return {"row": apply_rules(state["claim_id"], state["facts"], inputs)}

    graph = StateGraph(ClaimState)
    graph.add_node("agent", agent)
    graph.add_node("tools", ToolNode(make_lookup_tools(inputs)))
    graph.add_node("check", check)
    graph.add_node("rules", rules)

    def rules_or_agent(state: ClaimState) -> str:
        return "rules" if state["facts"] else "agent"

    graph.add_conditional_edges(START, rules_or_agent, ["rules", "agent"])
    graph.add_conditional_edges("agent", after_agent, ["agent", "tools", "check"])
    graph.add_edge("tools", "agent")
    graph.add_conditional_edges("check", rules_or_agent, ["rules", "agent"])
    graph.add_edge("rules", END)
    return graph.compile()


def has_read(document: str, messages: list) -> bool:
    """True if read_pdf already returned this document earlier in the conversation."""
    return any(
        call["name"] == "read_pdf" and Path(str(call["args"].get("document"))).name == document
        for message in messages[:-1]
        for call in getattr(message, "tool_calls", [])
    )


def start_state(claim_id: int, cached: Facts | None = None) -> ClaimState:
    """A fresh state per claim, so nothing carries over from the previous one."""
    messages = [] if cached else build_messages(claim_id)
    return {"claim_id": claim_id, "messages": messages, "turns": 0, "facts": cached, "row": None}
