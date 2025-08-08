import streamlit as st
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_community.vectorstores import Neo4jVector
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from langchain_experimental.graph_transformers import LLMGraphTransformer
from langchain.schema import Document
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_community.graphs import Neo4jGraph
import pandas as pd
from typing import List
from dotenv import load_dotenv
import os
import neo4j
from neo4j import GraphDatabase

load_dotenv()
os.environ["OPENAI_API_KEY"] =os.getenv("OPENAI_API_KEY")

# neo4j_uri = os.getenv("NEO4J_URI")
# neo4j_user = os.getenv("NEO4J_USERNAME")
# neo4j_password = os.getenv("NEO4J_PASSWORD")

# Initialize Neo4j driver
# neo4j_driver = GraphDatabase.driver(neo4j_uri, auth=(neo4j_user, neo4j_password))

# # Initialize Neo4jGraph (Check documentation for the exact parameters needed)
# neo4j_graph = Neo4jGraph(
#     url=neo4j_uri,
#     username=neo4j_user,
#     password=neo4j_password
# )

# Initialize OpenAI Embeddings
embeddings = OpenAIEmbeddings()

# vector_index = Neo4jVector.from_existing_graph(
 
#     embedding=embeddings,
 
#     search_type="hybrid",
 
#     node_label="Person",
 
#     text_node_properties=["name"],
 
#     embedding_node_property="name_embedding",
 
#     url=neo4j_uri,
 
#     username=neo4j_user,
 
#     password=neo4j_password
 
# )

# next step is to create indexes on embeddings.