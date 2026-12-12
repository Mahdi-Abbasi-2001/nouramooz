"""Run with: python -m app.worker"""
from redis import Redis
from rq import Queue, Worker

from .config import get_settings

if __name__ == "__main__":
    conn = Redis.from_url(get_settings().redis_url)
    Worker([Queue("nouramooz", connection=conn)], connection=conn).work()
