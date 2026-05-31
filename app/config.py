import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    SECRET_KEY = os.getenv("SECRET_KEY")
    MYSQL_HOST = os.getenv("MYSQL_HOST") 
    MYSQL_USER = os.getenv("MYSQL_USER") 
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD") 
    MYSQL_DATABASE = os.getenv("MYSQL_DATABASE")
  
    # Google OAuth
    GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID") 
    GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
    
    SESSION_COOKIE_SECURE = False
    SESSION_COOKIE_HTTPONLY = True