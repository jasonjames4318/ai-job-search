import sys
from apps.runtime import run
from .analysis import summarize


def demo(config, scratch):
    return summarize(config["fixture"])


if __name__ == "__main__":
    if sys.argv[1:] == ["--panel-demo"]:
        from .panel import main as panel
        panel()
    elif sys.argv[1:] in (["--rank-demo"], ["--gaps-demo"], ["--market-demo"], ["--intelligence-demo"], ["--dashboard-demo"]):
        from .rank_demo import main
        main(gaps=sys.argv[1] == "--gaps-demo", market=sys.argv[1] == "--market-demo",
             integrated=sys.argv[1] in ("--intelligence-demo", "--dashboard-demo"),
             dashboard=sys.argv[1] == "--dashboard-demo")
    else:
        run("analyzer", "--demo", demo)
