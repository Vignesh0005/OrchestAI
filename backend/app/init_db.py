from sqlalchemy import inspect, text

from app.database import Base, engine
from app import models  # noqa: F401


def main() -> None:
    Base.metadata.create_all(bind=engine)
    columns = {column["name"] for column in inspect(engine).get_columns("tasks")}
    if "activity_id" not in columns:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE tasks ADD COLUMN activity_id VARCHAR(40)"))
            connection.execute(text("CREATE INDEX ix_tasks_activity_id ON tasks (activity_id)"))
        print("Added activity persistence to existing tasks schema.")
    print("OrchestAI database schema is ready.")


if __name__ == "__main__":
    main()
