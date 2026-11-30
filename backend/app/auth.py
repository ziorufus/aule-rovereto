from authlib.integrations.starlette_client import OAuth, OAuthError
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from .config import get_settings

settings = get_settings()
router = APIRouter(prefix="/api/auth", tags=["auth"])

oauth = OAuth()
oauth.register(
    "google",
    client_id=settings.google_client_id,
    client_secret=settings.google_client_secret,
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_kwargs={"scope": "openid email profile"},
)

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def is_admin_email(email: str | None) -> bool:
    return bool(email) and bool(settings.admin_email) and email.lower() == settings.admin_email.lower()


def require_admin(request: Request) -> dict:
    user = request.session.get("user")
    if not user or not is_admin_email(user.get("email")):
        raise HTTPException(401, "Accesso riservato all'amministratore")
    # Protezione CSRF: un header custom forza il preflight CORS, che non è abilitato.
    if request.method not in SAFE_METHODS and request.headers.get("x-requested-with") != "fetch":
        raise HTTPException(403, "Header X-Requested-With mancante")
    return user


@router.get("/login")
async def login(request: Request):
    if not settings.google_client_id:
        raise HTTPException(500, "GOOGLE_CLIENT_ID non configurato")
    redirect_uri = f"{settings.public_backend_url}/api/auth/callback"
    return await oauth.google.authorize_redirect(request, redirect_uri)


@router.get("/callback")
async def callback(request: Request):
    target = f"{settings.frontend_url.rstrip('/')}/admin"
    try:
        token = await oauth.google.authorize_access_token(request)
    except OAuthError:
        return RedirectResponse(f"{target}?error=login")
    info = token.get("userinfo") or {}
    email = info.get("email")
    if not info.get("email_verified") or not is_admin_email(email):
        request.session.clear()
        return RedirectResponse(f"{target}?error=forbidden")
    request.session["user"] = {"email": email, "name": info.get("name"), "picture": info.get("picture")}
    return RedirectResponse(target)


@router.get("/me")
def me(request: Request):
    user = request.session.get("user")
    if user and is_admin_email(user.get("email")):
        return {"user": user, "is_admin": True}
    return {"user": None, "is_admin": False}


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return {"ok": True}
