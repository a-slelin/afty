from fastapi import APIRouter, Request, Response, status

from app.deps import AuthServiceDep, CurrentUserDep
from app.schemas.auth import (
    AccessToken,
    LoginRequest,
    MeResponse,
    RefreshRequest,
    RegisterRequest,
    RegisterResponse,
    TokenPair,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=RegisterResponse)
async def register(data: RegisterRequest, service: AuthServiceDep) -> RegisterResponse:
    user = await service.register(data)
    return RegisterResponse(user_id=user.id)


@router.post("/login", response_model=TokenPair)
async def login(data: LoginRequest, request: Request, service: AuthServiceDep) -> TokenPair:
    client_ip = request.client.host if request.client else "unknown"
    return await service.login(data, client_ip)


@router.post("/refresh", response_model=AccessToken)
async def refresh(data: RefreshRequest, service: AuthServiceDep) -> AccessToken:
    return AccessToken(access_token=await service.refresh(data.refresh_token))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(data: RefreshRequest, service: AuthServiceDep) -> Response:
    await service.logout(data.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=MeResponse)
async def me(user: CurrentUserDep, service: AuthServiceDep) -> MeResponse:
    return MeResponse.model_validate((await service.get_user(user.id)))


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def delete_me(user: CurrentUserDep, service: AuthServiceDep) -> Response:
    await service.delete_account(user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
