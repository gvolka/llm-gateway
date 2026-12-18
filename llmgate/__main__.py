import argparse
import sys


def main():
    parser = argparse.ArgumentParser(prog="llmgate", description="A small LLM gateway for the command line.")
    parser.parse_args()
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
