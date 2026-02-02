import asyncio
import logging
from contextlib import asynccontextmanager

import aio_pika
from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID

from app.config import settings
from app.database import get_db, init_db
from app.models import Task
from app.schemas import TaskCreate, TaskResponse, TaskDetail

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    for i in range(5):
        try:
            await init_db()
            logger.info("Database initialized")
            break
        except Exception as e:
            logger.warning(f"DB init failed (attempt {i + 1}/5): {e}")
            await asyncio.sleep(5)
    else:
        logger.error("Could not initialize database")

    connection = None
    for i in range(5):
        try:
            connection = await aio_pika.connect_robust(settings.RABBITMQ_URL)
            app.state.rabbitmq_connection = connection
            logger.info("Connected to RabbitMQ")
            break
        except Exception as e:
            logger.warning(f"RabbitMQ connect failed (attempt {i + 1}/5): {e}")
            await asyncio.sleep(5)

    if not connection:
        logger.error("Could not connect to RabbitMQ")

    yield

    if hasattr(app.state, "rabbitmq_connection") and app.state.rabbitmq_connection:
        await app.state.rabbitmq_connection.close()


app = FastAPI(lifespan=lifespan)


@app.post("/tasks", response_model=TaskResponse)
async def create_task(task_in: TaskCreate, db: AsyncSession = Depends(get_db)):
    task = Task(payload=task_in.payload, status="pending")
    db.add(task)
    await db.commit()
    await db.refresh(task)

    try:
        connection = app.state.rabbitmq_connection
        async with connection.channel() as channel:
            await channel.declare_queue("tasks_queue", durable=True)

            await channel.default_exchange.publish(
                aio_pika.Message(
                    body=str(task.id).encode(),
                    delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                ),
                routing_key="tasks_queue",
            )
    except Exception as e:
        logger.error(f"Failed to enqueue task: {e}")
        raise HTTPException(status_code=500, detail="Failed to enqueue task")

    return TaskResponse(task_id=task.id, status=task.status)


@app.get("/tasks/{task_id}", response_model=TaskDetail)
async def get_task(task_id: UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()

    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    return TaskDetail.model_validate(task)


@app.get("/")
async def root():
    return {"message": "Service is running"}
