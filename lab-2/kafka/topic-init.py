"""Create the orders topic and add partitions when the config asks for more."""

import os
import sys
import time

from kafka.admin import KafkaAdminClient

BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
TOPIC = os.getenv("KAFKA_TOPIC", "orders")
WANTED_PARTITIONS = int(os.getenv("KAFKA_TOPIC_PARTITIONS", "1"))
REPLICATION_FACTOR = int(os.getenv("KAFKA_REPLICATION_FACTOR", "1"))
RETENTION_MS = os.getenv("KAFKA_RETENTION_MS", "172800000")
SEGMENT_MS = os.getenv("KAFKA_SEGMENT_MS", "60000")
SEGMENT_BYTES = os.getenv("KAFKA_SEGMENT_BYTES", "1048576")


def wait_for_partitions(admin, expected_count):
    for _ in range(30):
        description = admin.describe_topics(topics=[TOPIC])[0]
        partitions = description.get("partitions", [])
        if len(partitions) >= expected_count and all(
            partition.get("leader", -1) >= 0 for partition in partitions
        ):
            return
        time.sleep(1)
    raise TimeoutError(f"Topic {TOPIC} did not become ready")


def configure_topic(admin):
    topic_configs = {
        "cleanup.policy": "delete",
        "retention.ms": RETENTION_MS,
        "segment.ms": SEGMENT_MS,
        "segment.bytes": SEGMENT_BYTES,
    }

    topic_names = admin.list_topics()

    if TOPIC not in topic_names:
        print(
            f"Creating topic '{TOPIC}': partitions={WANTED_PARTITIONS}, "
            f"replication_factor={REPLICATION_FACTOR}, retention.ms={RETENTION_MS}"
        )
        admin.create_topics(
            {
                TOPIC: {
                    "num_partitions": WANTED_PARTITIONS,
                    "replication_factor": REPLICATION_FACTOR,
                    "configs": topic_configs,
                }
            },
            timeout_ms=30000,
            wait_for_metadata=True,
        )
        print(f"Topic '{TOPIC}' created")
        return

    description = admin.describe_topics(topics=[TOPIC])[0]
    current_partitions = len(description.get("partitions", []))
    print(f"Topic '{TOPIC}' already exists with {current_partitions} partitions")

    if WANTED_PARTITIONS > current_partitions:
        print(f"Increasing partition count to {WANTED_PARTITIONS}")
        admin.create_partitions({TOPIC: WANTED_PARTITIONS}, timeout_ms=30000)
        wait_for_partitions(admin, WANTED_PARTITIONS)
        print(f"Partition count increased to {WANTED_PARTITIONS}")
    elif WANTED_PARTITIONS < current_partitions:
        print(
            "WARNING: Kafka cannot reduce the partition count of an existing topic. "
            f"Keeping {current_partitions} partitions; requested {WANTED_PARTITIONS}."
        )
    else:
        print("Partition count already matches the configuration")

    print(
        "Topic retention settings are applied only when the topic is first created. "
        "For the retention experiment, change retention.ms and segment.ms in Kafka UI."
    )


def main():
    if WANTED_PARTITIONS < 1:
        raise ValueError("KAFKA_TOPIC_PARTITIONS must be at least 1")
    if REPLICATION_FACTOR < 1:
        raise ValueError("KAFKA_REPLICATION_FACTOR must be at least 1")

    last_error = None
    for attempt in range(1, 31):
        admin = None
        try:
            print(
                f"Connecting to Kafka at {BOOTSTRAP_SERVERS} "
                f"(attempt {attempt}/30)...",
                flush=True,
            )
            admin = KafkaAdminClient(
                bootstrap_servers=BOOTSTRAP_SERVERS,
                client_id="orders-topic-init",
                request_timeout_ms=10000,
                bootstrap_timeout_ms=5000,
            )
            configure_topic(admin)
            return
        except Exception as error:
            last_error = error
            print(f"Kafka is not ready yet: {error}", flush=True)
            time.sleep(2)
        finally:
            if admin is not None:
                admin.close()

    print(f"Could not configure topic: {last_error}", file=sys.stderr)
    sys.exit(1)


if __name__ == "__main__":
    main()
