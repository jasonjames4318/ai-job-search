import sys
from apps.runtime import run
from .analysis import summarize


def demo(config, scratch):
    return summarize(config["fixture"])


if __name__ == "__main__":
    if sys.argv[1:] in (["--rank-demo"], ["--gaps-demo"]):
        from .rank_demo import main
        main(gaps=sys.argv[1] == "--gaps-demo")
    else:
        run("analyzer", "--demo", demo)
