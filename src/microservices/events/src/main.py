import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.requests import Request
from pydantic_settings import BaseSettings
from starlette.responses import JSONResponse
from aiokafka import AIOKafkaProducer, AIOKafkaConsumer

logger = logging.getLogger('uvicorn.error')

class Settings(BaseSettings):
    kafka_brokers: str

settings = Settings()


async def do_consume(consumer: AIOKafkaConsumer):
    try:
        async for msg in consumer:
            logger.info(f"consumed: {msg}")
    except Exception as e:
        logger.error(f"Consumer error: {str(e)}")
    finally:
        await consumer.stop()


@asynccontextmanager
async def lifespan(app: FastAPI):
    consumer = AIOKafkaConsumer(
        "movie-events",
        "user-events",
        "payment-events",
        bootstrap_servers=settings.kafka_brokers,
        group_id="my-group")

    await consumer.start()

    consumer_task = asyncio.create_task(do_consume(consumer))

    yield

    consumer_task.cancel()
    try:
        await consumer_task
    except asyncio.CancelledError:
        logger.info("Consumer task cancelled")

    await consumer.stop()

app = FastAPI(lifespan=lifespan)


@app.get("/api/events/health")
async def health():
    return {"status": True}


@app.post("/api/events/movie")
async def create_movie(request: Request):
    async with AIOKafkaProducer(bootstrap_servers=settings.kafka_brokers) as producer:
        result = await producer.send_and_wait("movie-events", b"Creating movie event")
        logger.info(f"Message from /api/events/movie endpoint was sent: {result}")

    return JSONResponse({"status": "success"}, status_code=201)


@app.post("/api/events/user")
async def create_user():
    async with AIOKafkaProducer(bootstrap_servers=settings.kafka_brokers) as producer:
        result = await producer.send_and_wait("user-events", b"Creating user event")
        logger.info(f"Message from /api/events/user endpoint was sent: {result}")

    return JSONResponse({"status": "success"}, status_code=201)


@app.post("/api/events/payment")
async def create_payment():
    async with AIOKafkaProducer(bootstrap_servers=settings.kafka_brokers) as producer:
        result = await producer.send_and_wait("payment-events", b"Creating payment event")
        logger.info(f"Message from /api/events/payment endpoint was sent: {result}")

    return JSONResponse({"status": "success"}, status_code=201)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8082, log_level="info")
