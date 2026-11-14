from fastapi import APIRouter, status

from app.deps import AuthServiceDep
from app.schemas.auth import RegisterRequest, RegisterResponse

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=RegisterResponse)
async def register(data: RegisterRequest, service: AuthServiceDep) -> RegisterResponse:
    user = await service.register(data)
    return RegisterResponse(user_id=user.id)
