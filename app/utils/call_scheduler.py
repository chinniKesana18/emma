# Fixed call_scheduler.py - no emojis and proper async handling

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncGenerator
from fastapi import FastAPI
from app.utils.call_queue_manager import CallQueueManager
from app.core.logger import logger
from datetime import datetime, timezone
from app.db.client import get_db

# Global scheduler status (no emojis in logs)
scheduler_status = {
    "queue_processor": {
        "last_run": None,
        "run_count": 0,
        "is_running": False,
        "errors": []
    },
    "campaign_checker": {
        "last_run": None,
        "run_count": 0,
        "is_running": False,
        "errors": []
    }
}

# Store background tasks
background_tasks = set()


class SchedulerService:
    """Service class to manage scheduler tasks"""

    def __init__(self):
        self.queue_task = None
        self.campaign_task = None
        self.is_running = False

    async def start(self):
        """Start all scheduler tasks"""
        if self.is_running:
            logger.warning("Scheduler already running")
            return

        logger.info("Starting scheduler service...")
        self.is_running = True

        # Start background tasks
        self.queue_task = asyncio.create_task(self._queue_processor())
        self.campaign_task = asyncio.create_task(self._campaign_checker())

        # Add to background tasks set for cleanup
        background_tasks.add(self.queue_task)
        background_tasks.add(self.campaign_task)

        logger.info("Scheduler service started successfully")

    async def stop(self):
        """Stop all scheduler tasks"""
        if not self.is_running:
            return

        logger.info("Stopping scheduler service...")
        self.is_running = False

        # Cancel tasks
        if self.queue_task:
            self.queue_task.cancel()
        if self.campaign_task:
            self.campaign_task.cancel()

        # Wait for tasks to complete
        tasks_to_wait = [t for t in [self.queue_task, self.campaign_task] if t]
        if tasks_to_wait:
            await asyncio.gather(*tasks_to_wait, return_exceptions=True)

        logger.info("Scheduler service stopped successfully")

    async def _queue_processor(self):
        """Process call queue every 60 seconds"""
        wait_time = 60  # seconds

        while self.is_running:
            try:
                start_time = datetime.now(timezone.utc)

                # Update status
                scheduler_status["queue_processor"]["last_run"] = start_time
                scheduler_status["queue_processor"]["run_count"] += 1
                scheduler_status["queue_processor"]["is_running"] = True

                run_count = scheduler_status["queue_processor"]["run_count"]
                logger.info(f"Queue processor tick #{run_count}")

                db = get_db()

                # Get queue statistics
                pipeline = [
                    {"$group": {
                        "_id": "$status",
                        "count": {"$sum": 1}
                    }}
                ]
                status_counts = {
                    doc["_id"]: doc["count"]
                    for doc in db.call_logs.aggregate(pipeline)
                }

                queued = status_counts.get("queued", 0)
                active = sum(status_counts.get(status, 0) for status in ["in_progress", "initiated", "ringing"])

                logger.info(f"Queue status: {queued} queued, {active} active")

                # Release calls from retry delay
                retry_result = db.call_logs.update_many(
                    {
                        "status": "queued",
                        "retry_after": {"$lt": datetime.now(timezone.utc)}
                    },
                    {"$unset": {"retry_after": ""}}
                )

                if retry_result.modified_count > 0:
                    logger.info(f"Released {retry_result.modified_count} calls from retry delay")

                # FIX: Don't await this since CallQueueManager.process_next_call is not async
                # Just call it directly
                call_id = CallQueueManager.process_next_call()
                if call_id:
                    logger.info(f"Triggered call {call_id}")
                else:
                    logger.debug("No calls ready for processing")

                # Record successful run
                execution_time = (datetime.now(timezone.utc) - start_time).total_seconds()
                logger.debug(f"Queue processor completed in {execution_time:.2f}s")

            except asyncio.CancelledError:
                logger.info("Queue processor cancelled")
                break
            except Exception as e:
                # Record error
                error_info = {
                    "message": str(e),
                    "timestamp": datetime.now(timezone.utc),
                    "function": "_queue_processor"
                }

                scheduler_status["queue_processor"]["errors"].append(error_info)
                # Keep only last 5 errors
                scheduler_status["queue_processor"]["errors"] = \
                    scheduler_status["queue_processor"]["errors"][-5:]

                logger.error(f"Error in queue processor: {e}", exc_info=True)

            finally:
                scheduler_status["queue_processor"]["is_running"] = False

            # Wait before next iteration
            if self.is_running:
                await asyncio.sleep(wait_time)

    async def _campaign_checker(self):
        """Check campaign completion every 5 minutes"""
        wait_time = 300  # 5 minutes

        while self.is_running:
            try:
                start_time = datetime.now(timezone.utc)

                # Update status
                scheduler_status["campaign_checker"]["last_run"] = start_time
                scheduler_status["campaign_checker"]["run_count"] += 1
                scheduler_status["campaign_checker"]["is_running"] = True

                run_count = scheduler_status["campaign_checker"]["run_count"]
                logger.info(f"Campaign checker tick #{run_count}")

                db = get_db()

                # Find in-progress projects
                in_progress_projects = list(db.projects.find({"status": "in_progress"}))

                if not in_progress_projects:
                    logger.info("No in-progress campaigns to check")
                else:
                    logger.info(f"Checking {len(in_progress_projects)} campaigns")

                    for project in in_progress_projects:
                        project_id = str(project["_id"])
                        project_name = project.get("project_name", "Unknown")

                        try:
                            completed = CallQueueManager.check_campaign_completion(project_id)
                            if completed:
                                logger.info(f"Campaign '{project_name}' completed")
                        except Exception as e:
                            logger.error(f"Error checking campaign {project_name}: {e}")

                # Record successful run
                execution_time = (datetime.now(timezone.utc) - start_time).total_seconds()
                logger.debug(f"Campaign checker completed in {execution_time:.2f}s")

            except asyncio.CancelledError:
                logger.info("Campaign checker cancelled")
                break
            except Exception as e:
                # Record error
                error_info = {
                    "message": str(e),
                    "timestamp": datetime.now(timezone.utc),
                    "function": "_campaign_checker"
                }

                scheduler_status["campaign_checker"]["errors"].append(error_info)
                # Keep only last 5 errors
                scheduler_status["campaign_checker"]["errors"] = \
                    scheduler_status["campaign_checker"]["errors"][-5:]

                logger.error(f"Error in campaign checker: {e}", exc_info=True)

            finally:
                scheduler_status["campaign_checker"]["is_running"] = False

            # Wait before next iteration
            if self.is_running:
                await asyncio.sleep(wait_time)


# Create global scheduler instance
scheduler_service = SchedulerService()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Lifespan event handler for FastAPI"""

    # Startup
    logger.info("Application starting up...")

    # Verify dependencies
    try:
        db = get_db()
        project_count = db.projects.count_documents({})
        logger.info(f"Database connected (found {project_count} projects)")
    except Exception as e:
        logger.error(f"Database connection failed: {e}")

    # Start scheduler
    await scheduler_service.start()

    yield

    # Shutdown
    logger.info("Application shutting down...")
    await scheduler_service.stop()
    logger.info("Shutdown complete")


# Health check function
def get_scheduler_health():
    """Get detailed scheduler health information"""
    current_time = datetime.now(timezone.utc)

    health_info = {
        "status": "healthy",
        "current_time": current_time,
        "queue_processor": {},
        "campaign_checker": {}
    }

    # Check queue processor
    queue_status = scheduler_status["queue_processor"]
    last_run = queue_status.get("last_run")

    if last_run:
        seconds_ago = int((current_time - last_run).total_seconds())
        health_info["queue_processor"] = {
            "last_run": last_run,
            "seconds_ago": seconds_ago,
            "total_runs": queue_status.get("run_count", 0),
            "is_healthy": seconds_ago < 120,  # Healthy if ran within 2 minutes
            "recent_errors": queue_status.get("errors", [])[-3:]  # Last 3 errors
        }

        if seconds_ago >= 120:
            health_info["status"] = "unhealthy"
    else:
        health_info["queue_processor"] = {
            "status": "never_run",
            "is_healthy": False
        }
        health_info["status"] = "unhealthy"

    # Check campaign checker
    campaign_status = scheduler_status["campaign_checker"]
    last_run = campaign_status.get("last_run")

    if last_run:
        seconds_ago = int((current_time - last_run).total_seconds())
        health_info["campaign_checker"] = {
            "last_run": last_run,
            "seconds_ago": seconds_ago,
            "total_runs": campaign_status.get("run_count", 0),
            "is_healthy": seconds_ago < 360,  # Healthy if ran within 6 minutes
            "recent_errors": campaign_status.get("errors", [])[-3:]
        }
    else:
        health_info["campaign_checker"] = {
            "status": "never_run",
            "is_healthy": True  # Campaign checker is less critical
        }

    return health_info