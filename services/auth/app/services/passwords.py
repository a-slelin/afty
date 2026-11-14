import bcrypt
from starlette.concurrency import run_in_threadpool


async def hash_password(password: str) -> str:
    hashed = await run_in_threadpool(bcrypt.hashpw, password.encode(), bcrypt.gensalt())
    return hashed.decode()


async def verify_password(password: str, password_hash: str) -> bool:
    if len(password.encode()) > 72:
        return False
    return await run_in_threadpool(bcrypt.checkpw, password.encode(), password_hash.encode())
