from redis import Redis
from rq import Queue

from app.config import get_settings


def enqueue_run(run_id: str) -> str:
    settings = get_settings()
    queue = Queue(settings.rq_queue_name, connection=Redis.from_url(settings.redis_url))
    job = queue.enqueue("app.workers.jobs.execute_run", run_id, job_timeout=180)
    return job.id


def enqueue_candidate_batch(batch_id: str) -> str:
    settings = get_settings()
    queue = Queue(settings.rq_queue_name, connection=Redis.from_url(settings.redis_url))
    job = queue.enqueue("app.workers.jobs.execute_candidate_batch", batch_id, job_timeout=600)
    return job.id
