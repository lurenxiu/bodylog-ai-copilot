"""Start the LangGraph CLI through a Python UTF-8 process.

Windows may otherwise use the system GBK code page when the LangGraph API
reads its bundled OpenAPI files. The caller starts this file with `-X utf8`.
"""

from langgraph_cli.cli import cli


if __name__ == "__main__":
    cli()
