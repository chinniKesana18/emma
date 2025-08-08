from tools.mail import send_email_ticket
from tools.calls import Caller

import os
from dotenv import load_dotenv
# from neo4j import GraphDatabase

class PersonOps:    

    # _env = load_dotenv()
    # neo4jdriver = GraphDatabase.driver(os.getenv("NEO4J_URI"), auth=(os.getenv("NEO4J_USERNAME"), os.getenv("NEO4J_PASSWORD")))
    # neo4j_session = neo4jdriver.session()
    
    @staticmethod
    def search_person_by_name(q,k=1):
        query = f"""
        MATCH (p:Person) WHERE toLower(p.name) CONTAINS toLower("{q}") RETURN p.name as name, p.email as email, p.contact_number as contact
        """

        result = PersonOps.neo4j_session.run(query)
        persons = result.data()
        print(persons)
        if len(persons) == 0:
            return None
        return persons

    @staticmethod
    def send_mail(q):
        print(f"sending mail to {q}")
        results = PersonOps.search_person_by_name(q)
        if results == None:
            return {"message":"Data not found for {q}"}
        
        pname = results[0]["name"]
        pemail = results[0]["email"]

        if pemail == None or pemail.strip() == "":
            return {"message":f"Email id not found for {pname}"}
        
        send_email_ticket(
            subject="Invitation from Emma Bot",
            receiver_email=pemail,
            name=pname,
            comments="Hi, Greetings! <br/> You are invited to take <a href='https://chat.nimbleio.ai/invite-test'>Technical Test</a> ",
        )

        return {"message":f"mail sent to {pname}"}

    @staticmethod
    def call_contact(q):
        results = PersonOps.search_person_by_name(q)
        
        if results == None:
            return {"message":"Data not found for {q}"}
        
        pname = results[0]["name"]
        pcontact = results[0]["contact"]
        pemail = results[0]["email"]
        
        if pcontact == None or pcontact.strip() == "":
            return {"message":f"No contact found for {pname}"}
        
        res = Caller.create_client("+91" + pcontact, pname, pemail)

        return {"message":f"calling {pname} on {pcontact}"}
    
    @staticmethod
    def schedule_meeting(q):
        print(f"scheduling meeting with {q}")
        results = PersonOps.search_person_by_name(q)

        if results == None:
            return {"message":"Data not found for {q}"}
        
        pname = results[0]["name"]
        pemail = results[0]["email"]
        
        if pemail == None or pemail.strip() == "":
            return {"message":f"Email id not found for {pname}"}
        
        # schedule meeting at pemail
        
        return {"message":f"meeting scheduled with {pname} at {pemail}"}
