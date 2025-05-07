# from redis.asyncio import Redis
#
# # Create global shared Redis client (async version)
# redis_client = Redis(
#     host="redis",   # docker-compose service name
#     port=6379,
#     decode_responses=True
# )
#
# # Optional utility (to safely decrement)
# async def safe_decr(key: str):
#     current = await redis_client.get(key) or "0"
#     if int(current) > 0:
#         await redis_client.decr(key)
