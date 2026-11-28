from database import get_connection
from auth import hash_password

email = input("Enter Security Monitor email: ")
password = input("Enter Security Monitor password: ")

first_name = "Security"
last_name = "Monitor"

conn = get_connection()

if conn is None:
    print("Database connection failed.")
    exit()

cursor = conn.cursor()

try:
    cursor.execute(
        "SELECT user_id FROM users WHERE email = %s",
        (email,)
    )

    if cursor.fetchone():
        print("An account with this email already exists.")
    else:
        password_hash = hash_password(password)

        cursor.execute("""
            INSERT INTO users (
                email,
                password_hash,
                role,
                first_name,
                last_name
            )
            VALUES (%s, %s, 'security_monitor', %s, %s)
        """, (
            email,
            password_hash,
            first_name,
            last_name
        ))

        conn.commit()

        print("Security Monitor account created successfully!")
        print("User ID:", cursor.lastrowid)

except Exception as e:
    conn.rollback()
    print("Error:", e)

finally:
    cursor.close()
    conn.close()