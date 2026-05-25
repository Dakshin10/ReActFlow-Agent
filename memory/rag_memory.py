from langchain_core.documents import Document

from memory.vector_store import vector_store

# ---------------------------------------------------
# SAVE MEMORY
# ---------------------------------------------------

def save_memory(text: str):

    document = Document(

        page_content=text
    )

    vector_store.add_documents([

        document
    ])

# ---------------------------------------------------
# RETRIEVE MEMORY
# ---------------------------------------------------

def retrieve_memory(query: str):

    results = vector_store.similarity_search(

        query,

        k=3
    )

    return results