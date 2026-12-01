
from app.database.mongodb import connect_to_mongodb

try:
    db = connect_to_mongodb()

    print("\n========== MONGODB CONNECTION TEST ==========")
    print("Database:", db.name)
    print("Collections:", db.list_collection_names())
    print("Connection test completed successfully!")

except Exception as error:
    print("\nMongoDB connection failed.")
    print("Error:", error)
