import asyncio
import hmac
import os

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

if __package__:
    from .errors import ImageInputError
else:
    from errors import ImageInputError


class LazyVisionRuntime:
    def predict(self, image_bytes: bytes) -> dict[str, object]:
        if __package__:
            from .model_runtime import vision_runtime
        else:
            from model_runtime import vision_runtime
        return vision_runtime.predict(image_bytes)


vision_runtime = LazyVisionRuntime()

app = FastAPI(title="Farmer Assistant Vision Service")
bearer = HTTPBearer(auto_error=False)
MAX_UPLOAD_BYTES = 10_000_000
SERVICE_TOKEN = os.environ.get("VISION_SERVICE_TOKEN", "")


def require_service_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> None:
    if not SERVICE_TOKEN or credentials is None or not hmac.compare_digest(
        credentials.credentials, SERVICE_TOKEN
    ):
        raise HTTPException(status_code=401, detail="Vision service authentication failed")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/predict", dependencies=[Depends(require_service_token)])
async def predict(file: UploadFile = File(...)) -> dict[str, object]:
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Leaf image must be 10 MB or smaller")
    if file.content_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(status_code=415, detail="Upload a JPEG, PNG, or WebP leaf photo")
    try:
        return await asyncio.to_thread(vision_runtime.predict, content)
    except ImageInputError as error:
        raise HTTPException(status_code=415, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=503, detail="The disease model could not run") from error
