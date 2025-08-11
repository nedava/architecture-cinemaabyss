import logging
import random

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import HttpUrl
from starlette.requests import Request
from pydantic_settings import BaseSettings
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

class Settings(BaseSettings):
    monolith_url: HttpUrl
    movies_service_url: HttpUrl
    events_service_url: HttpUrl
    gradual_migration: bool
    movies_migration_percent: int

settings = Settings()


app = FastAPI()

@app.get("/health")
async def health():
    return {"status": "ok"}


async def forward_request(request: Request, service_url: str, path: str):
    client = httpx.AsyncClient(base_url=service_url)

    url = httpx.URL(path=path, query=request.url.query.encode("utf-8"))

    headers = {
        key: value
        for key, value in request.headers.items()
        if key.lower() not in ["host", "content-length"]
    }

    content = await request.body()

    try:
        response = await client.request(
            method=request.method,
            url=url,
            headers=headers,
            content=content or None,
            timeout=30.0
        )

        response_headers = dict(response.headers)
        response_headers.pop("content-length", None)

        return JSONResponse(
            content=response.json(),
            status_code=response.status_code,
            headers=response_headers,
        )
    except httpx.RequestError as e:
        logger.error(f"Error forwarding request to {service_url}: {str(e)}")
        raise HTTPException(status_code=503, detail="Service unavailable")
    finally:
        await client.aclose()


@app.api_route("/api/movies{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def movies(request: Request, path: str):
    service_url = str(settings.movies_service_url)
    if settings.gradual_migration:
        rand = random.randint(1, 100)
        if rand > settings.movies_migration_percent:
            service_url = str(settings.monolith_url)

    return await forward_request(request, service_url, f"/api/movies{path}")


@app.api_route("/api/users{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def users(request: Request, path: str):
    service_url = str(settings.monolith_url)

    return await forward_request(request, service_url, f"/api/users{path}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
