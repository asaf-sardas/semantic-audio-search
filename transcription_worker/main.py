import functools
import json
import os
import tempfile
import threading

import pika
import whisper
from dotenv import load_dotenv
from pika.adapters.blocking_connection import BlockingChannel, BlockingConnection
from pika.spec import Basic, BasicProperties

from extractors.audio_extractor_factory import AudioExtractorFactory
from internal_api import update_status_in_db

EXCHANGE_NAME = "semantic_search_exchange"
QUEUE_NAME = "transcription_queue"
ROUTING_KEY = "video.transcribe"
NEXT_QUEUE_NAME = "embedding_queue"
NEXT_ROUTING_KEY = "video.embedding"

_model = None


def get_model():
    """Load the Whisper model once, on first use (not at import, so tests can import this module)."""
    global _model
    if _model is None:
        model_name = os.getenv("WHISPER_MODEL", "small")
        print(f"[*] Loading Whisper model '{model_name}'...")
        _model = whisper.load_model(model_name)
    return _model


def transcribe(message: dict) -> dict:
    """Download the audio and transcribe it. Runs in a worker thread."""
    with tempfile.TemporaryDirectory() as tmpdir:
        extractor = AudioExtractorFactory.get_extractor(message["source_type"])
        update_status_in_db(video_id=message["id"], new_status="extracting_media")
        path = extractor.download_and_extract(message["url"], tmpdir)

        update_status_in_db(video_id=message["id"], new_status="transcribing")
        result = whisper.transcribe(model=get_model(), audio=path)

    segments = [
        {"start": segment["start"], "end": segment["end"], "text": segment["text"].strip()}
        for segment in result["segments"]
    ]
    return {"source_type": message["source_type"], "id": message["id"], "message": segments}


def publish_and_ack(ch: BlockingChannel, delivery_tag: int, output: dict):
    ch.basic_publish(
        exchange=EXCHANGE_NAME,
        routing_key=NEXT_ROUTING_KEY,
        body=json.dumps(output).encode("utf-8"),
        properties=pika.BasicProperties(
            content_type="application/json",
            delivery_mode=pika.DeliveryMode.Persistent,
        ),
    )
    ch.basic_ack(delivery_tag=delivery_tag)
    print(f"[V] Transcribed {output['id']} ({len(output['message'])} segments), sent to embedding")


def handle_job(connection: BlockingConnection, ch: BlockingChannel, delivery_tag: int, body: bytes):
    """Worker-thread body. Channel operations are handed back to the connection's
    thread with add_callback_threadsafe, because pika channels are not thread-safe."""
    content_id = None
    try:
        message = json.loads(body.decode("utf-8"))
        content_id = message["id"]
        print(f"[->] Transcribing {content_id}")
        output = transcribe(message)
        connection.add_callback_threadsafe(functools.partial(publish_and_ack, ch, delivery_tag, output))
    except Exception as e:
        print(f"[!] Error processing {content_id}: {e}")
        if content_id:
            try:
                update_status_in_db(video_id=content_id, new_status="failed")
            except Exception as status_error:
                print(f"[!] Could not mark {content_id} as failed: {status_error}")
        connection.add_callback_threadsafe(
            functools.partial(ch.basic_nack, delivery_tag=delivery_tag, requeue=False)
        )


def on_message(ch: BlockingChannel, method: Basic.Deliver, properties: BasicProperties, body: bytes,
               connection: BlockingConnection):
    # Transcription can take much longer than RabbitMQ's heartbeat timeout. Running it in a
    # thread keeps start_consuming() free to answer heartbeats, so the connection stays open.
    threading.Thread(
        target=handle_job, args=(connection, ch, method.delivery_tag, body), daemon=True
    ).start()


def main():
    load_dotenv()
    get_model()  # load before consuming, so the first job doesn't wait for it
    connection = pika.BlockingConnection(pika.URLParameters(os.environ["RABBITMQ_URL"]))
    channel = connection.channel()

    channel.exchange_declare(exchange=EXCHANGE_NAME, exchange_type="direct", durable=True)
    channel.queue_declare(queue=QUEUE_NAME, durable=True)
    channel.queue_bind(exchange=EXCHANGE_NAME, queue=QUEUE_NAME, routing_key=ROUTING_KEY)
    channel.queue_declare(queue=NEXT_QUEUE_NAME, durable=True)
    channel.queue_bind(exchange=EXCHANGE_NAME, queue=NEXT_QUEUE_NAME, routing_key=NEXT_ROUTING_KEY)

    # One video at a time: the next message is delivered only after this one is acked.
    channel.basic_qos(prefetch_count=1)
    channel.basic_consume(
        queue=QUEUE_NAME,
        on_message_callback=functools.partial(on_message, connection=connection),
        auto_ack=False,
    )

    print(f"[*] Waiting for messages in queue '{QUEUE_NAME}'... To exit press CTRL+C")
    channel.start_consuming()


if __name__ == "__main__":
    main()
