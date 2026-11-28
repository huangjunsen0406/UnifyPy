#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""CLI entry point for the ``unifypy`` command."""

from unifypy.cli.argument_parser import ArgumentParser
from unifypy.core.context import BuildContext
from unifypy.core.engine import Engine
from unifypy.core.plugin import PluginManager


def main() -> int:
    args = ArgumentParser.parse_arguments()

    if args.init:
        from unifypy.cli.interactive import InteractiveWizard
        from unifypy.cli.interactive.input_handlers import InputHandler

        config_path = InteractiveWizard(args.project_dir).run()
        if config_path is None:
            return 0

        if not InputHandler.confirm("立即开始打包构建?", default=True):
            InputHandler.info(f"后续可运行: unifypy {args.project_dir} --config {config_path} --clean")
            return 0

        args.config = str(config_path)
        args.clean = True

    context = BuildContext(args)
    engine = Engine(context, PluginManager(context))
    engine.setup()
    return engine.run()


if __name__ == "__main__":
    raise SystemExit(main())
