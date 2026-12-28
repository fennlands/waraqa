import argparse

from . import build, library, server


def main():
    ap = argparse.ArgumentParser(prog="waraqa")
    ap.add_argument("command", choices=["serve", "build"], nargs="?", default="serve",
                    help="serve: run the schedule, the pages and the catalog (default); build: print every issue now")
    ap.add_argument("--config", default=None)
    args = ap.parse_args()
    lib = library.load(args.config)
    if args.command == "build":
        if not lib.issues:
            print("There are no papers yet. Add one on the home page.")
        for cfg in lib.issues:
            build.build(cfg)
    else:
        server.serve(lib)


if __name__ == "__main__":
    main()
