import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

passwords = ["", "postgres", "123456", "root", "1", "1234", "admin"]
db_name = "webbanhang_db"
success_pwd = None

for pwd in passwords:
    try:
        conn = psycopg2.connect(
            dbname="postgres",
            user="postgres",
            password=pwd,
            host="localhost",
            port="5432"
        )
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cursor = conn.cursor()
        
        cursor.execute(f"SELECT 1 FROM pg_database WHERE datname='{db_name}'")
        exists = cursor.fetchone()
        if not exists:
            cursor.execute(f"CREATE DATABASE {db_name}")
            print(f"Database '{db_name}' created successfully!")
        else:
            print(f"Database '{db_name}' already exists.")
        
        success_pwd = pwd
        cursor.close()
        conn.close()
        break
    except Exception as e:
        # print(f"Failed for {pwd}: {e}")
        pass

if success_pwd is not None:
    print(f"SUCCESS_PASSWORD={success_pwd}")
else:
    print("Failed to connect with common passwords.")
