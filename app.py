from datetime import datetime
import os

from flask import Flask, jsonify, request
from pymongo import MongoClient

app = Flask(__name__)

# Read MongoDB URI from environment; defaults to local unauthenticated instance
client = MongoClient(os.environ.get("MONGODB_URI", "mongodb://localhost:27017/"))
db = client.flask_db
collection = db.data


@app.route("/", methods=["GET"])
def index():
    """Return a welcome greeting with the current server timestamp."""
    return f"Welcome to the Flask app! The current time is: {datetime.now()}"


@app.route("/data", methods=["GET", "POST"])
def data():
    """Insert a JSON document into MongoDB (POST) or list stored documents (GET)."""
    if request.method == "POST":
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Invalid or missing JSON object payload"}), 400
        collection.insert_one(payload)
        return jsonify({"status": "Data inserted"}), 201

    documents = list(collection.find({}, {"_id": 0}))
    return jsonify(documents), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
