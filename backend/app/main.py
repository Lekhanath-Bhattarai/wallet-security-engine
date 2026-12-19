
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from backend.app.auth import (
    AuthenticationError,
    get_authenticated_user,
    login_user,
    logout_user,
    register_user,
)
from backend.app.database import DB_PATH, init_db
from backend.app.wallet import (
    WalletError,
    get_balance,
    get_transaction_history,
    transfer_money,
)


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=12, max_length=128)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=1, max_length=128)


class TransferRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient_username: str = Field(min_length=3, max_length=32)
    amount_paisa: int = Field(
        strict=True,
        gt=0,
        le=10**12,
    )
    remarks: str = Field(default="", max_length=250)


def create_app(db_path=DB_PATH):

    @asynccontextmanager
    async def lifespan(application):
        init_db(db_path)
        yield

    app = FastAPI(
        title="Wallet Security Engine",
        description="Simulated digital wallet and transaction security API",
        version="0.1.0",
        lifespan=lifespan,
    )

    bearer = HTTPBearer(auto_error=False)

    def require_token(credentials=Depends(bearer)):
        if credentials is None:
            raise HTTPException(
                status_code=401,
                detail="Authentication required",
                headers={"WWW-Authenticate": "Bearer"},
            )

        return credentials.credentials

    def current_user(token: str = Depends(require_token)):
        try:
            return get_authenticated_user(token, db_path)
        except AuthenticationError as exc:
            raise HTTPException(
                status_code=401,
                detail="Invalid or expired session",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

    @app.get("/health", tags=["System"])
    def health_check():
        return {"status": "ok"}

    @app.post(
        "/auth/register",
        status_code=201,
        tags=["Authentication"],
    )
    def register(request: RegisterRequest):
        try:
            user_id = register_user(
                request.username,
                request.password,
                db_path,
            )

            return {
                "user_id": user_id,
                "message": "Registration successful",
            }

        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail=str(exc),
            ) from exc

    @app.post("/auth/login", tags=["Authentication"])
    def login(request: LoginRequest):
        try:
            token = login_user(
                request.username,
                request.password,
                db_path,
            )

            return {
                "access_token": token,
                "token_type": "bearer",
            }

        except AuthenticationError as exc:
            raise HTTPException(
                status_code=401,
                detail="Invalid credentials",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

    @app.post("/auth/logout", tags=["Authentication"])
    def logout(
        token: str = Depends(require_token),
        user: dict = Depends(current_user),
    ):
        logout_user(token, db_path)
        return {"message": "Logout successful"}

    @app.get("/auth/me", tags=["Authentication"])
    def profile(user: dict = Depends(current_user)):
        return user

    @app.get("/wallet/balance", tags=["Wallet"])
    def balance(user: dict = Depends(current_user)):
        try:
            return get_balance(user["id"], db_path)
        except WalletError as exc:
            raise HTTPException(
                status_code=400,
                detail=str(exc),
            ) from exc

    @app.post("/wallet/transfer", tags=["Wallet"])
    def transfer(
        request: TransferRequest,
        user: dict = Depends(current_user),
    ):
        try:
            return transfer_money(
                sender_user_id=user["id"],
                recipient_username=request.recipient_username,
                amount_paisa=request.amount_paisa,
                remarks=request.remarks,
                db_path=db_path,
            )

        except WalletError as exc:
            raise HTTPException(
                status_code=400,
                detail=str(exc),
            ) from exc

    @app.get("/wallet/history", tags=["Wallet"])
    def history(user: dict = Depends(current_user)):
        try:
            return get_transaction_history(
                user["id"],
                db_path,
            )
        except WalletError as exc:
            raise HTTPException(
                status_code=400,
                detail=str(exc),
            ) from exc

    return app


app = create_app()
