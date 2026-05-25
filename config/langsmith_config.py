from dotenv import load_dotenv

import os

load_dotenv()

# ---------------------------------------------------
# LANGSMITH CONFIG
# ---------------------------------------------------

os.environ["LANGCHAIN_TRACING_V2"] = "true"

os.environ["LANGCHAIN_API_KEY"] = os.getenv(

    "LANGCHAIN_API_KEY"
)

os.environ["LANGCHAIN_PROJECT"] = os.getenv(

    "LANGCHAIN_PROJECT"
)