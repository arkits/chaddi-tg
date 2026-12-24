from peewee import DoesNotExist

from src.db import Bakchod, ScheduledJob


def get_scheduledjobs_by_bakchod(bakchod_id: str) -> list[ScheduledJob] | None:
    try:
        b = Bakchod.get_by_id(bakchod_id)

        sjs = ScheduledJob.select().where(ScheduledJob.from_bakchod == b).execute()

        jobs = []

        for sj in sjs:
            jobs.append(sj)

        return jobs

    except DoesNotExist:
        return None
