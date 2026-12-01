from pathlib import Path
from pyscene import Engine
from . import scripts  # noqa: F401  - register demo behaviors


def main():
    engine = Engine(Path(__file__).with_name('scene.json'), width=800, height=540)
    engine.run(editor=True)


if __name__ == '__main__':
    main()
