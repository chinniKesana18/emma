from llm import llm  # Your existing LLM instance (can be OpenAI)
from langchain.chains import RetrievalQA
from langchain_community.document_loaders import Docx2txtLoader
from langchain.text_splitter import CharacterTextSplitter
from langchain_openai import OpenAIEmbeddings
from langchain_community.vectorstores import Chroma  # Simpler alternative to FAISS
from langchain.prompts import PromptTemplate
from pathlib import Path
import os

# 1. Load and process document (unchanged from your original)
doc_path = Path("D:/Github/HGT_HYD/ChatAI-Agent-main/project/emma/tools/emma.docx")
loader = Docx2txtLoader(str(doc_path))
documents = loader.load()

text_splitter = CharacterTextSplitter(
    chunk_size=1000,
    chunk_overlap=200,
    separator="\n"
)
texts = text_splitter.split_documents(documents)

# 2. Replace HuggingFace with OpenAI embeddings
embeddings = OpenAIEmbeddings()  # Uses text-embedding-ada-002 by default

# 3. Replace FAISS with Chroma (maintaining same interface)
docsearch = Chroma.from_documents(texts, embeddings)

# 4. Your original prompt template (unchanged)
prompt_template = """You are an AI assistant analyzing given documents thoroughly to answer the questions asked. 
Use the following context to answer the question.
If the answer isn't in the context, say you don't know.

Context:
{context}

Question: {question}
Answer:"""
PROMPT = PromptTemplate(
    template=prompt_template,
    input_variables=["context", "question"]
)

# 5. EXACTLY your desired output structure
cypher_qa_kf = RetrievalQA.from_chain_type(
    llm=llm,
    chain_type="stuff",
    retriever=docsearch.as_retriever(search_kwargs={"k": 3}),
    chain_type_kwargs={"prompt": PROMPT},
    verbose=True,
    return_source_documents=True
)