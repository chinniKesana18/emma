import re
from dotenv import load_dotenv
from os import getenv
import json
from neo4j import GraphDatabase


class neo_conversion():
    def __init__(self):
        load_dotenv()
        self.neo4j_user_name =getenv("neo4j_user_name")
        self.neo4j_password =getenv("neo4j_password")
        self.neo4j_url =getenv("neo4j_url")

        

    def get_fi(self,lst):
        if isinstance(lst, list) and len(lst) > 0:
            return lst[0]
        else:
            return ""
    
    def create_nodes_relations(self,tx, r, resume=None): 
        #todo: fix many errors in resume
        pname = self.get_fi(r.get("NAME"))
        paddr = self.get_fi(r.get("ADDRESS"))
        pcontact = self.get_fi(r.get("PHONE"))
        pemail = self.get_fi(r.get("EMAIL"))#pk
        psummary = self.get_fi(r.get("DESCRIPTION"))
        pskills = r.get("SKILLS")
        pcompany = r.get("WORK_EXPERIENCE")
        pyears = r.get("YEARS_OF_EXPERIENCE")
        ppos = r.get("POSITION")
        pedu = r.get("GRADUATION")
        pproj = r.get("PROJECTS")
        ptech = r.get("TECHNOLOGIES")
        #check for None on pk
        
        query = f"""
            CREATE (p:Person {{name: "{pname}", email: "{pemail}", contact_number: "{pcontact}", summary: "{psummary}", address: "{paddr}" }}),"""
        
        if pskills and len(pskills) > 0:
            for si,sk in enumerate(pskills):
                query = query + f"""
                (s{si+1}:Skill {{name: "{sk}", proficiency: "Advanced"}}),
                (p)-[:HAS_SKILL]->(s{si+1}),"""
            # query = query[:-1]
        
        if pcompany and len(pcompany) > 0:
            # query = query + f"""(c1:Company {{name: "{pcompany[0]}"}}),"""
            for ci, cc in enumerate(pcompany):
                # todo: [:WORKEd_AT {from:"{fy}", to:"{ty}"}]
                query = query + f"""
                (c{ci+1}:Company {{name: "{cc}"}}),
                (p)-[:WORKED_AT]->(c{ci+1}),"""
        
        if pproj and len(pproj) > 0:
            for ci, cc in enumerate(pproj):
                query = query + f"""
                (proj{ci+1}:Project {{name: "{cc}"}}),
                (p)-[:INVOLVED_IN]->(proj{ci+1}),"""
        

        if ppos and len(ppos) > 0:
            query = query + f"""
            (pos:Position {{title: "{ppos[0]}"}}),
            (p)-[:HELD_POSITION]->(pos),"""
        
        if pedu and len(pedu) > 0:
            for ci, cc in enumerate(pedu):
                query = query + f"""
                (edu{ci+1}:Education {{name: "{cc}"}}),
                (p)-[:HAS_EDUCATION]->(edu{ci+1}),"""

        if pyears and len(pyears) > 0:
            ye = pyears[0]
            rex = r'[\d]+[.,\d]+'
            match = re.search(rex, ye)
            if match==None: ye=0 
            else: ye = match[0]
            # if "years" in ye.lower(): ye = ye.replace("years","") 
            # convert to float
            yrs = 0
            try:
                yrs = float(ye)
            except Exception as ex:
                yrs = 0
            query = query + f"""
            (exp:Experience {{duration: {yrs}}}),
            (p)-[:HAS_EXPERIENCE]->(exp),"""
        
        if ptech and len(ptech) > 0:
            for ci, cc in enumerate(ptech):
                query = query + f"""
                (tech{ci+1}:Technology {{name: "{cc}"}}),
                (p)-[:KNOWS_TECHNOLOGY]->(tech{ci+1}),"""

        query = query.rstrip(",")
        try:
            tx.run(query)
            print(f"Created nodes and relations for {pname}")
        except Exception as ex:
            return False
        
        return True

    def start_import(self,data):
        load_dotenv()
        graph  = GraphDatabase.driver(self.neo4j_url, auth=(self.neo4j_user_name, self.neo4j_password))
        session = graph.session()
        with session.begin_transaction() as tx:
            skipped = 0
            for record in data:
                r = record["result"]
                r = json.loads(r)
                
                if "NAME" not in r or len(r["NAME"])==0:
                    skipped += 1
                    print( f" {r['EMAIL'] if 'EMAIL' in r else ''} missing name, so skipped it.")
                    continue

                ret = self.create_nodes_relations(tx, r)
                if ret == False:
                    skipped += 1
                    print( f" {r['EMAIL'] if 'EMAIL' in r else ''} missing info, so skipped it.")
                    continue
