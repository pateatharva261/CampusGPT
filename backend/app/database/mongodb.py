
import os
from dotenv import load_dotenv
from pymongo import MongoClient
from urllib.parse import quote_plus

load_dotenv()

USERNAME = os.getenv("MONGO_USERNAME")
PASSWORD = os.getenv("MONGO_PASSWORD")
CLUSTER_HOST = os.getenv("MONGO_CLUSTER_HOST")

client = None
database = None


def connect_to_mongodb():
    global client, database

    if not all([USERNAME, PASSWORD, CLUSTER_HOST]):
        raise ValueError("MongoDB credentials missing from .env")

    encoded_username = quote_plus(USERNAME)
    encoded_password = quote_plus(PASSWORD)

    uri = (
        f"mongodb+srv://{encoded_username}:{encoded_password}"
        f"@{CLUSTER_HOST}/campusgpt?retryWrites=true&w=majority"
    )

    client = MongoClient(uri, serverSelectionTimeoutMS=10000)

    client.admin.command("ping")

    database = client["campusgpt"]

    print("MongoDB connected successfully!")
    print("Database:", database.name)

    return database


def get_database():
    if database is None:
        return connect_to_mongodb()

    return database
