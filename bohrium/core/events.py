import queue
import threading
from datetime import datetime


class EventHub:
    """Small thread-safe event broadcaster for CLI/API progress updates."""
    def __init__(self, history_size=500):
        self._lock = threading.RLock()
        self._subscribers = set()
        self._next_id = 0
        self._recent = []
        self._limit = history_size

    def publish(self, event_type, **data):
        with self._lock:
            self._next_id += 1
            event = {
                "id": self._next_id,
                "type": event_type,
                "timestamp": datetime.now().astimezone().isoformat(),
                **data,
            }
            self._recent.append(event)
            self._recent = self._recent[-self._limit:]
            for q in tuple(self._subscribers):
                try:
                    q.put_nowait(event)
                except queue.Full:
                    try:
                        q.get_nowait()
                        q.put_nowait(event)
                    except queue.Empty:
                        pass
            return event

    def subscribe(self, maxsize=200):
        q = queue.Queue(maxsize=maxsize)
        with self._lock:
            self._subscribers.add(q)
        return q

    def unsubscribe(self, q):
        with self._lock:
            self._subscribers.discard(q)

    def recent(self, after_id=0):
        with self._lock:
            return [e for e in self._recent if e["id"] > after_id]
