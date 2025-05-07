#
# from contextlib import asynccontextmanager
# from app.utils.redis_client import redis_client
# import asyncio
#
#
# @asynccontextmanager
# async def ultravox_slot():
#     active_streams = await redis_client.incr("ultravox_active_streams")
#
#     if active_streams > 1:
#         await redis_client.decr("ultravox_active_streams")
#         raise Exception("Max concurrent Ultravox streams reached. Try again later.")
#
#     try:
#         yield
#     finally:
#         await redis_client.decr("ultravox_active_streams")
#
#
#
# async def wait_for_ultravox_slot():
#     from app.utils.redis_client import redis_client
#
#     while True:
#         active = await redis_client.get("ultravox_active_streams") or "0"
#         if int(active) < 2:
#             return  # Slot available, return and proceed
#         await asyncio.sleep(10)  # Wait 2 seconds and check agai
