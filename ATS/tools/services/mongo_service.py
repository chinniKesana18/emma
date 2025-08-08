import os
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

Mongo_URI = os.getenv("MONGO_URI")
Mongo_Collection = os.getenv("Mongo_Collection")


def get_db():
    try:
        client = MongoClient(Mongo_URI)
        db = client[Mongo_Collection]
        return db
    except Exception as e:
        print(f"MongoDB connection error: {e}")
        return None