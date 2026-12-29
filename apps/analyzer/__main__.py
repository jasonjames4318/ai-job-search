from apps.runtime import run
from .analysis import summarize


def demo(config, scratch):
    return summarize(config["fixture"])


if __name__ == "__main__":
    run("analyzer", "--demo", demo)
