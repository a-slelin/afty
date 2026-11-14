from fastapi import APIRouter, Request, status

from app.deps import AuthServiceDep, CurrentUserDep
from app.schemas.auth import LoginRequest, MeResponse, RegisterRequest, RegisterResponse, TokenPair

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=RegisterResponse)
async def register(data: RegisterRequest, service: AuthServiceDep) -> RegisterResponse:
    user = await service.register(data)
    return RegisterResponse(user_id=user.id)


@router.post("/login", response_model=TokenPair)
async def login(data: LoginRequest, request: Request, service: AuthServiceDep) -> TokenPair:
    client_ip = request.client.host if request.client else "unknown"
    return await service.login(data, client_ip)


@router.get("/me", response_model=MeResponse)
async def me(user: CurrentUserDep, service: AuthServiceDep) -> MeResponse:
    return MeResponse.model_validate((await service.get_user(user.id)))
