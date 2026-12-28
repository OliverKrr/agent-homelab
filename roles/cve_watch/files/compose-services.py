"""List a Compose project's services from its files: name, pulled|built, Dockerfile (tsv).

Reads the files as they are written, without filling in variables, so the values of the stack's .env
never pass through cve-watch. The image a service runs comes from its container instead. A service
that lives in an included or extended file is not listed, and so never updated automatically.

Usage: compose-services.py FILE[,FILE...]    (the com.docker.compose.project.config_files label)
"""

import sys
from pathlib import Path

import yaml


class Loader(yaml.SafeLoader):
    """SafeLoader that accepts Compose's own tags (!reset, !override)."""


def plain(loader: yaml.SafeLoader, _suffix: str, node: yaml.Node) -> object:
    if isinstance(node, yaml.MappingNode):
        return loader.construct_mapping(node, deep=True)
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node, deep=True)
    return loader.construct_scalar(node)


Loader.add_multi_constructor("!", plain)


def main() -> None:
    files = [Path(f) for f in sys.argv[1].split(",")]
    base = files[0].parent
    services: dict[str, tuple[str, str]] = {}
    for file in files:
        doc = yaml.load(file.read_text(encoding="utf-8"), Loader=Loader) or {}
        for name, spec in (doc.get("services") or {}).items():
            services.setdefault(name, ("pulled", "-"))
            build = (spec or {}).get("build")
            if not build:
                continue
            build = {"context": build} if isinstance(build, str) else build
            context = base / build.get("context", ".")
            services[name] = ("built", str(context / build.get("dockerfile", "Dockerfile")))
    for name, fields in services.items():
        print(name, *fields, sep="\t")


main()
