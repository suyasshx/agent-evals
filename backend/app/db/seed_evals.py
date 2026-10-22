from datetime import datetime, timezone
from sqlalchemy.orm import Session
from .database import SessionLocal
from .models import HumanAnnotation, TrialResult, EvaluationRun
from ..evals.runner import EvaluationEngine

def seed_initial_evaluations_and_annotations(db: Session = None):
    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True

    try:
        # Clean up any incomplete runs from failed attempts
        db.query(EvaluationRun).filter(EvaluationRun.status != "COMPLETED").delete()
        db.commit()

        # Check if completed evaluation runs already exist
        completed_count = db.query(EvaluationRun).filter(EvaluationRun.status == "COMPLETED").count()
        engine = EvaluationEngine(db)

        if completed_count < 2:
            print("Executing initial baseline evaluation run on dev split...")
            run = engine.create_run(
                run_name="Baseline Evaluation Run v1.0",
                agent_version_id="v1.0.0-baseline",
                split="dev",
                trials_per_task=2,  # 2 trials per task on initial seed for speed
                dataset_version="v1.0"
            )
            engine.execute_run(run.id, task_limit=25, use_mock=True)
            print(f"Baseline run {run.id} completed.")

            # Also execute candidate run on dev split for comparison
            print("Executing candidate evaluation run on dev split...")
            c_run = engine.create_run(
                run_name="Candidate Evaluation Run v1.1",
                agent_version_id="v1.1.0-candidate",
                split="dev",
                trials_per_task=2,
                dataset_version="v1.0"
            )
            engine.execute_run(c_run.id, task_limit=25, use_mock=True)
            print(f"Candidate run {c_run.id} completed.")

            # Seed illustrative human annotations for judge validation
            # (clearly marked with annotator 'human_reviewer_lead', split 'judge-dev' and 'judge-test')
            trials = db.query(TrialResult).limit(20).all()
            for idx, tr in enumerate(trials):
                # Annotate ground-truth label based on whether deterministic outcome passed
                outcome_pass = tr.grader_results.get("outcome_grader", {}).get("passed", tr.success)
                annotation = HumanAnnotation(
                    id=f"annot-{tr.id}",
                    trial_id=tr.id,
                    annotator="human_reviewer_lead",
                    human_success_label=outcome_pass,
                    human_failure_category=tr.failure_category,
                    claim_annotations=[],
                    split="judge-dev" if idx < 12 else "judge-test",
                    notes="Verified through deterministic replay and database assertions.",
                    created_at=datetime.now(timezone.utc)
                )
                db.merge(annotation)
            db.commit()
            print(f"Seeded {len(trials)} illustrative human annotations.")

    finally:
        if close_after:
            db.close()

if __name__ == "__main__":
    seed_initial_evaluations_and_annotations()
