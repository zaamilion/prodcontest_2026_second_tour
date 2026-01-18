import jwt

secret = "dasdasdsa"

encoded = jwt.encode({"id": "popa"}, secret, "HS256")
print(encoded)

decoded = jwt.decode("zalupa", secret, algorithms=["HS256"])
print(decoded)
