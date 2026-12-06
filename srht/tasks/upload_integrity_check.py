from srht.objects import Job
from srht.tasks import Task, TaskType
from srht.upload_integrity import (
    count_due_upload_integrity_checks,
    run_upload_integrity_checks_batch,
)


class CheckUploadIntegrity(Task):
    type = TaskType.CHECK_UPLOAD_INTEGRITY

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
        stats = run_upload_integrity_checks_batch(batch_size=self.batch_size)
        due_remaining = count_due_upload_integrity_checks()
        self.log_message(
            (
                "Upload integrity batch complete: "
                f"processed={stats['processed']} ok={stats['ok']} "
                f"missing={stats['missing']} mismatch={stats['mismatch']} "
                f"error={stats['error']} skipped={stats['skipped']} "
                f"remaining={due_remaining}"
            )
        )
