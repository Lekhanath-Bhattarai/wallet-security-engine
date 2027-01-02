"""The web API. It checks requests and calls the wallet and payment code.

Every wallet route takes the user from the session token, never from the
request, so one user cannot act on another user's wallet.
"""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Path
from fastapi.security import HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from backend.app.auth import (
    AuthenticationError,
    LoginBlockedError,
    get_authenticated_user,
    login_user,
    logout_user,
    register_user,
)
from backend.app.database import DB_PATH, get_db, init_db
from backend.app.wallet import (
    WalletError,
    get_balance,
    get_transaction_history,
)
from backend.app.payments import (
    initiate_payment,
    confirm_payment,
    cancel_payment,
)
from backend.app.reports import report_recipient
from backend.app.security_audit import get_security_overview
from backend.app.pending import get_pending_payments


# extra="forbid" refuses unknown fields, so a client cannot send its own
# risk score or delay.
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


class PaymentActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


def create_app(db_path=DB_PATH):
    """Build the application. Tests pass a temporary database."""

    @asynccontextmanager
    async def lifespan(application):
        init_db(db_path)
        yield

    app = FastAPI(
        title="Wallet Security Engine",
        description=(
            "Simulated digital wallet with rule-based "
            "transaction risk assessment and security interventions"
        ),
        version="0.3.0",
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

        # Checked first because it is a kind of AuthenticationError.
        except LoginBlockedError as exc:
            raise HTTPException(
                status_code=429,
                detail="Too many login attempts. Please try again later.",
                headers={"Retry-After": str(exc.retry_after)},
            ) from exc

        except AuthenticationError as exc:
            # The same message for both cases, so that it does not reveal
            # which usernames exist.
            raise HTTPException(
                status_code=401,
                detail="Invalid credentials",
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

    @app.post("/wallet/transfer", tags=["Payments"])
    def transfer(
        request: TransferRequest,
        user: dict = Depends(current_user),
    ):
        try:
            return initiate_payment(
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

    @app.post(
        "/wallet/payments/{payment_id}/confirm",
        tags=["Payments"],
    )
    def confirm(
        payment_id: str,
        request: PaymentActionRequest | None = None,
        user: dict = Depends(current_user),
    ):
        try:
            return confirm_payment(
                sender_user_id=user["id"],
                payment_id=payment_id,
                db_path=db_path,
            )

        except WalletError as exc:
            raise HTTPException(
                status_code=400,
                detail=str(exc),
            ) from exc

    @app.post(
        "/wallet/payments/{payment_id}/cancel",
        tags=["Payments"],
    )
    def cancel(
        payment_id: str,
        request: PaymentActionRequest | None = None,
        user: dict = Depends(current_user),
    ):
        try:
            return cancel_payment(
                sender_user_id=user["id"],
                payment_id=payment_id,
                db_path=db_path,
            )

        except WalletError as exc:
            raise HTTPException(
                status_code=400,
                detail=str(exc),
            ) from exc

    @app.get(
        "/wallet/payments/pending",
        tags=["Payments"],
    )
    def pending_payments(user: dict = Depends(current_user)):
        with get_db(db_path) as db:
            return get_pending_payments(
                db=db,
                user_id=user["id"],
            )

    @app.get(
        "/wallet/security",
        tags=["Security"],
    )
    def security_overview(user: dict = Depends(current_user)):
        with get_db(db_path) as db:
            db.execute("BEGIN")

            return get_security_overview(
                db=db,
                user_id=user["id"],
            )

    @app.post(
        "/wallet/security/{assessment_id}/report",
        tags=["Security"],
    )
    def report(
        assessment_id: int = Path(ge=1, le=2**63 - 1),
        user: dict = Depends(current_user),
    ):
        try:
            with get_db(db_path) as db:
                return report_recipient(db, user["id"], assessment_id)

        except WalletError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    return app


app = create_app()
