from passlib.context import CryptContext


# PBKDF2 works without an optional native backend; bcrypt remains readable for
# existing hashes if its backend is installed in the deployment.
pwd_context = CryptContext(
    schemes=["pbkdf2_sha256", "bcrypt"],
    deprecated="auto",
)


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(
    password: str,
    password_hash: str,
) -> bool:
    return pwd_context.verify(
        password,
        password_hash,
    )
