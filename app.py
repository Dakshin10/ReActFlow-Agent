import gradio as gr

from graph.workflow import workflow

# ---------------------------------------------------
# RUN WORKFLOW
# ---------------------------------------------------

def run_travel_agent(user_query):

    result = workflow.invoke({

        "user_query": user_query
    })

    return result["final_response"]

# ---------------------------------------------------
# UI
# ---------------------------------------------------

with gr.Blocks(

    theme=gr.themes.Soft(),

    title="ReActFlow-Agent"
    
) as demo:

    gr.Markdown("""

# 🔥 ReActFlow-Agent

### Multi-Agent Autonomous Travel Planner

Agents:
- Planner Agent
- Research Agent
- Summarizer Agent

Powered by:
- LangGraph
- Groq
- Tavily
- Multi-Agent AI
""")

    user_input = gr.Textbox(

        lines=8,

        label="Travel Request",

        placeholder="""
Plan a 7-day Switzerland trip for a student traveler...
"""
    )

    submit_btn = gr.Button(

        "Run Multi-Agent System",

        variant="primary"
    )

    output = gr.Markdown()

    submit_btn.click(

        fn=run_travel_agent,

        inputs=user_input,

        outputs=output
    )

# ---------------------------------------------------
# LAUNCH
# ---------------------------------------------------

demo.launch()