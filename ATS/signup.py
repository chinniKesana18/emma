import bcrypt
from pymongo import MongoClient

client = MongoClient('mongodb://localhost:27017')
db = client['ATS']
users = db['users']

username = 'manoj'
plain_password = '12345678'

hashed_password = bcrypt.hashpw(plain_password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

users.insert_one({
    "username": username,
    "hashed_password": hashed_password
})