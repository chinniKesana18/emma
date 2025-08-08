# from llm import llm, embeddings
# # from graph import graph
# # from langchain_community.vectorstores.neo4j_vector import Neo4jVector
# from langchain.chains.combine_documents import create_stuff_documents_chain
# from langchain.chains import create_retrieval_chain
# from langchain_core.prompts import ChatPromptTemplate

# neo4jvector = Neo4jVector.from_existing_index(
#     embeddings,  # (1)
#     graph=graph,  # (2)
#     index_name="Vector",  # (3) name of the index
#     node_label="Person",  # (4)
#     text_node_property="summary",  # (5)
#     embedding_node_property="embedding",  # (6)
#     retrieval_query="""
# RETURN
#     node.name AS text,
#     node.summary AS summary,
#     score,
#     {
#         name: node.name,
#         email: node.email,
#         contact: node.contact_number,
#         address: node.address,
#         skills: [(node)-[:HAS_SKILL]->(s:Skill) | [s.name, s.proficiency]],
#         experience: [(node)-[:HAS_EXPERIENCE]->(x:Experience) | x.duration],
#         position: [(node)-[:HELD_POSITION]->(p:Position) | p.title],
#         worked_at:[(node)-[:WORKED_AT]->(c:Company) | c.name]

#     } AS metadata
# """,
# )

# retriever = neo4jvector.as_retriever()
# instructions = (
#     "Use the given context to answer the question."
#     "If you don't know the answer, say you don't know."
#     "Context: {context}"
# )
# prompt = ChatPromptTemplate.from_messages(
#     [
#         ("system", instructions),
#         ("human", "{input}"),
#     ]
# )

# #! todo: do something similar to vec_qa here

# question_answer_chain = create_stuff_documents_chain(llm, prompt)
# plot_retriever = create_retrieval_chain(retriever, question_answer_chain)


# def get_persons_summary(input):
#     return plot_retriever.invoke({"input": input})