"""Run once to create accounts. Passwords are typed hidden and stored hashed."""
from getpass import getpass
import auth

print("Create accounts (roles: admin, care_manager, viewer). Leave username empty to finish.\n")
while True:
    username = input("Username: ").strip()
    if not username:
        break
    name = input("Full name: ")
    role = input("Role [admin/care_manager/viewer]: ").strip()
    pw = getpass("Password (min 8 chars): ")
    if pw != getpass("Confirm password: "):
        print("Passwords do not match.\n")
        continue
    try:
        auth.add_user(username, pw, role, name)
        print(f"Created {username} ({role})\n")
    except ValueError as e:
        print(f"Error: {e}\n")
