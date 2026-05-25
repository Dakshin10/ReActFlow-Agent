from langchain_chroma import Chroma

from langchain_huggingface import HuggingFaceEmbeddings

# ---------------------------------------------------
# EMBEDDINGS
# ---------------------------------------------------

embeddings = HuggingFaceEmbeddings(

    model_name="sentence-transformers/all-MiniLM-L6-v2"
)

# ---------------------------------------------------
# VECTOR STORE
# ---------------------------------------------------

vector_store = Chroma(

    collection_name="travel_memory",

    embedding_function=embeddings,

    persist_directory="./chroma_db"
)