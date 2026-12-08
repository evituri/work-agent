import logging
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Request, Response

from app.api.schemas import Accepted, MagicLinkIn, UserOut, VerifyIn
from app.deps import AppSettings, CurrentUser, Db
from app.domain import auth
from app.domain.captcha import verify_turnstile
from app.errors import ApiError
from app.notifications.mailer import Mailer

log = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


async def _send_login_email(mailer: Mailer, to: str, locale: str, data: dict[str, Any]) -> None:
    try:
        await mailer.send(to=to, template="login", locale=locale, data=data)
    except Exception:  # the response has gone out already; the user can ask for a new link
        log.exception("Sending the login email failed")


@router.post("/magic-link", status_code=202, response_model=Accepted)
async def request_magic_link(
    body: MagicLinkIn, request: Request, background: BackgroundTasks, db: Db, settings: AppSettings
) -> Accepted:
    if not await verify_turnstile(request.app.state.http, verify_url=settings.turnstile_verify_url,
                                  secret=settings.turnstile_secret_key, token=body.captcha_token):
        raise ApiError(400, "captcha_failed", "The captcha token is missing or was rejected")
    await request.app.state.login_limiter.hit(email=body.email)

    locale = await auth.link_recipient_locale(db, body.email, body.locale)
    if locale is not None:
        token = await auth.issue_login_token(db, settings.session_secret, body.email, locale)
        await db.commit()
        link = auth.login_link(settings.frontend_url, locale, token, auth.safe_next(body.next))
        # Sent after the response, so neither its duration nor a mail server failure tells
        # an allowed email apart from any other.
        background.add_task(
            _send_login_email, request.app.state.mailer, body.email, locale,
            {"link": link, "minutes": int(auth.LINK_LIFETIME.total_seconds() // 60)},
        )
    # The same answer whether or not a link was sent.
    return Accepted()


def _set_session_cookie(response: Response, session_id: str, secure: bool) -> None:
    response.set_cookie(
        auth.SESSION_COOKIE, session_id, max_age=int(auth.SESSION_LIFETIME.total_seconds()),
        httponly=True, samesite="lax", secure=secure, path="/",
    )


@router.post("/verify", response_model=UserOut)
async def verify(body: VerifyIn, response: Response, db: Db, settings: AppSettings) -> UserOut:
    user = await auth.redeem_login_token(db, settings.session_secret, body.token)
    session_id, _ = await auth.create_session(db, settings.session_secret, user)
    await db.commit()
    _set_session_cookie(response, session_id, settings.is_prod)
    return UserOut.model_validate(user)


@router.post("/logout", status_code=204)
async def logout(request: Request, user: CurrentUser, db: Db, settings: AppSettings) -> Response:
    del user  # only logged-in users can log out
    await auth.end_session(db, settings.session_secret, request.cookies[auth.SESSION_COOKIE])
    await db.commit()
    response = Response(status_code=204)
    response.delete_cookie(auth.SESSION_COOKIE, path="/", httponly=True, samesite="lax", secure=settings.is_prod)
    return response
