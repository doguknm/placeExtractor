from service.app.db import create_review_engine, init_review_schema


def main() -> None:
    engine = create_review_engine()
    init_review_schema(engine)


if __name__ == "__main__":
    main()
