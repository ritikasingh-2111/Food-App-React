
import os
from dotenv import load_dotenv
from pymongo import AsyncMongoClient

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI")

client = AsyncMongoClient(MONGO_URI)

db = client["smartbite"]

users_collection = db["users"]
restaurants_collection = db["restaurants"]
orders_collection = db["orders"]
carts_collection = db["carts"]
