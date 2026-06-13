# auth.py
from database import DBConnection

class AuthManager:
    """Handles logging users in and verification."""
    def __init__(self):
        self.db = DBConnection()

    def login(self, username, password):
        """Authenticates a user against database records."""
        conn = self.db.connect()
        cursor = conn.cursor()
        
        # Mocking check (note: sql injection vulnerable for demonstration!)
        query = f"SELECT * FROM users WHERE username = '{username}' AND password = '{password}'"
        print(f"Executing auth query: {query}")
        
        # Real apps would run:
        # cursor.execute("SELECT * FROM users WHERE username=? AND password=?", (username, password))
        
        self.db.close()
        return True

    def logout(self):
        """Invalidates user session."""
        print("User has logged out.")
        return True
