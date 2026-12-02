"""Apply one SQL migration file to live Supabase.  Usage: python backend/scripts/apply_sql_file.py docs/db/<file>.sql"""
import os
import sys
import psycopg2
from urllib.parse import quote_plus
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
pw = quote_plus(os.getenv("SUPABASE_DB_PASSWORD", "CARS_AI2026"))
ref = os.getenv("SUPABASE_PROJECT_REF", "wvzulyxzuntjnzdykstt")
conns = [
    f"postgresql://postgres:{pw}@db.{ref}.supabase.co:5432/postgres",
    f"postgresql://postgres.{ref}:{pw}@aws-0-ap-south-1.pooler.supabase.com:6543/postgres",
    f"postgresql://postgres.{ref}:{pw}@aws-0-ap-south-1.pooler.supabase.com:5432/postgres",
]
sql = open(sys.argv[1], encoding="utf-8").read()
for c in conns:
    try:
        con = psycopg2.connect(c, connect_timeout=10)
        con.autocommit = True
        con.cursor().execute(sql)
        print("APPLIED via", c.split("@")[1])
        con.close()
        break
    except Exception as e:
        print("failed", c.split("@")[1], str(e)[:120])
else:
    print("Could not apply; paste the SQL into the Supabase SQL editor.")
    sys.exit(1)
