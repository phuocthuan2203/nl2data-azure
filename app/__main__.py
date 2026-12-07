"""Local installation smoke check."""

from app.contracts import CONTRACT_VERSION


def main() -> None:
    print(f"NL2Data contracts {CONTRACT_VERSION}")


if __name__ == "__main__":
    main()
