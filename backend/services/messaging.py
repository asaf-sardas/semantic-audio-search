import json
import os

import pika

EXCHANGE_NAME = "semantic_search_exchange"
TRANSCRIPTION_QUEUE = "transcription_queue"
TRANSCRIPTION_ROUTING_KEY = "video.transcribe"


def publish_transcription_job(content_id: str, url: str, source_type: str) -> None:
    """Send a content item to the transcription worker.

    Opens a short-lived connection per publish: requests are rare, and this avoids
    sharing a non-thread-safe pika channel across FastAPI's worker threads.
    The queue is declared here too, so a job published before the worker
    starts is kept instead of being dropped by the exchange.
    """
    connection = pika.BlockingConnection(pika.URLParameters(os.environ["RABBITMQ_URL"]))
    try:
        channel = connection.channel()
        channel.exchange_declare(exchange=EXCHANGE_NAME, exchange_type="direct", durable=True)
        channel.queue_declare(queue=TRANSCRIPTION_QUEUE, durable=True)
        channel.queue_bind(exchange=EXCHANGE_NAME, queue=TRANSCRIPTION_QUEUE, routing_key=TRANSCRIPTION_ROUTING_KEY)

        body = {"id": content_id, "url": url, "source_type": source_type}
        channel.basic_publish(
            exchange=EXCHANGE_NAME,
            routing_key=TRANSCRIPTION_ROUTING_KEY,
            body=json.dumps(body).encode("utf-8"),
            properties=pika.BasicProperties(
                content_type="application/json",
                delivery_mode=pika.DeliveryMode.Persistent,
            ),
        )
    finally:
        connection.close()
