"""BCrypt password hashing and HS256 JWT issuing for the admin console."""

from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

from shared.common.exception.base import UnauthorizedError


class BcryptPasswordHasher:
    def hash(self, raw_password: str) -> str:
        return bcrypt.hashpw(raw_password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")

    def verify(self, raw_password: str, password_hash: str) -> bool:
        try:
            return bcrypt.checkpw(raw_password.encode("utf-8"), password_hash.encode("ascii"))
        except (ValueError, TypeError):
            return False


class JwtTokenIssuer:
    def __init__(self, secret: str, expire_minutes: int) -> None:
        if not secret:
            raise ValueError("ADMIN_JWT_SECRET 未配置")
        self._secret = secret
        self._expire_minutes = expire_minutes

    def issue(self, user_id: str, username: str, role: str) -> tuple[str, int]:
        now = datetime.now(UTC)
        payload = {
            "sub": user_id,
            "username": username,
            "role": role,
            "iat": now,
            "exp": now + timedelta(minutes=self._expire_minutes),
        }
        token = jwt.encode(payload, self._secret, algorithm="HS256")
        return token, self._expire_minutes * 60

    def decode(self, token: str) -> dict | None:
        try:
            claims = jwt.decode(token, self._secret, algorithms=["HS256"])
        except jwt.PyJWTError as exc:
            raise UnauthorizedError("登录凭证无效或已过期") from exc
        if not isinstance(claims, dict) or "sub" not in claims or "role" not in claims:
            raise UnauthorizedError("登录凭证内容无效")
        return claims
