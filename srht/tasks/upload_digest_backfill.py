from srht.digest_backfill import backfill_missing_latest_digests, count_missing_latest_digests
from srht.objects import Job
from srht.tasks import Task, TaskType


class BackfillMissingUploadDigests(Task):
    type = TaskType.BACKFILL_UPLOAD_DIGESTS

    def __init__(
        self,
        batch_size: int = 2000,
        job: Job | None = None,
        failure_count: int = 0,
    ):
        self.batch_size = batch_size
        super().__init__(job=job, failure_count=failure_count)

    def get_as_json(self) -> dict:
        data = super().get_as_json()
        data.update({"batch_size": self.batch_size})
        return data

    def execute(self):
        stats = backfill_missing_latest_digests(batch_size=self.batch_size)
        remaining = count_missing_latest_digests()
        self.log_message(
            (
                "Digest backfill batch complete: "
                f"processed={stats['processed']} backfilled={stats['backfilled']} "
                f"conflicts={stats['conflicts']} remaining={remaining}"
            )
        )
