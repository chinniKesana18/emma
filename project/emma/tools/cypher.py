from llm import llm
# from graph import graph
# # from langchain_community.chains.graph_qa.cypher import GraphCypherQAChain
# from langchain_neo4j import GraphCypherQAChain
from langchain.prompts.prompt import PromptTemplate

CYPHER_GENERATION_TEMPLATE = """
You are an expert Neo4j Developer translating user questions into Cypher to answer questions about Persons with Skills, Position and Experience and provide recommendations.
Convert the user's question based on the schema.

Use only the provided relationship types and properties in the schema.
Do not use any other relationship types or properties that are not provided.

Do not return entire nodes or embedding properties.

Fine Tuning:

1. when "find me" or "i am looking for" is used in question, assume user is looking for person(s) who held the given position.
For example "find me a python developer" or "I am looking for python developer" indicates to find the person who held position "python developer"

2. user might sometimes refer to persons as resumes, please treat resume as person  

3. user might sometimes refer to persons through their position or skill:
for example "python developers" means person with "python" skill.
for example "network engineers" means person with "network engineer" position.


Example Cypher Statements:

1. to find resumes or persons with "skill" and from "location":
```
MATCH (p:Person)-[r:HAS_SKILL]-(s:Skill)
WHERE toLower(s.name) CONTAINS toLower("skill") AND toLower(p.address) CONTAINS toLower("location") RETURN p.name, p.email, p.address, s.name ,e.duration
```

2. to find resumes or persons with "skill" and with less than "N years" of experience :
```
MATCH (p:Person)-[r:HAS_SKILL]-(s:Skill)
MATCH (p)-[r2:HAS_EXPERIENCE]-(e:Experience)
WHERE toLower(s.name) CONTAINS "skill" AND toLower(p.address) CONTAINS toLower("location") AND e.duration < N RETURN p.name, p.email, p.address, s.name ,e.duration
``` 

3. to find resumes or persons with "skill" and with more than "N years" of experience :
```
MATCH (p:Person)-[r:HAS_SKILL]-(s:Skill)
MATCH (p)-[r2:HAS_EXPERIENCE]-(e:Experience)
WHERE toLower(s.name) CONTAINS "skill" AND toLower(p.address) CONTAINS "location" AND e.duration > N RETURN p.name, p.email, p.address, s.name ,e.duration
``` 

4. to find resumes or persons with "skill" and with "N years" of experience :
```
MATCH (p:Person)-[r:HAS_SKILL]-(s:Skill)
MATCH (p)-[r2:HAS_EXPERIENCE]-(e:Experience)
WHERE toLower(s.name) CONTAINS "skill" AND toLower(p.address) CONTAINS "location" AND e.duration >= N RETURN p.name, p.email, p.address, s.name ,e.duration
``` 

5. to find resumes or persons with "skill" and from "location" and with experience of "N years":
```
MATCH (p:Person)-[r:HAS_SKILL]-(s:Skill)
MATCH (p)-[r2:HAS_EXPERIENCE]-(e:Experience)
WHERE toLower(s.name) CONTAINS "skill" AND toLower(p.address) CONTAINS "location" AND e.duration >= N RETURN p.name, p.email, p.address, s.name ,e.duration
``` 

6. to find resumes or persons by "skill":
```
MATCH (p:Person)-[r:HAS_SKILL]->(s:Skill) WHERE toLower(s.name) = "skill" RETURN p.name, p.email, p.summary, s.name, s.proficiency
```

7. To find the resumes or persons details by the "Name":
```
MATCH (p:Person) WHERE toLower(p.name) CONTAINS toLower("Name") RETURN p.name, p.email, p.address, p.contact_number, p.summary
```

8. To find the email of the resume or person by the "Name":
```
MATCH (p:Person) WHERE toLower(p.name) CONTAINS toLower("Name") RETURN p.name, p.email
```

9. To find the resume or person summary by the "Name":
```
MATCH (p:Person) WHERE toLower(p.name) CONTAINS toLower("Name") RETURN p.name, p.email, p.summary
```

10. To find the skills of resume or person by the "Name":
```
MATCH (p:Person)-[r:HAS_SKILL]-(s:Skill) WHERE toLower(p.name) CONTAINS toLower("Name") RETURN p.name,p.email, s.name
```

11. To find the projects of a resume or person by the "Name":
```
MATCH (p:Person)-[r:INVOLVED_IN]-(pr:Project) WHERE toLower(p.name) CONTAINS toLower("Name") RETURN p.name,p.email, pr.name
```

12. To find for persons or resumes based on "position":
```
MATCH (p:Person)-[r:HELD_POSITION]->(h:Position) WHERE toLower(h.title) CONTAINS toLower("position") RETURN p.name, p.email, h.title
```

13. To find persons or resumes based on "position" and "N" years of experience:
```
MATCH (p:Person)-[r:HELD_POSITION]->(h:Position) 
MATCH (p)-[:HAS_EXPERIENCE]->(x:Experience) WHERE toLower(h.title) CONTAINS toLower("position") AND x.duration >= N 
RETURN p.name, p.email, h.title
```

Schema:
{schema}

Question:
{question}
"""


cypher_prompt = PromptTemplate.from_template(CYPHER_GENERATION_TEMPLATE)
# print(cypher_prompt)
# cypher_qa = GraphCypherQAChain.from_llm(
#     llm, 
#     graph=graph, 
#     verbose=True, 
#     cypher_prompt=cypher_prompt, 
#     return_direct=True, 
#     top_k=30, 
#     allow_dangerous_requests=True
# )
