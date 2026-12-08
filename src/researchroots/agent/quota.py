"""Simple in-process limits for Gemini's free tier (Render Free runs a single process).

Limits come from env; defaults are the AI Studio free tier for gemini-3.5-flash-lite:
GEMINI_RPM=15, GEMINI_TPM=250000, GEMINI_RPD=500. When a limit or the API's own quota is
reached, LLM calls stop and AI features say so; retrieval, ranking and the graph keep working.
Nothing here can enable billing.
"""
import asyncio
from collections import deque
import os
import threading
import time


class QuotaBlocked(RuntimeError):pass


class RateLimiter:
    def __init__(self,rpm,tpm,rpd):
        self.rpm,self.tpm,self.rpd=rpm,tpm,rpd
        self.minute=deque();self.day=deque();self.paused_until=0.0
        self.lock=threading.Lock()

    def pause(self,seconds,reason):
        with self.lock:self.paused_until=max(self.paused_until,time.time()+seconds);self.reason=reason

    async def reserve(self,tokens,max_wait=60):
        """Record one request of about `tokens` tokens, waiting up to max_wait s for the minute window."""
        deadline=time.time()+max_wait
        while True:
            with self.lock:
                now=time.time()
                while self.minute and now-self.minute[0][0]>=60:self.minute.popleft()
                while self.day and now-self.day[0]>=86400:self.day.popleft()
                if now<self.paused_until:
                    raise QuotaBlocked(f"{self.reason}; AI calls paused for {int(self.paused_until-now)+1} s")
                if len(self.day)>=self.rpd:raise QuotaBlocked(f"daily free-tier limit of {self.rpd} requests reached; AI calls stop until it resets")
                if tokens>self.tpm:raise QuotaBlocked("request is larger than the per-minute token limit")
                if len(self.minute)<self.rpm and sum(t for _,t in self.minute)+tokens<=self.tpm:
                    self.minute.append((now,tokens));self.day.append(now);return
            if time.time()>=deadline:raise QuotaBlocked("per-minute free-tier limit is busy; try again in a minute")
            await asyncio.sleep(1)


_limiters={}
_limiters_lock=threading.Lock()


def limiter(model):
    """One shared limiter per model for the whole process."""
    with _limiters_lock:
        if model not in _limiters:
            env=lambda k,d:int(os.getenv(k) or d)
            _limiters[model]=RateLimiter(env("GEMINI_RPM",15),env("GEMINI_TPM",250000),env("GEMINI_RPD",500))
        return _limiters[model]
