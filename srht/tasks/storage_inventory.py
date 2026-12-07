from srht.objects import Job
from srht.storage_inventory import run_storage_inventory
from srht.tasks import Task, TaskType


class RunStorageInventory(Task):
    type = TaskType.STORAGE_INVENTORY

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
        stats = run_storage_inventory(batch_size=self.batch_size)
        self.log_message(
            (
                "Storage inventory complete: "
                f"files_seen={stats['files_seen']} "
                f"staging_count={stats['staging_count']}"
            )
        )
