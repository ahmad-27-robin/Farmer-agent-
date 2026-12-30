import httpx

from app.core.config import settings
from app.schemas.vision import VisionPrediction


class VisionServiceError(Exception):
    pass


class VisionServiceClient:
    async def predict(
        self,
        *,
        filename: str,
        content_type: str,
        image_bytes: bytes,
    ) -> VisionPrediction:
        token = settings.vision_service_token.get_secret_value().strip()
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(settings.vision_service_timeout_seconds, connect=8.0),
                follow_redirects=False,
            ) as client:
                response = await client.post(
                    f"{settings.vision_api_url.rstrip('/')}/predict",
                    headers={"Authorization": f"Bearer {token}"},
                    files={"file": (filename, image_bytes, content_type)},
                )
                if response.status_code == 503:
                    raise VisionServiceError("The leaf-analysis service is unavailable right now.")
                response.raise_for_status()
                return VisionPrediction.model_validate(response.json())
        except VisionServiceError:
            raise
        except httpx.TimeoutException as error:
            raise VisionServiceError("Leaf analysis timed out. Please try the photo again.") from error
        except httpx.HTTPStatusError as error:
            if error.response.status_code in {413, 415}:
                try:
                    detail = error.response.json().get("detail", "This image cannot be analyzed")
                except ValueError:
                    detail = "This image cannot be analyzed"
                raise VisionServiceError(str(detail)) from error
            raise VisionServiceError("The leaf-analysis service returned an error.") from error
        except (httpx.HTTPError, ValueError) as error:
            raise VisionServiceError("Could not connect to the leaf-analysis service.") from error


vision_service_client = VisionServiceClient()
