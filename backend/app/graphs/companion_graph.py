from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from app.graphs.companion_state import CompanionState
from app.graphs.nodes.perceive import perceive_node
from app.graphs.nodes.reason import reason_node
from app.graphs.nodes.act import act_node
from app.graphs.nodes.reflect import reflect_node

_compiled_graph = None
_checkpointer = None


def build_companion_graph():
    graph = StateGraph(CompanionState)

    graph.add_node("perceive", perceive_node)
    graph.add_node("reason", reason_node)
    graph.add_node("act", act_node)
    graph.add_node("reflect", reflect_node)

    graph.set_entry_point("perceive")
    graph.add_edge("perceive", "reason")
    graph.add_edge("reason", "act")
    graph.add_edge("act", "reflect")
    graph.add_edge("reflect", END)

    return graph


async def get_compiled_graph():
    global _compiled_graph, _checkpointer
    if _compiled_graph is not None:
        return _compiled_graph

    _checkpointer = MemorySaver()
    graph = build_companion_graph()
    _compiled_graph = graph.compile(checkpointer=_checkpointer)
    return _compiled_graph

