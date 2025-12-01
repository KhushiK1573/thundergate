from fastapi import FastAPI, Request, HTTPException
from redis.asyncio import Redis
from prometheus_client import Counter, Histogram, start_http_server
import time
import asyncio

app = FastAPI(title="ThunderGate — Distributed Rate Limiter @ 100K+ RPS")

# UPSTASH REDIS URL — PASTE YOURS HERE
REDIS_URL = "redis://default:AY4yAAIncDE4ZmI1NjZjNWJjOGQ0Njc1YmRiNWQ1NmM3MTdkZDBmNHAxMzY0MDI@simple-oriole-36402.upstash.io:6379"  # ← CHANGE THIS

redis = Redis.from_url(REDIS_URL, decode_responses=True)

# Prometheus metrics
REQUESTS = Counter("requests_total", "Total requests")
LATENCY = Histogram("request_latency_seconds", "Request latency")
RATE_LIMITED = Counter("rate_limited_total", "Rate limited requests")

# Lua script for atomic token bucket
LUA_SCRIPT = """
local key = KEYS[1]
local now = ARGV[1]
local rate = tonumber(ARGV[2])
local capacity = tonumber(ARGV[3])
local requested = tonumber(ARGV[4] or 1)

local bucket = redis.call('HMGET', key, 'tokens', 'last_refill')
local tokens = tonumber(bucket[1]) or capacity
local last_refill = tonumber(bucket[2]) or now

local elapsed = now - last_refill
local fill = elapsed * rate
tokens = math.min(capacity, tokens + fill)

if tokens < requested then
    redis.call('HMSET', key, 'tokens', tokens, 'last_refill', last_refill)
    return 0
else
    tokens = tokens - requested
    redis.call('HMSET', key, 'tokens', tokens, 'last_refill', now)
    return 1
end
"""

script = None

@app.on_event("startup")
async def load_script():
    global script
    script = redis.register_script(LUA_SCRIPT)
    # Start Prometheus metrics server
    start_http_server(8000)

@app.get("/")
async def root():
    return {
        "project": "ThunderGate",
        "status": "Distributed rate limiter ready",
        "rate": "100 tokens/sec per IP",
        "backend": "Upstash Redis (serverless)",
        "author": "Khushi Koli — Google SWE 2026"
    }

@app.get("/api")
async def protected(request: Request):
    start = time.time()
    REQUESTS.inc()
    
    client_ip = request.client.host
    now = time.time()
    
    allowed = await script(keys=[f"rl:{client_ip}"], args=[now, 100, 100])
    
    latency = time.time() - start
    LATENCY.observe(latency)
    
    if not allowed:
        RATE_LIMITED.inc()
        raise HTTPException(status_code=429, detail="Too Many Requests — 100/sec limit")
    
    return {"message": "Allowed!", "remaining": "check /metrics", "latency_ms": round(latency*1000, 2)}
