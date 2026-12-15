"""Reconnect a retried parent to its exact child without clearing completed work."""
import time

from airflow.exceptions import AirflowException, DagRunAlreadyExists
from airflow.operators.trigger_dagrun import TriggerDagRunOperator, XCOM_LOGICAL_DATE_ISO, XCOM_RUN_ID
from airflow.utils import timezone

from _fraudlens_pipeline_evidence import require_matching_child


class RetrySafeTriggerDagRunOperator(TriggerDagRunOperator):
    def execute(self, context):
        if self.reset_dag_run:
            raise AirflowException("Parent retries must preserve their child run")
        try:
            return super().execute(context)
        except DagRunAlreadyExists as exc:
            child = exc.dag_run
        logical_date = timezone.parse(self.logical_date) if isinstance(self.logical_date, str) else self.logical_date
        require_matching_child(
            {"dag_id": child.dag_id, "run_id": child.run_id,
             "logical_date": child.logical_date.isoformat(), "conf": child.conf},
            dag_id=self.trigger_dag_id, run_id=self.trigger_run_id,
            logical_date=logical_date.isoformat(), conf=self.conf,
        )
        context["task_instance"].xcom_push(key=XCOM_LOGICAL_DATE_ISO, value=child.logical_date.isoformat())
        context["task_instance"].xcom_push(key=XCOM_RUN_ID, value=child.run_id)
        self.log.info("Reconnected to existing child %s without resetting tasks", child.run_id)
        if not self.wait_for_completion:
            return
        while True:
            child.refresh_from_db()
            if child.state in self.failed_states:
                raise AirflowException("Existing child failed")
            if child.state in self.allowed_states:
                return
            time.sleep(self.poke_interval)
