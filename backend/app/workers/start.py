"""Start an execution worker only after verifying its local OS boundary."""
from redis import Redis
from rq import Worker

from app.config import get_settings
from app.engine.sandbox import verify_sandbox_startup


def main() -> None:
    verify_sandbox_startup(role="worker")
    settings = get_settings()
    Worker([settings.rq_queue_name], connection=Redis.from_url(settings.redis_url)).work()


if __name__ == "__main__":
    main()
