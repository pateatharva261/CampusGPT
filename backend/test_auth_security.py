
from app.auth.security import (
    hash_password,
    verify_password,
    create_access_token,
    verify_access_token
)

# Test password hashing
password = "CampusGPT_Test@123"

hashed_password = hash_password(password)

print("Password hashing:", "SUCCESS" if hashed_password != password else "FAILED")

# Test password verification
valid_password = verify_password(password, hashed_password)
invalid_password = verify_password("WrongPassword", hashed_password)

print("Correct password:", valid_password)
print("Incorrect password:", invalid_password)

# Test JWT creation
token = create_access_token({
    "sub": "test_user_001",
    "role": "student"
})

print("JWT creation:", "SUCCESS" if token else "FAILED")

# Test JWT verification
payload = verify_access_token(token)

print("JWT verification:", "SUCCESS")
print("User ID:", payload["sub"])
print("Role:", payload["role"])

print("\nAuthentication security test completed!")
