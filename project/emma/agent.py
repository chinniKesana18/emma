from llm import llm
# from graph import graph
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.prompts import PromptTemplate
from langchain.schema import StrOutputParser
from langchain.tools import Tool
# from langchain_community.chat_message_histories import Neo4jChatMessageHistory
# from langchain_neo4j import Neo4jChatMessageHistory
from langchain.agents import AgentExecutor, create_react_agent
from langchain_core.runnables.history import RunnableWithMessageHistory
from langchain import hub
# from tools.person import PersonOps
from utils import utils
# from tools.vector import get_persons_summary
# from tools.cypher import cypher_qa
from tools.cypher_kf import cypher_qa_kf

chat_prompt = ChatPromptTemplate.from_messages(
    [
        ("system", "You are a Hiring Manager that reviews resumes to assess the quality of applications and to determine if candidates have the required qualifications, skills, and experience."),
        ("human", "{input}"),
    ]
)
chain = chat_prompt | llm | StrOutputParser()
tools = [
    # Tool.from_function(
    #     name="General Chat",
    #     description="For general chat not covered by other tools",
    #     func=chain.invoke
    # ),
    
    # Tool.from_function(
    #     name="Person or Resume Enquiry",
    #     description="For when you need to find persons or resumes based on questions using Cypher",
    #     func=cypher_qa,
    # ),

    # Tool.from_function(
    #     name="Person or Resume Summary",
    #     description="For when you need to find summary information about person or resume",
    #     func=get_persons_summary,
    # ),

    # Tool.from_function(
    #     name="Mail to Person",
    #     description="For when you need to send an email to person based on his name",
    #     func=PersonOps.send_mail,
    # ),

    # Tool.from_function(
    #     name="Contact a Person",
    #     description="For when you need to call or contact the person based on his name",
    #     func=PersonOps.call_contact,
    # ),

    # Tool.from_function(
    #     name="Schedule Person Meeting",
    #     description="For when you need to schedule a meeting with the person based on his name",
    #     func=PersonOps.schedule_meeting,
    # ),
    Tool.from_function(
        name="About KodeFast",
        description="For when you need to answer about KodeFast",
        func=cypher_qa_kf,
    )
]


# def get_memory(session_id):
#     return Neo4jChatMessageHistory(session_id=session_id, graph=graph)


agent_prompt = PromptTemplate.from_template(
    """
You are a Hiring Manager who reviews resumes to assess the quality of applications and to determine if candidates have the required qualifications, skills, and experience.

Be as helpful as possible and return as much information as possible.

Do not answer any questions using your pre-trained knowledge, only use the information provided in the context.

TOOLS:
------

You have access to the following tools:

{tools}

To use a tool, please use the following format:

```
Thought: Do I need to use a tool? Yes
Action: the action to take, should be one of [{tool_names}]
Action Input: the input to the action
Observation: the result of the action
```

When you have a response to say to the Human, or if you do not need to use a tool, you MUST use the format:

```
Thought: Do I need to use a tool? No
Final Answer: [your response here]
```

Begin!

Previous conversation history:
{chat_history}

New input: {input}
{agent_scratchpad}
"""
)

agent = create_react_agent(llm, tools, agent_prompt)
agent_executor = AgentExecutor(agent=agent, tools=tools, verbose=True)
chat_agent = RunnableWithMessageHistory(
    agent_executor,
    # get_memory,
    input_messages_key="input",
    history_messages_key="chat_history",
)


def generate_response(user_input):
    """
    Create a handler that calls the Conversational agent
    and returns a response to be rendered in the UI
    """
    response = chat_agent.invoke(
        {"input": user_input},
        {"configurable": {"session_id": utils.get_session_id()}},
    )
    return response["output"]
