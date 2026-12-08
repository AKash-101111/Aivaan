from cryptography.fernet import Fernet, InvalidToken

from app.core.exceptions import AppError


class EncryptionService:
    """Encrypts and decrypts user API keys using Fernet symmetric authenticated encryption."""

    def __init__(self, secret: str) -> None:
        self._secret = secret.strip()

    def _get_fernet(self) -> Fernet:
        if not self._secret or self._secret.startswith("your_"):
            raise AppError(
                status_code=500,
                error_code="SERVER_MISCONFIGURED",
                message="API key encryption secret is not configured on the server.",
            )
        try:
            return Fernet(self._secret.encode("utf-8"))
        except Exception as exc:
            raise AppError(
                status_code=500,
                error_code="SERVER_MISCONFIGURED",
                message="API key encryption secret is invalid. Expected a valid Fernet key.",
            ) from exc

    def encrypt_api_key(self, plain_key: str) -> tuple[str, str]:
        cleaned = plain_key.strip()
        if len(cleaned) < 10:
            raise AppError(
                status_code=400,
                error_code="INVALID_API_KEY",
                message="The provided Gemini API key appears too short.",
                action="update_api_key",
            )
        fernet = self._get_fernet()
        encrypted = fernet.encrypt(cleaned.encode("utf-8")).decode("utf-8")
        last_four = cleaned[-4:]
        return encrypted, last_four

    def decrypt_api_key(self, encrypted_token: str) -> str:
        fernet = self._get_fernet()
        try:
            return fernet.decrypt(encrypted_token.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise AppError(
                status_code=500,
                error_code="DECRYPTION_FAILED",
                message="Stored API key could not be decrypted. Please re-enter your Gemini API key in Settings.",
                action="update_api_key",
            ) from exc
