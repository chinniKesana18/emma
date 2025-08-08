# config.py
import os
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

class Config:
    # OpenAI Configuration
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
    MODEL_NAME = os.getenv("AUTOGEN_MODEL", "gpt-4-1106-preview")
    TEMPERATURE = float(os.getenv("TEMPERATURE", "0.3"))
    MAX_TOKENS = int(os.getenv("MAX_TOKENS", "4000"))
    
    # Database Configuration
    MONGO_URI = os.getenv("MONGO_URI")
    
    # Application Configuration
    MAX_ROUNDS = 20
    TIMEOUT = 300
    
    # Singleton MongoDB client
    _mongo_client = None
    
    @classmethod
    def get_mongo_client(cls):
        if cls._mongo_client is None and cls.MONGO_URI:
            try:
                cls._mongo_client = MongoClient(cls.MONGO_URI)
                cls._mongo_client.admin.command('ping')
                print("Successfully connected to MongoDB")
            except Exception as e:
                print(f"MongoDB connection failed: {str(e)}")
                cls._mongo_client = None
        return cls._mongo_client

    @classmethod
    def validate(cls):
        """Validate required configurations"""
        if not cls.OPENAI_API_KEY:
            print("Warning: OPENAI_API_KEY not found - AI features disabled")
        if not cls.MONGO_URI:
            print("Warning: MONGO_URI not found - Database features disabled")

# Validate configuration on import
Config.validate()