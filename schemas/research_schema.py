from pydantic import BaseModel, Field

# ---------------------------------------------------
# SOURCE MODEL
# ---------------------------------------------------

class Source(BaseModel):

    title: str

    url: str

    content: str

# ---------------------------------------------------
# RESEARCH RESULT
# ---------------------------------------------------

class ResearchResult(BaseModel):

    findings: list[str] = Field(

        description="""
        Important research findings
        """
    )

    sources: list[Source] = Field(

        description="""
        Sources used during research
        """
    )