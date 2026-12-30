import sys
from apps.runtime import run
from .analysis import summarize


def demo(config, scratch):
    return summarize(config["fixture"])


if __name__ == "__main__":
    if sys.argv[1:] == ["--rank-demo"]:
        from .rank_demo import main
        main()
    else:
        run("analyzer", "--demo", demo)
