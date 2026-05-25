from langgraph.graph import StateGraph, END

from typing import TypedDict

from agents.planner_agent import planner_agent
from agents.research_agent import run_research
from agents.summarizer_agent import summarizer_agent


# ---------------------------------------------------
# STATE
# ---------------------------------------------------

class GraphState(TypedDict):

    user_query: str

    tasks: list

    research_results: list

    final_response: str


# ---------------------------------------------------
# PLANNER NODE
# ---------------------------------------------------

def planner_node(state):

    result = planner_agent.invoke({

        "user_query": state["user_query"]
    })

    return {

        "tasks": result.tasks
    }


# ---------------------------------------------------
# RESEARCH NODE
# ---------------------------------------------------

def research_node(state):

    results = []

    for task in state["tasks"]:

        research = run_research(task)

        results.extend(research.findings)

    return {

        "research_results": results
    }


# ---------------------------------------------------
# SUMMARIZER NODE
# ---------------------------------------------------

def summarizer_node(state):

    response = summarizer_agent.invoke({

        "user_query": state["user_query"],

        "research_data": state["research_results"]
    })

    return {

        "final_response": response.content
    }


# ---------------------------------------------------
# GRAPH
# ---------------------------------------------------

graph = StateGraph(GraphState)

graph.add_node(

    "planner",

    planner_node
)

graph.add_node(

    "research",

    research_node
)

graph.add_node(

    "summarizer",

    summarizer_node
)

# ---------------------------------------------------
# EDGES
# ---------------------------------------------------

graph.set_entry_point(

    "planner"
)

graph.add_edge(

    "planner",

    "research"
)

graph.add_edge(

    "research",

    "summarizer"
)

graph.add_edge(

    "summarizer",

    END
)

# ---------------------------------------------------
# COMPILE
# ---------------------------------------------------

workflow = graph.compile()