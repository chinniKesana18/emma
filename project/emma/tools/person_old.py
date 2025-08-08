# from llm import llm, embeddings
# # from graph import graph
# # from langchain_community.vectorstores.neo4j_vector import Neo4jVector
# from langchain.chains.combine_documents import create_stuff_documents_chain
# from langchain.chains import create_retrieval_chain
# from langchain_core.prompts import ChatPromptTemplate
# # from tools.mail import sendmail
# from tools.mail import send_email_ticket
# from tools.calls import Caller

# # class PersonOps:
# #     name_vector = Neo4jVector.from_existing_index(
# #             embeddings,  # (1)
# #             graph=graph,  # (2)
# #             index_name="person_name_index",  # (3) name of the index
# #             node_label="Person",  # (4)
# #             text_node_property="name",  # (5)
# #             # embedding_node_property="embedding",  # (6)
# #             retrieval_query="""
# #         RETURN
# #             node.name AS text,
# #             score,
# #             {
# #                 name: node.name,
# #                 email: node.email,
# #                 contact: node.contact_number,
# #                 address: node.address
# #             } AS metadata
# #         """,
# #         )
#     # @staticmethod
#     # def search_person_by_name(q,k=1):
#     #     vector_results = PersonOps.name_vector.similarity_search(q, k=k)
#     #     return vector_results
        

#     # not working for some unknown reason as of 17-11-2024
#     # but i will know why soon.
#     # @staticmethod
#     # def search_person_by_name(q,k=1):
#     #     # vector_results = PersonOps.name_vector.similarity_search(q, k=k)
#     #     retriever = PersonOps.name_vector.as_retriever()
#     #     input = f"find the email of {q}"
#     #     instructions = (
#     #         "Use the given context to answer the question."
#     #         "If you don't know the answer, say you don't know."
#     #         "Context: {context}"
#     #     )
#     #     prompt = ChatPromptTemplate.from_messages(
#     #         [
#     #             ("system", instructions),
#     #             ("human", "{input}"),
#     #         ]
#     #     )
#     #     qa_chain = create_stuff_documents_chain(llm, prompt)
#     #     email_retriever = create_retrieval_chain(retriever, qa_chain)
#     #     res = email_retriever.invoke({"input":input})
#     #     # print(res)
#     #     # return vector_results
#     #     return res

#     @staticmethod
#     def send_mail(q):
#         print(f"sending mail to {q}")
#         vector_results = PersonOps.search_person_by_name(q,10)
#         # return 
#         print(vector_results)
#         #todo: find best matching
#         pname = vector_results[0].metadata["name"]
#         pemail = vector_results[0].metadata["email"]
#         # SEND MAIL TO pemail
#         if pemail == None or pemail.strip() == "":
#             return {"message":f"Email id not found for {pname}"}
#         # todo: there is a bug
#         # send_email_ticket(
#         #     subject="Invitation from Emma Bot",
#         #     receiver_email=pemail,
#         #     name=pname,
#         #     comments="Hi, Greetings! <br/> You are invited to take <a href='https://chat.nimbleio.ai/invite-test'>Technical Test</a> ",
#         # )
        
#         return {"message":f"mail sent to {pname}"}

#     @staticmethod
#     def call_contact(q):
#         vector_results = PersonOps.search_person_by_name(q,10)
#         print(vector_results)
#         # return
#         pname = vector_results[0].metadata["name"]
#         pemail = vector_results[0].metadata["email"]
#         pcontact = vector_results[0].metadata["contact"]
#         if pcontact == None or pcontact.strip() == "":
#             return {"message":f"No contact found for {pname}"}
#         # res = Caller.create_client("+91" + pcontact, pname, pemail)
#         return {"message":f"calling {pname} on {pcontact}"}
    
#     @staticmethod
#     def schedule_meeting(q):
#         print(f"scheduling meeting with {q}")
#         vector_results = PersonOps.search_person_by_name(q,10)
#         print(vector_results)
#         # return
#         pname = vector_results[0].metadata["name"]
#         pemail = vector_results[0].metadata["email"]
#         # schedule meeting at pemail
#         if pemail == None or pemail.strip() == "":
#             return {"message":f"Email id not found for {pname}"}
        
#         return {"message":f"meeting scheduled with {pname}"}
