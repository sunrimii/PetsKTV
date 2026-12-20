from collections.abc import Sequence

from sqlalchemy import Engine, delete
from sqlmodel import Session, col, select

from .models import AlignmentState, Job, JobKind, JobLog, JobState, LogEntry, LogScope, Song


ACTIVE_STATES = (JobState.QUEUED, JobState.RUNNING)
ALIGNING_STATES = (AlignmentState.QUEUED, AlignmentState.RUNNING)


class JobRepository:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def recover_interrupted(self) -> None:
        with Session(self.engine) as session:
            for job in session.exec(select(Job).where(col(Job.state).in_(ACTIVE_STATES))):
                job.state = JobState.FAILED
                job.stage = "Interrupted; retry to continue"
                session.add(JobLog(job_id=job.id, message="Processing was interrupted."))
            for song in session.exec(select(Song).where(col(Song.alignment_state).in_(ALIGNING_STATES))):
                song.alignment_state = AlignmentState.FAILED
                session.add(JobLog(job_id=song.id, message="Subtitle alignment was interrupted."))
            session.commit()

    def get(self, job_id: str) -> Job | None:
        with Session(self.engine) as session:
            return session.get(Job, job_id)

    def active(self) -> Sequence[Job]:
        with Session(self.engine) as session:
            return session.exec(
                select(Job).where(col(Job.state).not_in((JobState.READY, JobState.DELETED)))
                .order_by(col(Job.created_at).desc())
            ).all()

    def find_source(
        self, kind: JobKind, source: str, *, reuse_failed: bool = False, exclude: str | None = None,
    ) -> Job | None:
        states = list(ACTIVE_STATES)
        if kind == JobKind.VIDEO:
            states.extend((JobState.READY, JobState.AWAITING_LYRICS))
        if reuse_failed:
            states.append(JobState.FAILED)
        statement = select(Job).where(Job.kind == kind, Job.source == source, col(Job.state).in_(states))
        if exclude is not None:
            statement = statement.where(Job.id != exclude)
        with Session(self.engine) as session:
            return session.exec(statement.order_by(col(Job.created_at).desc())).first()

    def save(self, job: Job, message: str) -> Job:
        with Session(self.engine, expire_on_commit=False) as session:
            saved = session.merge(job)
            session.flush()
            session.add(JobLog(job_id=job.id, message=message))
            session.commit()
            return saved

    def update(self, job_id: str, state: JobState, stage: str, step: int) -> Job:
        with Session(self.engine, expire_on_commit=False) as session:
            job = self.require(session, job_id)
            job.state, job.stage, job.step = state, stage, step
            session.commit()
            return job

    def set_metadata(self, job_id: str, title: str, artist: str) -> None:
        with Session(self.engine) as session:
            job = self.require(session, job_id)
            job.title, job.artist = title[:150], artist[:150]
            song = session.get(Song, job_id)
            if song is not None and not song.complete:
                song.title, song.artist = job.title, job.artist
            session.commit()

    def log(self, job_id: str, message: str, elapsed_ms: int | None = None) -> None:
        with Session(self.engine) as session:
            session.add(JobLog(job_id=job_id, message=message, elapsed_ms=elapsed_ms))
            session.commit()

    def clear_logs(self, job_id: str | None) -> None:
        statement = delete(JobLog)
        if job_id is not None:
            statement = statement.where(JobLog.job_id == job_id)
        with Session(self.engine) as session:
            session.execute(statement)
            session.commit()

    def logs(self, job_id: str | None, before: int | None, after: int | None) -> list[LogEntry]:
        statement = select(JobLog, Job.title, Job.artist).join(Job, col(Job.id) == col(JobLog.job_id))
        if job_id is not None:
            statement = statement.where(JobLog.job_id == job_id)
        if after is not None:
            statement = statement.where(col(JobLog.id) > after).order_by(col(JobLog.id).asc())
        else:
            if before is not None:
                statement = statement.where(col(JobLog.id) < before)
            statement = statement.order_by(col(JobLog.id).desc())
        with Session(self.engine) as session:
            return [
                LogEntry(id=log.id, scope=LogScope(job_id=log.job_id, title=title, artist=artist), at=log.at,
                         message=log.message, elapsed_ms=log.elapsed_ms)
                for log, title, artist in session.exec(statement.limit(100))
            ]

    @staticmethod
    def require(session: Session, job_id: str) -> Job:
        job = session.get(Job, job_id)
        if job is None:
            raise LookupError(f"Job {job_id} no longer exists.")
        return job
