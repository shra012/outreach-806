# /// script
# requires-python = ">=3.10"
# dependencies = ["psycopg", "python-dotenv"]
# ///

import os
import sys
import psycopg
from dotenv import load_dotenv

def main():
    load_dotenv()
    
    # We require a direct postgres connection string to run DDL queries like CREATE TABLE
    database_url = os.environ.get("DATABASE_URL")
    
    if not database_url:
        print(" Error: Missing DATABASE_URL in .env file.")
        print("\nTo run this script, you must add your Supabase Connection String to .env.")
        print("Example:\nDATABASE_URL=\"postgresql://postgres.xxx:PASSWORD@aws-0-region.pooler.supabase.com:6543/postgres\"")
        print("\nAlternatively, you can just copy the contents of 'scripts/supabase_schema.sql'")
        print("and run them directly in the SQL Editor on your Supabase web dashboard.")
        sys.exit(1)

    schema_file = os.path.join(os.path.dirname(__file__), "supabase_schema.sql")
    
    if not os.path.exists(schema_file):
        print(f" Error: Schema file not found at {schema_file}")
        sys.exit(1)
        
    try:
        with open(schema_file, 'r') as f:
            sql = f.read()
            
        print("Connecting to Supabase PostgreSQL...")
        # Add connect_timeout to prevent hanging if IP is blocked
        with psycopg.connect(database_url, connect_timeout=10) as conn:
            with conn.cursor() as cur:
                print("Executing schema setup...")
                cur.execute(sql)
            conn.commit()
            print(" Database schema `job_listings` setup completed successfully!")
            
    except Exception as e:
        print(f"\n Error setting up database: {e}")
        print("\nNote: If the connection failed, make sure your password is correct and your")
        print("IP address is allowed in your Supabase Network settings (or use IPv4 pooler).")
        print("You can always run the SQL found in 'scripts/supabase_schema.sql' manually in the Supabase Dashboard.")

if __name__ == "__main__":
    main()
