import asyncio
import logging
from uuid import UUID

import aio_pika
from sqlalchemy import select

from app.config import settings
from app.database import AsyncSessionLocal
from app.models import Task

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


async def process_task(message: aio_pika.IncomingMessage):
    async with message.process():
        task_id_str = message.body.decode()
        logger.info(f"Received task: {task_id_str}")

        try:
            task_uuid = UUID(task_id_str)
        except ValueError:
            logger.error(f"Invalid UUID: {task_id_str}")
            return

        async with AsyncSessionLocal() as session:
            result = await session.execute(select(Task).where(Task.id == task_uuid))
            task = result.scalar_one_or_none()

            if not task:
                logger.error(f"Task not found: {task_uuid}")
                return

            task.status = "processing"
            await session.commit()

            logger.info(f"Processing task {task_uuid}")
            await asyncio.sleep(5)

            task.status = "done"
            task.result = f"Processed: {task.payload}"
            await session.commit()
            logger.info(f"Task {task_uuid} done")


async def main():
    logger.info("Starting worker...")
    while True:
        try:
            connection = await aio_pika.connect_robust(settings.RABBITMQ_URL)
            break
        except Exception as e:
            logger.error(f"Could not connect to RabbitMQ: {e}. Retrying in 5s...")
            await asyncio.sleep(5)

    async with connection:
        channel = await connection.channel()
        await channel.set_qos(prefetch_count=1)
        queue = await channel.declare_queue("tasks_queue", durable=True)

        logger.info("Worker started. Waiting for messages.")
        await queue.consume(process_task)

        await asyncio.Future()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Worker stopped")
