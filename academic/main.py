from fastapi import FastAPI
from fastapi.responses import JSONResponse

from academic.publisher import route_for
from academic.schemas import EnrollmentRequest
from academic.service import ConflictError, NotFoundError, PublishFailed, enroll
from common.config import Settings, load_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = load_settings() if settings is None else settings
    route_for(resolved.publish_mode)
    app = FastAPI()

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/enrollments")
    def create_enrollment(body: EnrollmentRequest) -> JSONResponse:
        try:
            result = enroll(resolved, body)
        except NotFoundError as exc:
            return JSONResponse(status_code=404, content={"detail": str(exc)})
        except ConflictError as exc:
            return JSONResponse(status_code=409, content={"detail": str(exc)})
        except PublishFailed as exc:
            return JSONResponse(
                status_code=503,
                content={
                    "detail": str(exc),
                    "enrollment_id": exc.enrollment_id,
                    "event_id": exc.event_id,
                },
            )
        return JSONResponse(status_code=201, content=result)

    return app


app = create_app()
