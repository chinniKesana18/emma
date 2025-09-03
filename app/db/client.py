# app/db/client.py
from pymongo import MongoClient
import os
from dotenv import load_dotenv

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI")
if not MONGO_URI:
    raise ValueError("MONGO_URI is not set in the environment")

client = MongoClient(MONGO_URI)
db_name=os.getenv("MONGO_DB_NAME")
db = client[db_name]

def get_db():
    return db
def init_db():
    print("MongoDB connected to emma_db")

    