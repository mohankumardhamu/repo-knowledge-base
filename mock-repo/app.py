# app.py
from auth import AuthManager
from config import PORT, DEBUG_MODE

def main():
    """Main application loop."""
    print(f"Starting server on port {PORT} (Debug: {DEBUG_MODE})...")
    
    auth = AuthManager()
    
    print("Simulating test login...")
    success = auth.login("new_joiner", "onboarding123")
    
    if success:
        print("Login simulation succeeded!")
        auth.logout()

if __name__ == "__main__":
    main()
