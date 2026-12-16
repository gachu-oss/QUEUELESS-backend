from fastapi import HTTPException


def api_error(status_code: int, code: str, message: str, headers: dict | None = None) -> HTTPException:
    """Agreed error shape: {"detail": {"code": "...", "message": "..."}}"""
    return HTTPException(status_code=status_code, detail={"code": code, "message": message}, headers=headers)
